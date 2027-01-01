from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
import logging
import re
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.auth import get_optional_current_user
from app.core.ai_config import AISettings
from app.core.assistant_rate_limit import rate_limit_assistant_requests
from app.core.config import get_settings
from app.database.connection import get_db
from app.models import Order
from app.models.customer_request import (
    CustomerRequest,
    CustomerRequestStatus,
    CustomerRequestType,
)
from app.models.payment import Payment, PaymentStatus, Refund, RefundStatus
from app.models.user import User
from app.schemas.assistant import (
    AssistantHealthResponse,
    AssistantTurnRequest,
    AssistantTurnResponse,
    CatalogueProductAttributeResponse,
    CatalogueProductImageResponse,
    CatalogueProductResponse,
    CustomerAssistantData,
    CustomerOrderItemSummary,
    CustomerOrderSummary,
    CustomerPaymentSummary,
    CustomerRefundSummary,
    CustomerRequestSummary,
)
from app.services.ai.catalogue_service import (
    CatalogueCategory,
    CatalogueProduct,
    CatalogueService,
)
from app.services.ai.comparison_service import (
    AmbiguousComparisonProductError,
    ComparisonError,
    InvalidComparisonInputError,
    ProductComparison,
    ProductComparisonService,
    ProductNotFoundForComparisonError,
)
from app.services.ai.embeddings import EmbeddingService
from app.services.ai.exceptions import (
    AIDisabledError,
    AIServiceError,
    EmbeddingValidationError,
    OllamaConnectionError,
    OllamaModelUnavailableError,
    OllamaResponseError,
    OllamaTimeoutError,
    RateLimitExceededError,
    VectorStoreCorruptedError,
    VectorStoreError,
)
from app.services.ai.intent_classifier import (
    AssistantIntent,
    IntentClassifier,
    UnsupportedActionType,
)
from app.services.ai.ollama_client import OllamaClient
from app.services.ai.rag_service import RAGService
from app.services.ai.recommendation_service import RecommendationService
from app.services.ai.vector_store import SQLiteVectorStore
from app.services.customer_request_service import list_customer_requests
from app.services.order_service import (
    get_customer_order_detail,
    list_customer_orders,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/assistant", tags=["Assistant"])

_CUSTOMER_SPECIFIC_INTENTS = frozenset(
    {
        AssistantIntent.CUSTOMER_ORDER_QUERY,
        AssistantIntent.PAYMENT_STATUS,
        AssistantIntent.REFUND_STATUS,
        AssistantIntent.CUSTOMER_REQUEST_STATUS,
    }
)

_ORDER_REFERENCE_EXTRACT_PATTERN = re.compile(
    r"\bORD-\d{8}-[A-F0-9]{8}\b",
    re.IGNORECASE,
)

_PAYMENT_STATUS_DESCRIPTIONS: dict[PaymentStatus, str] = {
    PaymentStatus.INITIATED: "initiated (payment has not been completed yet)",
    PaymentStatus.PENDING: "pending (awaiting payment completion)",
    PaymentStatus.SUCCEEDED: "succeeded",
    PaymentStatus.FAILED: "failed (payment was not completed)",
    PaymentStatus.CANCELLED: "cancelled (payment was not completed)",
}

_REFUND_STATUS_DESCRIPTIONS: dict[RefundStatus, str] = {
    RefundStatus.REQUESTED: "requested (not yet approved or completed)",
    RefundStatus.APPROVED: "approved (not yet processed or completed)",
    RefundStatus.PROCESSING: "processing (in progress, not yet completed)",
    RefundStatus.COMPLETED: "completed",
    RefundStatus.FAILED: "failed (not completed)",
    RefundStatus.REJECTED: "rejected",
}

_CUSTOMER_REQUEST_STATUS_DESCRIPTIONS: dict[CustomerRequestStatus, str] = {
    CustomerRequestStatus.PENDING: "pending review (not yet approved or completed)",
    CustomerRequestStatus.APPROVED: "approved",
    CustomerRequestStatus.REJECTED: "rejected",
    CustomerRequestStatus.COMPLETED: "completed",
}

_UNSUPPORTED_ACTION_RESPONSES: dict[UnsupportedActionType, str] = {
    UnsupportedActionType.CANCEL_ORDER: (
        "I cannot cancel orders directly, and no order or booking has been cancelled. "
        "Please submit a cancellation request through your LEASYT account orders page or contact LEASYT support. "
        "If you are signed in and have already submitted a cancellation request, I can check its current status for you."
    ),
    UnsupportedActionType.EXTEND_RENTAL: (
        "I cannot extend or renew rentals directly, and no rental period has been changed. "
        "Please submit a rental extension request from your LEASYT account orders page or contact LEASYT support. "
        "If you are signed in and have already submitted an extension request, I can check its current status for you."
    ),
    UnsupportedActionType.INITIATE_REFUND: (
        "I cannot initiate, approve, or process refunds directly, and no refund has been started. "
        "Please follow the order cancellation or return workflow in your LEASYT account or contact LEASYT support. "
        "If you are signed in, I can check the current status of an existing refund record for you."
    ),
    UnsupportedActionType.COMPLETE_RETURN_OR_PICKUP: (
        "I cannot complete returns or schedule pickups directly, and no return or pickup has been scheduled. "
        "Please submit a return request from your LEASYT account orders page or contact LEASYT support for pickup coordination. "
        "If you are signed in and have already submitted a return request, I can check its current status for you."
    ),
    UnsupportedActionType.MODIFY_ORDER_OR_RECORD: (
        "I cannot place bookings, modify orders, or update customer records directly, and no changes have been made. "
        "Please use the relevant booking, order, or profile pages in your LEASYT account, or contact LEASYT support for assistance."
    ),
}

_CAPABILITY_GUIDANCE_ANSWER = (
    "I can help you browse, compare, and get recommendations from the active rental catalogue, "
    "answer general policy questions grounded in confirmed LEASYT customer documentation, and "
    "(when you are signed in) check the read-only status of your own orders, payments, refunds, and submitted requests. "
    "I cannot place bookings, cancel orders, extend rentals, initiate refunds, complete returns, schedule pickups, "
    "or modify orders or account records. For any of those actions, please use your LEASYT account workflows or contact LEASYT support."
)

_REQUEST_TYPE_PATTERNS: tuple[tuple[re.Pattern[str], CustomerRequestType], ...] = (
    (re.compile(r"\bcancell?(?:ation)?\b", re.IGNORECASE), CustomerRequestType.CANCELLATION),
    (re.compile(r"\b(?:return|pickup)\b", re.IGNORECASE), CustomerRequestType.RETURN),
    (re.compile(r"\b(?:extension|extend)\b", re.IGNORECASE), CustomerRequestType.EXTENSION),
)

_SEARCH_PREFIX_PATTERN = re.compile(
    r"^(?:(?:can|could|would)\s+you\s+|please\s+|kindly\s+|help\s+me\s+)*"
    r"(?:"
    r"i(?:\s+(?:want|need|would\s+like)|'d\s+like)\s+to\s+"
    r"(?:rent|search(?:\s+for)?|browse|list|show(?:\s+me)?|display|find(?:\s+me)?|look\s+for)"
    r"|search(?:\s+for)?|browse|list|show(?:\s+me)?|display|find(?:\s+me)?|"
    r"tell\s+me|(?:i(?:'m|\s+am)\s+)?(?:look\s+for|looking\s+for)|"
    r"do\s+you\s+have|have\s+you\s+got|got\s+any|are\s+there\s+any|"
    r"what|which"
    r")(?:\s+|$)",
    re.IGNORECASE,
)
_RECOMMENDATION_PREFIX_PATTERN = re.compile(
    r"^(?:can\s+you\s+|could\s+you\s+|please\s+)?"
    r"(?:(?:what|which)\s+(?:do\s+you\s+)?(?:recommend|suggest)|"
    r"what\s+should\s+i\s+rent|"
    r"what(?:'s|\s+is|\s+are)\s+(?:the\s+)?(?:best|top)|"
    r"help\s+me\s+(?:choose|pick|decide)|"
    r"any\s+(?:recommendations?|suggestions?)(?:\s+for)?|"
    r"(?:recommend|suggest)(?:\s+me)?)\s*",
    re.IGNORECASE,
)
_RECOMMENDATION_SUFFIX_PATTERN = re.compile(
    r"\b(?:what\s+do\s+you\s+(?:recommend|suggest)|"
    r"any\s+(?:recommendations?|suggestions?)|"
    r"should\s+i\s+(?:rent|get|pick|choose))\b",
    re.IGNORECASE,
)
_SEARCH_LEADING_ARTICLES_PATTERN = re.compile(
    r"^(?:a|an|the|some|any|all|available)\s+",
    re.IGNORECASE,
)
_SEARCH_LEADING_CONNECTORS_PATTERN = re.compile(
    r"^(?:in|from|with|and|for|to|of|at|least)\s+",
    re.IGNORECASE,
)
_SEARCH_TRAILING_CONNECTORS_PATTERN = re.compile(
    r"\s+(?:in|from|with|and|for|to|of)$",
    re.IGNORECASE,
)
_SEARCH_SUFFIX_PATTERN = re.compile(
    r"(?:^|\s+)(?:do\s+you\s+have|have\s+you\s+got|can\s+i\s+rent|"
    r"(?:are\s+)?available\s+(?:for|to)\s+rent|(?:are\s+)?(?:for|to)\s+rent|"
    r"(?:are\s+)?available|please|kindly)$",
    re.IGNORECASE,
)
_GENERIC_SEARCH_TERMS: frozenset[str] = frozenset(
    {
        "product",
        "products",
        "item",
        "items",
        "rental",
        "rentals",
        "rent",
        "available",
        "catalogue",
        "catalog",
        "all",
        "any",
        "some",
        "ones",
        "options",
        "in",
        "from",
        "with",
        "and",
        "for",
        "to",
        "of",
        "at",
        "is",
        "are",
    }
)

_QUANTITY_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"\b(?:with\s+)?(?:at\s+least|min(?:imum)?(?:\s+of)?)\s+(?P<qty>-?\d+)\s+"
        r"(?:units?|pieces?|items?|available|in\s+stock|left|qty|quantity)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:with\s+)?(?P<qty>-?\d+)\s*\+\s*(?:units?|pieces?|items?|available|in\s+stock)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:with\s+)?(?:available\s+quantity|stock|quantity)\s+(?:of\s+)?(?:at\s+least|>=)\s+"
        r"(?P<qty>-?\d+)\b",
        re.IGNORECASE,
    ),
)
_IN_STOCK_PATTERN = re.compile(
    r"\b(?:with\s+)?(?:currently\s+available|available\s+now|in\s+stock|ready\s+stock)\b",
    re.IGNORECASE,
)

