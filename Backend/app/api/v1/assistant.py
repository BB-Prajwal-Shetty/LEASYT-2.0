from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
import logging
import re

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.core.ai_config import AISettings
from app.core.assistant_rate_limit import rate_limit_assistant_requests
from app.core.config import get_settings
from app.database.connection import get_db
from app.schemas.assistant import (
    AssistantHealthResponse,
    AssistantTurnRequest,
    AssistantTurnResponse,
    CatalogueProductAttributeResponse,
    CatalogueProductImageResponse,
    CatalogueProductResponse,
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
from app.services.ai.intent_classifier import AssistantIntent, IntentClassifier
from app.services.ai.ollama_client import OllamaClient
from app.services.ai.rag_service import RAGService
from app.services.ai.recommendation_service import RecommendationService
from app.services.ai.vector_store import SQLiteVectorStore

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/assistant", tags=["Assistant"])

_SEARCH_PREFIX_PATTERN = re.compile(
    r"^(?:can\s+you\s+|could\s+you\s+|please\s+)?"
    r"(?:search(?:\s+for)?|browse|list|show\s+me|show|display|find|"
    r"look\s+for|looking\s+for|do\s+you\s+have|have\s+you\s+got|got\s+any|"
    r"are\s+there\s+any|i(?:\s+(?:want|need|would\s+like)|'d\s+like)\s+to\s+rent)\s*",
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
_SEARCH_LEADING_ARTICLES_PATTERN = re.compile(r"^(?:a|an|the|some|any|all)\s+", re.IGNORECASE)
_SEARCH_LEADING_CONNECTORS_PATTERN = re.compile(
    r"^(?:in|from|with|and|for|to|of|at|least)\s+",
    re.IGNORECASE,
)
_SEARCH_TRAILING_CONNECTORS_PATTERN = re.compile(
    r"\s+(?:in|from|with|and|for|to|of)$",
    re.IGNORECASE,
)
_SEARCH_SUFFIX_PATTERN = re.compile(
    r"\s+(?:available\s+(?:for|to)\s+rent|(?:for|to)\s+rent|available)$",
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
        "catalogue",
        "catalog",
        "all",
        "ones",
        "options",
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
        r"between\s+(?:inr|rs\.?|\u20b9)?\s*(?P<min>-?\d+(?:\.\d{1,2})?)\s+and\s+"
        r"(?:inr|rs\.?|\u20b9)?\s*(?P<max>-?\d+(?:\.\d{1,2})?)"
        r"(?:\s*(?:/\s*day|per\s+day|a\s+day|daily))?\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:(?:with\s+)?(?:a\s+)?(?:daily\s+)?(?:rental\s+)?price\s+|costing\s+|rent\s+)?"
        r"from\s+(?:inr|rs\.?|\u20b9)?\s*(?P<min>-?\d+(?:\.\d{1,2})?)\s+to\s+"
        r"(?:inr|rs\.?|\u20b9)?\s*(?P<max>-?\d+(?:\.\d{1,2})?)"
        r"(?:\s*(?:/\s*day|per\s+day|a\s+day|daily))?\b",
        re.IGNORECASE,
    ),
)
_MAX_PRICE_PATTERN = re.compile(
    r"\b(?:(?:with\s+)?(?:a\s+)?(?:daily\s+)?(?:rental\s+)?price\s+|costing\s+)?"
    r"(?:under|below|less\s+than|at\s+most|up\s+to|upto|max(?:imum)?(?:\s+daily)?(?:\s+(?:rental\s+)?price)?(?:\s+of)?)\s+"
    r"(?:inr|rs\.?|\u20b9)?\s*(?P<max>-?\d+(?:\.\d{1,2})?)"
    r"(?:\s*(?:/\s*day|per\s+day|a\s+day|daily))?\b",
    re.IGNORECASE,
)
_MIN_PRICE_PATTERN = re.compile(
    r"\b(?:(?:with\s+)?(?:a\s+)?(?:daily\s+)?(?:rental\s+)?price\s+|costing\s+)?"
    r"(?:above|over|more\s+than|at\s+least|starting\s+(?:at|from)|min(?:imum)?(?:\s+daily)?(?:\s+(?:rental\s+)?price)?(?:\s+of)?)\s+"
    r"(?:inr|rs\.?|\u20b9)?\s*(?P<min>-?\d+(?:\.\d{1,2})?)"
    r"(?:\s*(?:/\s*day|per\s+day|a\s+day|daily))?\b",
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
    cleaned = _SEARCH_PREFIX_PATTERN.sub("", cleaned).strip()
    cleaned = _SEARCH_LEADING_ARTICLES_PATTERN.sub("", cleaned).strip()
    cleaned = _SEARCH_SUFFIX_PATTERN.sub("", cleaned).strip(" .?!,;:")

    previous = None
    while cleaned and cleaned != previous:
        previous = cleaned
        cleaned = _SEARCH_LEADING_CONNECTORS_PATTERN.sub("", cleaned).strip()
        cleaned = _SEARCH_LEADING_ARTICLES_PATTERN.sub("", cleaned).strip()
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
    if not products:
        return AssistantTurnResponse(
            answer=(
                "I could not find any matching active products in our catalogue right now. "
                "Please try searching with a different product name, category, or filter range."
            ),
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


@router.post(
    "/turn",
    response_model=AssistantTurnResponse,
    summary="Handle a customer Jinjurli conversation turn with customer-safe RAG and catalogue lookup",
)
async def assistant_turn(
    payload: AssistantTurnRequest,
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
                "I can help search our active rental catalogue or answer questions about rental, deposit, and delivery policies."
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