_PRICE_RANGE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"\b(?:(?:with\s+)?(?:a\s+)?(?:daily\s+)?(?:rental\s+)?price\s+|costing\s+|rent\s+)?"
        r"between\s+(?:inr|rs\.?|rupees?|\u20b9)?\s*(?P<min>-?\d+(?:\.\d{1,2})?)\s+and\s+"
        r"(?:inr|rs\.?|rupees?|\u20b9)?\s*(?P<max>-?\d+(?:\.\d{1,2})?)"
        r"(?:\s*(?:rupees?|rs\.?|inr))?(?:\s*(?:/\s*day|per\s+day|a\s+day|daily))?(?!\w)",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:(?:with\s+)?(?:a\s+)?(?:daily\s+)?(?:rental\s+)?price\s+|costing\s+|rent\s+)?"
        r"from\s+(?:inr|rs\.?|rupees?|\u20b9)?\s*(?P<min>-?\d+(?:\.\d{1,2})?)\s+to\s+"
        r"(?:inr|rs\.?|rupees?|\u20b9)?\s*(?P<max>-?\d+(?:\.\d{1,2})?)"
        r"(?:\s*(?:rupees?|rs\.?|inr))?(?:\s*(?:/\s*day|per\s+day|a\s+day|daily))?(?!\w)",
        re.IGNORECASE,
    ),
)
_MAX_PRICE_PATTERN = re.compile(
    r"\b(?:(?:with\s+)?(?:a\s+)?(?:daily\s+)?(?:rental\s+)?price\s+|costing\s+)?"
    r"(?:under|below|less\s+than|at\s+most|up\s+to|upto|max(?:imum)?(?:\s+daily)?(?:\s+(?:rental\s+)?price)?(?:\s+of)?)\s+"
    r"(?:inr|rs\.?|rupees?|\u20b9)?\s*(?P<max>-?\d+(?:\.\d{1,2})?)"
    r"(?:\s*(?:rupees?|rs\.?|inr))?(?:\s*(?:/\s*day|per\s+day|a\s+day|daily))?(?!\w)",
    re.IGNORECASE,
)
_MIN_PRICE_PATTERN = re.compile(
    r"\b(?:(?:with\s+)?(?:a\s+)?(?:daily\s+)?(?:rental\s+)?price\s+|costing\s+)?"
    r"(?:above|over|more\s+than|at\s+least|starting\s+(?:at|from)|min(?:imum)?(?:\s+daily)?(?:\s+(?:rental\s+)?price)?(?:\s+of)?)\s+"
    r"(?:inr|rs\.?|rupees?|\u20b9)?\s*(?P<min>-?\d+(?:\.\d{1,2})?)"
    r"(?:\s*(?:rupees?|rs\.?|inr))?(?:\s*(?:/\s*day|per\s+day|a\s+day|daily))?(?!\w)",
    re.IGNORECASE,
)
_FEATURED_PATTERN = re.compile(r"\b(?:featured|highlighted|spotlight)\b", re.IGNORECASE)

_CATEGORY_ALIAS_MAP: dict[str, str] = {
    "jewelry": "jewellery",
}

_SLUG_TOKEN_PATTERN = re.compile(r"\b[a-z0-9]+(?:-[a-z0-9]+)+\b")
_DETAILS_EXTRACTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"\b(?:daily\s+)?(?:rental\s+)?(?:price|pricing|cost|rate|rates)\s+(?:of|for)\s+"
        r"(?P<target>[^.?!,;]{2,80})",
        re.IGNORECASE,
    ),
    re.compile(
        r"\bhow\s+much\s+(?:is|are|does)\s+(?P<target>[^.?!,;]{2,80}?)\s+"
        r"(?:cost|to\s+rent|per\s+day|a\s+day|daily)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:security\s+)?deposit\s+(?:of|for)\s+(?P<target>[^.?!,;]{2,80})",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:is)\s+(?P<target>[^.?!,;]{2,80}?)\s+(?:available|in\s+stock|out\s+of\s+stock)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:are)\s+(?:the|these|those)\s+(?P<target>[^.?!,;]{2,80}?)\s+"
        r"(?:available|in\s+stock|out\s+of\s+stock)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:check\s+)?availability\s+(?:of|for)\s+(?P<target>[^.?!,;]{2,80})",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:details|more\s+info(?:rmation)?|specifications?|specs|attributes?|features?)\s+"
        r"(?:of|for|about|on)\s+(?P<target>[^.?!,;]{2,80})",
        re.IGNORECASE,
    ),
    re.compile(
        r"\btell\s+me\s+(?:more\s+)?about\s+(?P<target>[^.?!,;]{2,80})",
        re.IGNORECASE,
    ),
)

_COMPARISON_LEADING_POLITENESS_PATTERN = re.compile(
    r"^(?:can\s+you\s+|could\s+you\s+|please\s+|help\s+me\s+)+",
    re.IGNORECASE,
)
_COMPARISON_TRAILING_FILLER_PATTERN = re.compile(
    r"\s*(?:side\s+by\s+side|for\s+me|please)\s*$",
    re.IGNORECASE,
)
_COMPARISON_PAIR_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"^how\s+does\s+(?P<first>.+?)\s+compare\s+(?:to|with)\s+(?P<second>.+)$",
        re.IGNORECASE,
    ),
    re.compile(
        r"^(?:what\s+(?:is|are)\s+the\s+differences?\s+between|differences?\s+between|"
        r"comparison\s+(?:of|between))\s+(?P<first>.+?)\s+and\s+(?P<second>.+)$",
        re.IGNORECASE,
    ),
    re.compile(
        r"^which\s+(?:one\s+)?(?:is\s+)?(?:better|cheaper|more\s+affordable|worth\s+it)"
        r"[:,]?\s+between\s+(?P<first>.+?)\s+and\s+(?P<second>.+)$",
        re.IGNORECASE,
    ),
    re.compile(
        r"^which\s+(?:one\s+)?(?:is\s+)?(?:better|cheaper|more\s+affordable|worth\s+it)"
        r"[:,]?\s+(?P<first>.+?)\s+or\s+(?P<second>.+)$",
        re.IGNORECASE,
    ),
    re.compile(
        r"^between\s+(?P<first>.+?)\s+and\s+(?P<second>.+?)[,:]?\s+"
        r"which\s+(?:one\s+)?(?:is\s+)?(?:better|cheaper|more\s+affordable|worth\s+it)$",
        re.IGNORECASE,
    ),
    re.compile(
        r"^(?:compare\s+)?(?P<first>.+?)\s+(?:vs\.?|versus)\s+(?P<second>.+)$",
        re.IGNORECASE,
    ),
    re.compile(
        r"^compare\s+(?P<first>.+?)\s+(?:and|with)\s+(?P<second>.+)$",
        re.IGNORECASE,
    ),
)
_COMPARISON_MULTI_SPLIT_PATTERN = re.compile(
    r"(?:,|\b(?:vs\.?|versus|and)\b)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ExtractedSearchFilters:
    """Structured catalogue search filters extracted from natural language."""

    query: str | None = None
    category_slug: str | None = None
    min_daily_price: Decimal | None = None
    max_daily_price: Decimal | None = None
    min_available_quantity: int | None = None
    is_featured: bool | None = None


def get_ai_settings_dep() -> AISettings:
    """Resolve AISettings from the single cached application Settings instance."""
    return get_settings().ai


def get_rag_service(
    settings: AISettings = Depends(get_ai_settings_dep),
) -> RAGService:
    ollama_client = OllamaClient(settings)
    embedding_service = EmbeddingService(settings, ollama_client)
    vector_store = SQLiteVectorStore(settings)
    return RAGService(
        settings=settings,
        ollama_client=ollama_client,
        embedding_service=embedding_service,
        vector_store=vector_store,
    )


def get_intent_classifier(
    settings: AISettings = Depends(get_ai_settings_dep),
) -> IntentClassifier:
    return IntentClassifier(max_message_length=settings.AI_MAX_INPUT_LENGTH)


def get_catalogue_service(
    db: Session = Depends(get_db),
) -> CatalogueService:
    return CatalogueService(db)


def get_recommendation_service(
    catalogue_service: CatalogueService = Depends(get_catalogue_service),
) -> RecommendationService:
    return RecommendationService(catalogue_service)


def get_comparison_service(
    catalogue_service: CatalogueService = Depends(get_catalogue_service),
) -> ProductComparisonService:
    return ProductComparisonService(catalogue_service)


async def enforce_request_size_limit(
    request: Request,
    settings: AISettings = Depends(get_ai_settings_dep),
) -> None:
    content_length = request.headers.get("content-length")
    if content_length is not None:
        try:
            length = int(content_length)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid Content-Length header.",
            ) from exc
        if length > settings.AI_MAX_REQUEST_BODY_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="Request payload exceeds maximum allowed size.",
            )

    body = await request.body()
    if len(body) > settings.AI_MAX_REQUEST_BODY_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Request payload exceeds maximum allowed size.",
        )


def _validate_turn_limits(
    payload: AssistantTurnRequest,
    settings: AISettings,
) -> None:
    if len(payload.message) > settings.AI_MAX_INPUT_LENGTH:
        raise ValueError(
            f"Message exceeds maximum allowed length of {settings.AI_MAX_INPUT_LENGTH} characters."
        )
    if len(payload.history) > settings.AI_MAX_HISTORY_MESSAGES:
        raise ValueError(
            f"History exceeds maximum allowed length of {settings.AI_MAX_HISTORY_MESSAGES} messages."
        )
    total_history_chars = sum(len(item.content) for item in payload.history)
    if total_history_chars > settings.AI_MAX_HISTORY_TOTAL_CHARS:
        raise ValueError(
            f"History exceeds maximum total length of {settings.AI_MAX_HISTORY_TOTAL_CHARS} characters."
        )


def _to_product_response(product: CatalogueProduct) -> CatalogueProductResponse:
    return CatalogueProductResponse(
        id=product.id,
        name=product.name,
        slug=product.slug,
        description=product.description,
        daily_rental_price=product.daily_rental_price,
        security_deposit=product.security_deposit,
        category_name=product.category_name,
        category_slug=product.category_slug,
        images=[
            CatalogueProductImageResponse(
                image_url=image.image_url,
                alt_text=image.alt_text,
                display_order=image.display_order,
                is_primary=image.is_primary,
            )
            for image in product.images
        ],
        attributes=[
            CatalogueProductAttributeResponse(
                name=attribute.name,
                value=attribute.value,
            )
            for attribute in product.attributes
        ],
        available_quantity=product.available_quantity,
    )


def _remove_span(text: str, start: int, end: int) -> str:
    combined = f"{text[:start]} {text[end:]}"
    return " ".join(combined.split())


def _extract_category_filter(
    text: str,
    active_categories: Sequence[CatalogueCategory],
) -> tuple[str | None, str]:
    sorted_categories = sorted(
        active_categories,
        key=lambda cat: max(len(cat.name), len(cat.slug)),
        reverse=True,
    )
    for category in sorted_categories:
        candidates = [category.name, category.slug]
        for alias, target_slug in _CATEGORY_ALIAS_MAP.items():
            if category.slug.lower() == target_slug:
                candidates.append(alias)

        for candidate in candidates:
            escaped = re.escape(candidate)
            explicit_pattern = re.compile(
                rf"\b(?:(?:in|from|under)\s+(?:the\s+)?{escaped}(?:\s+category)?|"
                rf"{escaped}\s+category)\b",
                re.IGNORECASE,
            )
            match = explicit_pattern.search(text)
            if match is not None:
                return category.slug, _remove_span(text, match.start(), match.end())

            bare_pattern = re.compile(rf"\b{escaped}\b", re.IGNORECASE)
            match = bare_pattern.search(text)
            if match is not None:
                return category.slug, _remove_span(text, match.start(), match.end())

    return None, text


def _clean_residual_search_query(text: str) -> str | None:
    cleaned = text.strip().rstrip("?.! ")

    previous = None
    while cleaned and cleaned != previous:
        previous = cleaned
        cleaned = _SEARCH_PREFIX_PATTERN.sub("", cleaned).strip(" .?!,;:")
        cleaned = _SEARCH_LEADING_ARTICLES_PATTERN.sub("", cleaned).strip(" .?!,;:")
        # Strip trailing instruction phrases (e.g. "for rent", "available") before peeling leading connectors.
        cleaned = _SEARCH_SUFFIX_PATTERN.sub("", cleaned).strip(" .?!,;:")
        cleaned = _SEARCH_LEADING_CONNECTORS_PATTERN.sub("", cleaned).strip(" .?!,;:")
        cleaned = _SEARCH_TRAILING_CONNECTORS_PATTERN.sub("", cleaned).strip(" .?!,;:")

    if not cleaned or cleaned.lower() in _GENERIC_SEARCH_TERMS:
        return None
    return cleaned


def _clean_recommendation_query(text: str | None) -> str | None:
    if not text:
        return None
    cleaned = _RECOMMENDATION_SUFFIX_PATTERN.sub("", text).strip(" .?!,;:")
    cleaned = _RECOMMENDATION_PREFIX_PATTERN.sub("", cleaned).strip()
    return _clean_residual_search_query(cleaned)


def _extract_search_filters(
    message: str,
    active_categories: Sequence[CatalogueCategory],
) -> ExtractedSearchFilters:
    working = " ".join(message.strip().rstrip("?.! ").split())
    min_available_quantity: int | None = None
    min_daily_price: Decimal | None = None
    max_daily_price: Decimal | None = None
    is_featured: bool | None = None

    for pattern in _QUANTITY_PATTERNS:
        match = pattern.search(working)
        if match is not None:
            min_available_quantity = int(match.group("qty"))
            working = _remove_span(working, match.start(), match.end())
            break

    if min_available_quantity is None:
        in_stock_match = _IN_STOCK_PATTERN.search(working)
        if in_stock_match is not None:
            min_available_quantity = 1
            working = _remove_span(working, in_stock_match.start(), in_stock_match.end())

    for pattern in _PRICE_RANGE_PATTERNS:
        match = pattern.search(working)
        if match is not None:
            min_daily_price = Decimal(match.group("min"))
            max_daily_price = Decimal(match.group("max"))
            working = _remove_span(working, match.start(), match.end())
            break

    if min_daily_price is None and max_daily_price is None:
        max_match = _MAX_PRICE_PATTERN.search(working)
        if max_match is not None:
            max_daily_price = Decimal(max_match.group("max"))
            working = _remove_span(working, max_match.start(), max_match.end())

        min_match = _MIN_PRICE_PATTERN.search(working)
        if min_match is not None:
            min_daily_price = Decimal(min_match.group("min"))
            working = _remove_span(working, min_match.start(), min_match.end())

    featured_match = _FEATURED_PATTERN.search(working)
    if featured_match is not None:
        is_featured = True
        working = _remove_span(working, featured_match.start(), featured_match.end())

    category_slug, working = _extract_category_filter(working, active_categories)
    residual_query = _clean_residual_search_query(working)

    return ExtractedSearchFilters(
        query=residual_query,
        category_slug=category_slug,
        min_daily_price=min_daily_price,
        max_daily_price=max_daily_price,
        min_available_quantity=min_available_quantity,
        is_featured=is_featured,
    )


def _clean_comparison_identifier(raw_identifier: str) -> str:
    cleaned = raw_identifier.strip(" \t\r\n.?!,;:-\"'`")
    return " ".join(cleaned.split())


def _extract_comparison_identifiers(message: str) -> tuple[str, str] | None:
    normalized = " ".join(message.strip().split())
    normalized = normalized.rstrip("?.!;:, ")
    normalized = _COMPARISON_LEADING_POLITENESS_PATTERN.sub("", normalized).strip()
    normalized = _COMPARISON_TRAILING_FILLER_PATTERN.sub("", normalized).strip(" .?!,;:")

    for pattern in _COMPARISON_PAIR_PATTERNS:
        match = pattern.match(normalized)
        if match is None:
            continue

        first = _clean_comparison_identifier(match.group("first"))
        second = _clean_comparison_identifier(match.group("second"))
        if not first or not second:
            return None

        if (
            _COMPARISON_MULTI_SPLIT_PATTERN.search(first) is not None
            or _COMPARISON_MULTI_SPLIT_PATTERN.search(second) is not None
        ):
            return None

        return first, second

    return None


def _lookup_verified_product(
    message: str,
    catalogue_service: CatalogueService,
) -> CatalogueProduct | None:
    lowered = message.lower()
    for slug_candidate in _SLUG_TOKEN_PATTERN.findall(lowered):
        product = catalogue_service.get_product_by_slug(slug_candidate)
        if product is not None:
            return product

    for pattern in _DETAILS_EXTRACTION_PATTERNS:
        match = pattern.search(message)
        if match is None:
            continue
        target = match.group("target").strip(" .?!,;:")
        target = _SEARCH_LEADING_ARTICLES_PATTERN.sub("", target).strip()
        if not target:
            continue
        matches = catalogue_service.search_products(query=target, limit=2)
        if len(matches) == 1:
            return matches[0]
        return None

    return None


_SINGULARIZATION_EXCEPTIONS: frozenset[str] = frozenset(
    {
        "always",
        "canvas",
        "chaos",
        "economics",
        "ethics",
        "hers",
        "his",
        "lens",
        "mathematics",
        "news",
        "ours",
        "perhaps",
        "physics",
        "politics",
        "series",
        "sometimes",
        "species",
        "theirs",
        "this",
        "yours",
    }
)


def _singularize_search_query(query: str | None) -> str | None:
    """Return a conservative singular fallback for the final search word."""
    if not query:
        return None

    prefix, separator, word = query.rpartition(" ")
    word = word if separator else query
    lower_word = word.lower()

    if len(word) <= 3 or lower_word in _SINGULARIZATION_EXCEPTIONS:
        return None

    if lower_word == "lenses":
        singular = word[:-2]
    elif lower_word.endswith("ies") and len(word) > 4:
        singular = word[:-3] + "y"
    elif lower_word.endswith(("ches", "shes", "xes", "zes", "sses")):
        singular = word[:-2]
    elif lower_word.endswith("s") and not lower_word.endswith(("ss", "us", "is")):
        singular = word[:-1]
    else:
        return None

    return f"{prefix} {singular}" if separator else singular


def _handle_product_search(
    message: str,
    catalogue_service: CatalogueService,
) -> AssistantTurnResponse:
    active_categories = catalogue_service.get_active_categories()
    filters = _extract_search_filters(message, active_categories)
    products = catalogue_service.search_products(
        query=filters.query,
        category_slug=filters.category_slug,
        min_daily_price=filters.min_daily_price,
        max_daily_price=filters.max_daily_price,
        min_available_quantity=filters.min_available_quantity,
        is_featured=filters.is_featured,
    )
    if not products and filters.query:
        singular_query = _singularize_search_query(filters.query)
        if singular_query and singular_query != filters.query:
            products = catalogue_service.search_products(
                query=singular_query,
                category_slug=filters.category_slug,
                min_daily_price=filters.min_daily_price,
                max_daily_price=filters.max_daily_price,
                min_available_quantity=filters.min_available_quantity,
                is_featured=filters.is_featured,
            )

    if not products:
        only_featured_filter = (
            filters.is_featured is True
            and filters.query is None
            and filters.category_slug is None
            and filters.min_daily_price is None
            and filters.max_daily_price is None
            and filters.min_available_quantity is None
        )
        answer = (
            "There are no featured products marked in our active catalogue right now. "
            "Please try searching by category, product name, or daily price range."
            if only_featured_filter
            else (
                "I could not find any matching active products in our catalogue right now. "
                "Please try searching with a different product name, category, or filter range."
            )
        )
        return AssistantTurnResponse(
            answer=answer,
            sources=[],
            products=[],
            grounded=False,
            model=None,
            intent=AssistantIntent.PRODUCT_SEARCH,
            status="no_results",
        )

    product_responses = [_to_product_response(product) for product in products]
    count = len(product_responses)
    noun = "product" if count == 1 else "products"
    return AssistantTurnResponse(
        answer=(
            f"I found {count} active {noun} in our catalogue. "
            "Displayed availability is informational only and does not guarantee booking or reservation."
        ),
        sources=[],
        products=product_responses,
        grounded=True,
        model=None,
        intent=AssistantIntent.PRODUCT_SEARCH,
        status="ok",
    )


def _handle_product_details(
    message: str,
    catalogue_service: CatalogueService,
) -> AssistantTurnResponse:
    product = _lookup_verified_product(message, catalogue_service)
    if product is None:
        return AssistantTurnResponse(
            answer=(
                "I could not uniquely identify that product in our active catalogue. "
                "Please share the exact product name or slug so I can check verified details for you."
            ),
            sources=[],
            products=[],
            grounded=False,
            model=None,
            intent=AssistantIntent.PRODUCT_DETAILS,
            status="clarification",
        )

    product_response = _to_product_response(product)
    daily_price = format(product.daily_rental_price, "f")
    deposit = format(product.security_deposit, "f")
    return AssistantTurnResponse(
        answer=(
            f"{product.name} ({product.category_name}) has a daily rental price of INR {daily_price}, "
            f"a security deposit of INR {deposit}, and currently shows {product.available_quantity} unit(s) available. "
            "Displayed availability is informational only and does not guarantee booking or reservation."
        ),
        sources=[],
        products=[product_response],
        grounded=True,
        model=None,
        intent=AssistantIntent.PRODUCT_DETAILS,
        status="ok",
    )


def _handle_product_recommendation(
    message: str,
    catalogue_service: CatalogueService,
    recommendation_service: RecommendationService,
) -> AssistantTurnResponse:
    active_categories = catalogue_service.get_active_categories()
    filters = _extract_search_filters(message, active_categories)
    recommendation_query = _clean_recommendation_query(filters.query)

    if filters.min_available_quantity is not None:
        recommendation_query = (
            f"{recommendation_query or ''} at least "
            f"{filters.min_available_quantity} available"
        ).strip()

    if filters.is_featured is True:
        recommendation_query = (
            f"{recommendation_query or ''} featured"
        ).strip()

    recommendations = recommendation_service.recommend_products(
        query=recommendation_query,
        category_slug=filters.category_slug,
        min_daily_price=filters.min_daily_price,
        max_daily_price=filters.max_daily_price,
    )
    if not recommendations:
        return AssistantTurnResponse(
            answer=(
                "I could not find any matching in-stock products in our active catalogue to recommend right now. "
                "Please try broadening your request, category, or daily budget."
            ),
            sources=[],
            products=[],
            grounded=False,
            model=None,
            intent=AssistantIntent.PRODUCT_RECOMMENDATION,
            status="no_results",
        )

    product_responses = [_to_product_response(rec.product) for rec in recommendations]
    highlighted = ", ".join(
        f"{rec.product.name} (INR {format(rec.product.daily_rental_price, 'f')}/day)"
        for rec in recommendations[:3]
    )
    count = len(product_responses)
    noun = "recommendation" if count == 1 else "recommendations"
    return AssistantTurnResponse(
        answer=(
            f"Here are {count} verified catalogue {noun} based on current in-stock items: {highlighted}. "
            "Displayed availability is informational only and does not guarantee booking or reservation."
        ),
        sources=[],
        products=product_responses,
        grounded=True,
        model=None,
        intent=AssistantIntent.PRODUCT_RECOMMENDATION,
        status="ok",
    )


def _format_comparison_answer(comparison: ProductComparison) -> str:
    first = comparison.first_product
    second = comparison.second_product

    if comparison.same_category:
        category_summary = f"Both belong to the {first.category_name} category."
    else:
        category_summary = (
            f"{first.name} belongs to {first.category_name}, while "
            f"{second.name} belongs to {second.category_name}."
        )

    first_price = format(first.daily_rental_price, "f")
    second_price = format(second.daily_rental_price, "f")
    price_diff = format(comparison.daily_rental_price_difference, "f")
    if comparison.lower_daily_price_slug == first.slug:
        price_summary = (
            f"Daily rental price: {first.name} is INR {first_price}/day vs "
            f"INR {second_price}/day for {second.name} ({first.name} is cheaper by INR {price_diff}/day)."
        )
    elif comparison.lower_daily_price_slug == second.slug:
        price_summary = (
            f"Daily rental price: {first.name} is INR {first_price}/day vs "
            f"INR {second_price}/day for {second.name} ({second.name} is cheaper by INR {price_diff}/day)."
        )
    else:
        price_summary = f"Daily rental price: both cost INR {first_price}/day."

    first_deposit = format(first.security_deposit, "f")
    second_deposit = format(second.security_deposit, "f")
    deposit_diff = format(comparison.security_deposit_difference, "f")
    if comparison.lower_security_deposit_slug == first.slug:
        deposit_summary = (
            f"Security deposit: {first.name} is INR {first_deposit} vs "
            f"INR {second_deposit} for {second.name} ({first.name} is lower by INR {deposit_diff})."
        )
    elif comparison.lower_security_deposit_slug == second.slug:
        deposit_summary = (
            f"Security deposit: {first.name} is INR {first_deposit} vs "
            f"INR {second_deposit} for {second.name} ({second.name} is lower by INR {deposit_diff})."
        )
    else:
        deposit_summary = f"Security deposit: both require INR {first_deposit}."

    if comparison.higher_availability_slug == first.slug:
        availability_summary = (
            f"Current availability: {first.name} has {first.available_quantity} unit(s) available vs "
            f"{second.available_quantity} unit(s) for {second.name} ({first.name} has greater availability)."
        )
    elif comparison.higher_availability_slug == second.slug:
        availability_summary = (
            f"Current availability: {first.name} has {first.available_quantity} unit(s) available vs "
            f"{second.available_quantity} unit(s) for {second.name} ({second.name} has greater availability)."
        )
    else:
        availability_summary = (
            f"Current availability: both currently show {first.available_quantity} unit(s) available."
        )

    if comparison.attribute_comparisons:
        attr_parts: list[str] = []
        for attr in comparison.attribute_comparisons:
            if attr.first_value is not None and attr.second_value is not None:
                if attr.is_equal:
                    attr_parts.append(f"{attr.name}: both {attr.first_value}")
                else:
                    attr_parts.append(
                        f"{attr.name}: {first.name} is {attr.first_value}, {second.name} is {attr.second_value}"
                    )
            elif attr.first_value is not None:
                attr_parts.append(
                    f"{attr.name}: {first.name} has {attr.first_value} (not listed for {second.name})"
                )
            elif attr.second_value is not None:
                attr_parts.append(
                    f"{attr.name}: {second.name} has {attr.second_value} (not listed for {first.name})"
                )
        attribute_summary = "Public attributes: " + "; ".join(attr_parts) + "."
    else:
        attribute_summary = "Public attributes: no public attributes are listed for either product."

    return (
        f"Comparison between {first.name} and {second.name}: "
        f"{category_summary} {price_summary} {deposit_summary} "
        f"{availability_summary} {attribute_summary} "
        "Displayed availability is informational only and does not guarantee booking or reservation."
    )


def _handle_product_comparison(
    message: str,
    comparison_service: ProductComparisonService,
) -> AssistantTurnResponse:
    extracted = _extract_comparison_identifiers(message)
    if extracted is None:
        return _clarification_response(
            intent=AssistantIntent.PRODUCT_COMPARISON,
            answer=(
                "Please share the exact names or slugs of the two active products you would like to compare "
                "(for example: 'Compare Product A and Product B')."
            ),
        )

    first_identifier, second_identifier = extracted
    try:
        comparison = comparison_service.compare_products(first_identifier, second_identifier)
    except AmbiguousComparisonProductError as exc:
        return _clarification_response(
            intent=AssistantIntent.PRODUCT_COMPARISON,
            answer=(
                f"Multiple active products matched '{exc.identifier}'. "
                "Please provide the exact product names or slugs for both items you would like to compare."
            ),
        )
    except ProductNotFoundForComparisonError as exc:
        return _clarification_response(
            intent=AssistantIntent.PRODUCT_COMPARISON,
            answer=(
                f"I could not find an active product matching '{exc.identifier}'. "
                "Please provide the exact names or slugs of both active products you would like to compare."
            ),
        )
    except (InvalidComparisonInputError, ComparisonError):
        return _clarification_response(
            intent=AssistantIntent.PRODUCT_COMPARISON,
            answer=(
                "Please provide two distinct, valid active product names or slugs to compare "
                "(for example: 'Compare Product A and Product B')."
            ),
        )

    return AssistantTurnResponse(
        answer=_format_comparison_answer(comparison),
        sources=[],
        products=[
            _to_product_response(comparison.first_product),
            _to_product_response(comparison.second_product),
        ],
        grounded=True,
        model=None,
        intent=AssistantIntent.PRODUCT_COMPARISON,
        status="ok",
    )


def _clarification_response(
    *,
    intent: AssistantIntent,
    answer: str,
) -> AssistantTurnResponse:
    return AssistantTurnResponse(
        answer=answer,
        sources=[],
        products=[],
        grounded=False,
        model=None,
        intent=intent,
        status="clarification",
    )


def _to_customer_order_item_summary(
    item,
) -> CustomerOrderItemSummary:
    return CustomerOrderItemSummary(
        product_id=item.product_id,
        product_name_snapshot=item.product_name,
        daily_rental_price_snapshot=item.daily_rental_price,
        security_deposit_snapshot=item.security_deposit,
        rental_start_date=item.rental_start_date,
        rental_duration_days=item.rental_duration_days,
        rental_end_date=item.rental_end_date,
        quantity=item.quantity,
    )


def _to_customer_order_summary(
    order,
    items=(),
) -> CustomerOrderSummary:
    return CustomerOrderSummary(
        id=order.id,
        order_reference=order.order_reference,
        status=order.status,
        payment_method=order.payment_method,
        rental_subtotal=order.rental_subtotal,
        discount_amount=order.discount_amount,
        delivery_fee=order.delivery_fee,
        security_deposit=order.security_deposit,
        estimated_total=order.estimated_total,
        created_at=order.created_at,
        updated_at=getattr(order, "updated_at", None),
        items=list(items),
    )


def _to_customer_payment_summary(payment: Payment) -> CustomerPaymentSummary:
    """Map a Payment record to a customer-safe summary excluding provider and transaction refs."""
    return CustomerPaymentSummary(
        id=payment.id,
        order_id=payment.order_id,
        payment_method=payment.payment_method,
        status=payment.status,
        amount=payment.amount,
        currency=payment.currency,
        created_at=payment.created_at,
        updated_at=payment.updated_at,
    )


def _to_customer_refund_summary(refund: Refund) -> CustomerRefundSummary:
    """Map a Refund record to a customer-safe summary excluding external references."""
    return CustomerRefundSummary(
        id=refund.id,
        order_id=refund.order_id,
        payment_id=refund.payment_id,
        amount=refund.amount,
        status=refund.status,
        reason=refund.reason,
        created_at=refund.created_at,
        updated_at=refund.updated_at,
    )


def _to_customer_request_summary(
    customer_request: CustomerRequest,
) -> CustomerRequestSummary:
    """Map a CustomerRequest record to a customer-safe summary excluding admin fields."""
    return CustomerRequestSummary(
        id=customer_request.id,
        order_id=customer_request.order_id,
        request_type=customer_request.request_type,
        status=customer_request.status,
        reason=customer_request.reason,
        requested_extension_days=customer_request.requested_extension_days,
        reviewed_at=customer_request.reviewed_at,
        created_at=customer_request.created_at,
        updated_at=customer_request.updated_at,
    )


def _extract_order_references(message: str) -> list[str]:
    """Extract unique normalized ORD-YYYYMMDD-XXXXXXXX references from a message."""
    matches = [match.group(0).upper() for match in _ORDER_REFERENCE_EXTRACT_PATTERN.finditer(message)]
    return list(dict.fromkeys(matches))


def _format_order_status_label(status_value: Any) -> str:
    raw = status_value.value if hasattr(status_value, "value") else str(status_value)
    return raw.replace("_", " ")


def _extract_requested_customer_request_type(
    message: str,
) -> CustomerRequestType | None:
    """Identify a single requested CustomerRequestType if explicitly mentioned."""
    matched_types = {
        request_type
        for pattern, request_type in _REQUEST_TYPE_PATTERNS
        if pattern.search(message) is not None
    }
    if len(matched_types) == 1:
        return next(iter(matched_types))
    return None


def _resolve_single_customer_order(
    db: Session,
    *,
    current_user: User,
    message: str,
    intent: AssistantIntent,
    empty_data: CustomerAssistantData,
) -> tuple[Order | None, AssistantTurnResponse | None]:
    """Validate optional ORD-YYYYMMDD-XXXXXXXX references against the authenticated customer."""
    references = _extract_order_references(message)
    if len(references) > 1:
        return None, _clarification_response(
            intent=intent,
            answer=(
                "I found multiple order references in your message. "
                "Please share one order reference at a time so I can check it for you."
            ),
        )

    if len(references) == 1:
        extracted_reference = references[0]
        order = db.scalar(
            select(Order).where(
                Order.order_reference == extracted_reference,
                Order.user_id == current_user.id,
            )
        )
        if order is None:
            return None, AssistantTurnResponse(
                answer=(
                    f"I could not find an order with reference {extracted_reference} "
                    "in your account."
                ),
                sources=[],
                products=[],
                customer_data=empty_data,
                grounded=False,
                model=None,
                intent=intent,
                status="no_results",
            )
        return order, None

    return None, None


def _handle_customer_order_query(
    *,
    message: str,
    current_user: User,
    db: Session,
) -> AssistantTurnResponse:
    """Handle read-only authenticated customer order lookups (recent list or explicit reference)."""
    scoped_order, early_response = _resolve_single_customer_order(
        db,
        current_user=current_user,
        message=message,
        intent=AssistantIntent.CUSTOMER_ORDER_QUERY,
        empty_data=CustomerAssistantData(orders=[]),
    )
    if early_response is not None:
        return early_response

    if scoped_order is not None:
        order_detail = get_customer_order_detail(
            db,
            user=current_user,
            order_id=scoped_order.id,
        )
        detail_header = getattr(order_detail, "order", order_detail)
        detail_items = getattr(order_detail, "items", [])
        mapped_items = [_to_customer_order_item_summary(item) for item in detail_items]
        order_summary = _to_customer_order_summary(detail_header, items=mapped_items)

        status_label = _format_order_status_label(order_summary.status)
        item_count = len(order_summary.items)
        item_noun = "item" if item_count == 1 else "items"
        total_formatted = format(order_summary.estimated_total, "f")

        return AssistantTurnResponse(
            answer=(
                f"Order {order_summary.order_reference} is currently {status_label}, "
                f"includes {item_count} rental {item_noun}, and has an estimated total of "
                f"INR {total_formatted}."
            ),
            sources=[],
            products=[],
            customer_data=CustomerAssistantData(orders=[order_summary]),
            grounded=True,
            model=None,
            intent=AssistantIntent.CUSTOMER_ORDER_QUERY,
            status="ok",
        )

    order_list = list_customer_orders(
        db,
        user=current_user,
        offset=0,
        limit=10,
    )
    raw_orders = getattr(order_list, "items", None)
    if raw_orders is None:
        raw_orders = getattr(order_list, "orders", [])

    order_summaries = [_to_customer_order_summary(order) for order in raw_orders]
    if not order_summaries:
        return AssistantTurnResponse(
            answer="You do not have any orders in your account yet.",
            sources=[],
            products=[],
            customer_data=CustomerAssistantData(orders=[]),
            grounded=False,
            model=None,
            intent=AssistantIntent.CUSTOMER_ORDER_QUERY,
            status="no_results",
        )

    count = len(order_summaries)
    order_noun = "order" if count == 1 else "orders"
    highlighted = ", ".join(
        f"{summary.order_reference} ({_format_order_status_label(summary.status)})"
        for summary in order_summaries[:3]
    )
    return AssistantTurnResponse(
        answer=f"You have {count} recent {order_noun}: {highlighted}.",
        sources=[],
        products=[],
        customer_data=CustomerAssistantData(orders=order_summaries),
        grounded=True,
        model=None,
        intent=AssistantIntent.CUSTOMER_ORDER_QUERY,
        status="ok",
    )


def _handle_payment_status_query(
    *,
    message: str,
    current_user: User,
    db: Session,
) -> AssistantTurnResponse:
    """Handle read-only authenticated customer payment status lookups."""
    scoped_order, early_response = _resolve_single_customer_order(
        db,
        current_user=current_user,
        message=message,
        intent=AssistantIntent.PAYMENT_STATUS,
        empty_data=CustomerAssistantData(payments=[]),
    )
    if early_response is not None:
        return early_response

    stmt = (
        select(Payment, Order.order_reference)
        .join(Order, Payment.order_id == Order.id)
        .where(Order.user_id == current_user.id)
    )
    if scoped_order is not None:
        stmt = stmt.where(Payment.order_id == scoped_order.id)

    rows = db.execute(
        stmt.order_by(Payment.created_at.desc(), Payment.id.desc()).limit(10)
    ).all()

    if not rows:
        answer = (
            f"There are no payment records found for order {scoped_order.order_reference} "
            "in your account."
            if scoped_order is not None
            else "You do not have any payment records in your account."
        )
        return AssistantTurnResponse(
            answer=answer,
            sources=[],
            products=[],
            customer_data=CustomerAssistantData(payments=[]),
            grounded=False,
            model=None,
            intent=AssistantIntent.PAYMENT_STATUS,
            status="no_results",
        )

    payment_summaries = [_to_customer_payment_summary(payment) for payment, _ in rows]
    latest_payment, latest_order_ref = rows[0]
    status_desc = _PAYMENT_STATUS_DESCRIPTIONS[latest_payment.status]
    method_label = _format_order_status_label(latest_payment.payment_method)
    amount_str = format(latest_payment.amount, "f")

    if len(rows) == 1:
        answer = (
            f"Your payment of {latest_payment.currency} {amount_str} via {method_label} "
            f"for order {latest_order_ref} is currently {status_desc}."
        )
    else:
        recent_items = ", ".join(
            f"{order_ref} ({_format_order_status_label(payment.status)})"
            for payment, order_ref in rows[:3]
        )
        answer = (
            f"You have {len(rows)} recent payment records. Your most recent payment of "
            f"{latest_payment.currency} {amount_str} via {method_label} for order "
            f"{latest_order_ref} is currently {status_desc} (recent: {recent_items})."
        )

    return AssistantTurnResponse(
        answer=answer,
        sources=[],
        products=[],
        customer_data=CustomerAssistantData(payments=payment_summaries),
        grounded=True,
        model=None,
        intent=AssistantIntent.PAYMENT_STATUS,
        status="ok",
    )


def _handle_refund_status_query(
    *,
    message: str,
    current_user: User,
    db: Session,
) -> AssistantTurnResponse:
    """Handle read-only authenticated customer refund status lookups."""
    scoped_order, early_response = _resolve_single_customer_order(
        db,
        current_user=current_user,
        message=message,
        intent=AssistantIntent.REFUND_STATUS,
        empty_data=CustomerAssistantData(refunds=[]),
    )
    if early_response is not None:
        return early_response

    stmt = (
        select(Refund, Order.order_reference)
        .join(Order, Refund.order_id == Order.id)
        .where(Order.user_id == current_user.id)
    )
    if scoped_order is not None:
        stmt = stmt.where(Refund.order_id == scoped_order.id)

    rows = db.execute(
        stmt.order_by(Refund.created_at.desc(), Refund.id.desc()).limit(10)
    ).all()

    if not rows:
        answer = (
            f"There are no refund records found for order {scoped_order.order_reference} "
            "in your account."
            if scoped_order is not None
            else "You do not have any refund records in your account."
        )
        return AssistantTurnResponse(
            answer=answer,
            sources=[],
            products=[],
            customer_data=CustomerAssistantData(refunds=[]),
            grounded=False,
            model=None,
            intent=AssistantIntent.REFUND_STATUS,
            status="no_results",
        )

    refund_summaries = [_to_customer_refund_summary(refund) for refund, _ in rows]
    latest_refund, latest_order_ref = rows[0]
    status_desc = _REFUND_STATUS_DESCRIPTIONS[latest_refund.status]
    amount_str = format(latest_refund.amount, "f")

    if len(rows) == 1:
        answer = (
            f"Your refund of INR {amount_str} for order {latest_order_ref} "
            f"is currently {status_desc}."
        )
    else:
        recent_items = ", ".join(
            f"{order_ref} ({_format_order_status_label(refund.status)})"
            for refund, order_ref in rows[:3]
        )
        answer = (
            f"You have {len(rows)} recent refund records. Your most recent refund of "
            f"INR {amount_str} for order {latest_order_ref} is currently {status_desc} "
            f"(recent: {recent_items})."
        )

    return AssistantTurnResponse(
        answer=answer,
        sources=[],
        products=[],
        customer_data=CustomerAssistantData(refunds=refund_summaries),
        grounded=True,
        model=None,
        intent=AssistantIntent.REFUND_STATUS,
        status="ok",
    )


def _handle_customer_request_status_query(
    *,
    message: str,
    current_user: User,
    db: Session,
) -> AssistantTurnResponse:
    """Handle read-only authenticated customer cancellation, return, and extension request lookups."""
    scoped_order, early_response = _resolve_single_customer_order(
        db,
        current_user=current_user,
        message=message,
        intent=AssistantIntent.CUSTOMER_REQUEST_STATUS,
        empty_data=CustomerAssistantData(requests=[]),
    )
    if early_response is not None:
        return early_response

    requested_type = _extract_requested_customer_request_type(message)

    if scoped_order is not None:
        stmt = select(CustomerRequest).where(
            CustomerRequest.user_id == current_user.id,
            CustomerRequest.order_id == scoped_order.id,
        )
        if requested_type is not None:
            stmt = stmt.where(CustomerRequest.request_type == requested_type)
        requests = list(
            db.scalars(
                stmt.order_by(
                    CustomerRequest.created_at.desc(),
                    CustomerRequest.id.desc(),
                ).limit(10)
            ).all()
        )
    else:
        request_page = list_customer_requests(
            db,
            user=current_user,
            offset=0,
            limit=10,
        )
        raw_requests = list(request_page["items"])
        total_requests = int(request_page["total"])

        if requested_type is not None:
            requests = [
                req for req in raw_requests if req.request_type == requested_type
            ]
            if not requests and total_requests > len(raw_requests):
                requests = list(
                    db.scalars(
                        select(CustomerRequest)
                        .where(
                            CustomerRequest.user_id == current_user.id,
                            CustomerRequest.request_type == requested_type,
                        )
                        .order_by(
                            CustomerRequest.created_at.desc(),
                            CustomerRequest.id.desc(),
                        )
                        .limit(10)
                    ).all()
                )
        else:
            requests = raw_requests

    if not requests:
        type_label = (
            f"{_format_order_status_label(requested_type)} "
            if requested_type is not None
            else "submitted "
        )
        answer = (
            f"There are no {type_label}requests found for order {scoped_order.order_reference} "
            "in your account."
            if scoped_order is not None
            else f"You do not have any {type_label}requests in your account."
        )
        return AssistantTurnResponse(
            answer=answer,
            sources=[],
            products=[],
            customer_data=CustomerAssistantData(requests=[]),
            grounded=False,
            model=None,
            intent=AssistantIntent.CUSTOMER_REQUEST_STATUS,
            status="no_results",
        )

    order_ids = list({req.order_id for req in requests})
    order_refs_by_id: dict[str, str] = {}
    if order_ids:
        ref_rows = db.execute(
            select(Order.id, Order.order_reference).where(
                Order.id.in_(order_ids),
                Order.user_id == current_user.id,
            )
        ).all()
        order_refs_by_id = {order_id: order_ref for order_id, order_ref in ref_rows}

    request_summaries = [_to_customer_request_summary(req) for req in requests]
    latest_req = requests[0]
    type_label = _format_order_status_label(latest_req.request_type)
    status_desc = _CUSTOMER_REQUEST_STATUS_DESCRIPTIONS[latest_req.status]
    created_date = latest_req.created_at.strftime("%Y-%m-%d")
    order_ref = order_refs_by_id.get(latest_req.order_id)
    order_clause = f" for order {order_ref}" if order_ref else ""

    if len(requests) == 1:
        answer = (
            f"Your {type_label} request ({latest_req.id}){order_clause} "
            f"submitted on {created_date} is currently {status_desc}."
        )
    else:
        recent_items = ", ".join(
            f"{_format_order_status_label(req.request_type)} "
            f"({order_refs_by_id.get(req.order_id, 'order')}: "
            f"{_format_order_status_label(req.status)})"
            for req in requests[:3]
        )
        answer = (
            f"You have {len(requests)} matching requests. Your most recent {type_label} "
            f"request ({latest_req.id}){order_clause} submitted on {created_date} is "
            f"currently {status_desc} (recent: {recent_items})."
        )

    return AssistantTurnResponse(
        answer=answer,
        sources=[],
        products=[],
        customer_data=CustomerAssistantData(requests=request_summaries),
        grounded=True,
        model=None,
        intent=AssistantIntent.CUSTOMER_REQUEST_STATUS,
        status="ok",
    )


def _handle_customer_status_intent(
    *,
    intent: AssistantIntent,
    message: str,
    current_user: User | None,
    db: Session,
) -> AssistantTurnResponse:
    """Require an authenticated customer and dispatch supported read-only customer lookups."""
    if current_user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication is required to access your order, payment, refund, or request status.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if intent is AssistantIntent.CUSTOMER_ORDER_QUERY:
        return _handle_customer_order_query(
            message=message,
            current_user=current_user,
            db=db,
        )

    if intent is AssistantIntent.PAYMENT_STATUS:
        return _handle_payment_status_query(
            message=message,
            current_user=current_user,
            db=db,
        )

    if intent is AssistantIntent.REFUND_STATUS:
        return _handle_refund_status_query(
            message=message,
            current_user=current_user,
            db=db,
        )

    if intent is AssistantIntent.CUSTOMER_REQUEST_STATUS:
        return _handle_customer_request_status_query(
            message=message,
            current_user=current_user,
            db=db,
        )

    return _clarification_response(
        intent=intent,
        answer="Could you clarify which account status you would like me to check?",
    )


@router.post(
    "/turn",
    response_model=AssistantTurnResponse,
    summary="Handle a customer Jinjurli conversation turn with customer-safe RAG and catalogue lookup",
)
async def assistant_turn(
    payload: AssistantTurnRequest,
    current_user: User | None = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(enforce_request_size_limit),
    __: None = Depends(rate_limit_assistant_requests),
    settings: AISettings = Depends(get_ai_settings_dep),
    rag_service: RAGService = Depends(get_rag_service),
    intent_classifier: IntentClassifier = Depends(get_intent_classifier),
    catalogue_service: CatalogueService = Depends(get_catalogue_service),
    recommendation_service: RecommendationService = Depends(get_recommendation_service),
    comparison_service: ProductComparisonService = Depends(get_comparison_service),
) -> AssistantTurnResponse:
    if not settings.AI_ENABLED:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The AI assistant is currently disabled.",
        )

    try:
        _validate_turn_limits(payload, settings)
        intent = intent_classifier.classify(payload.message)

        if intent in _CUSTOMER_SPECIFIC_INTENTS:
            return _handle_customer_status_intent(
                intent=intent,
                message=payload.message,
                current_user=current_user,
                db=db,
            )

        unsupported_action = intent_classifier.classify_unsupported_action(payload.message)
        if unsupported_action is not None:
            return _clarification_response(
                intent=intent,
                answer=_UNSUPPORTED_ACTION_RESPONSES[unsupported_action],
            )

        if intent_classifier.is_capability_query(payload.message):
            return _clarification_response(
                intent=intent,
                answer=_CAPABILITY_GUIDANCE_ANSWER,
            )

        if intent is AssistantIntent.KNOWLEDGE_QUERY:
            result = await rag_service.answer_turn(
                message=payload.message,
                history=payload.history,
                model_tier=payload.model_tier,
            )
            return AssistantTurnResponse(
                answer=result.answer,
                sources=result.sources,
                products=[],
                grounded=result.grounded,
                model=result.model,
                intent=intent,
                status=result.status,
            )

        if intent is AssistantIntent.PRODUCT_SEARCH:
            return _handle_product_search(payload.message, catalogue_service)

        if intent is AssistantIntent.PRODUCT_DETAILS:
            return _handle_product_details(payload.message, catalogue_service)

        if intent is AssistantIntent.PRODUCT_RECOMMENDATION:
            return _handle_product_recommendation(
                payload.message,
                catalogue_service,
                recommendation_service,
            )

        if intent is AssistantIntent.PRODUCT_COMPARISON:
            return _handle_product_comparison(payload.message, comparison_service)

        return _clarification_response(
            intent=AssistantIntent.UNKNOWN,
            answer=(
                "Could you please clarify what you are looking for? "
                "I can help search our active rental catalogue, answer general LEASYT policy questions, "
                "or check your authenticated order, payment, refund, and request status."
            ),
        )
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except AIDisabledError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=exc.user_message,
        ) from exc
    except RateLimitExceededError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=exc.user_message,
            headers={"Retry-After": str(exc.retry_after_seconds)},
        ) from exc
    except OllamaTimeoutError as exc:
        logger.warning("Assistant Ollama timeout: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail=exc.user_message,
        ) from exc
    except (
        OllamaConnectionError,
        OllamaModelUnavailableError,
        OllamaResponseError,
        EmbeddingValidationError,
        VectorStoreCorruptedError,
        VectorStoreError,
    ) as exc:
        logger.warning("Assistant dependency failure [%s]: %s", exc.error_code, exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=exc.user_message,
        ) from exc
    except AIServiceError as exc:
        logger.warning("Assistant service error [%s]: %s", exc.error_code, exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=exc.user_message,
        ) from exc
    except Exception:
        logger.exception("Unhandled error in /api/v1/assistant/turn")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred while processing the assistant request.",
        )


@router.get(
    "/health",
    response_model=AssistantHealthResponse,
    summary="Assistant health and readiness diagnostics",
)
async def assistant_health(
    rag_service: RAGService = Depends(get_rag_service),
) -> AssistantHealthResponse:
    return await rag_service.get_health_status()


@router.get(
    "/ready",
    response_model=AssistantHealthResponse,
    summary="Strict readiness probe (200 when ready, 503 otherwise)",
)
async def assistant_ready(
    response: Response,
    rag_service: RAGService = Depends(get_rag_service),
) -> AssistantHealthResponse:
    health = await rag_service.get_health_status()
    if not health.ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return health