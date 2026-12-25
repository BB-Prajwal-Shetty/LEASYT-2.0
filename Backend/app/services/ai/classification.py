from __future__ import annotations

from enum import Enum

from app.core.ai_config import AISettings
from app.services.ai.exceptions import InvalidClassificationError


class DocumentClassification(str, Enum):
    """Strict document sensitivity classifications."""

    CUSTOMER_SAFE = "customer_safe"
    INTERNAL_BUSINESS = "internal_business"
    INTERNAL_TECHNICAL_SECURITY = "internal_technical_security"


CUSTOMER_ALLOWED_CLASSIFICATIONS: frozenset[DocumentClassification] = frozenset(
    {DocumentClassification.CUSTOMER_SAFE}
)

_CLASSIFICATION_ALIASES: dict[str, DocumentClassification] = {
    "customer_safe": DocumentClassification.CUSTOMER_SAFE,
    "customer-safe": DocumentClassification.CUSTOMER_SAFE,
    "internal_business": DocumentClassification.INTERNAL_BUSINESS,
    "internal-business": DocumentClassification.INTERNAL_BUSINESS,
    "internal_technical_security": DocumentClassification.INTERNAL_TECHNICAL_SECURITY,
    "internal-technical-security": DocumentClassification.INTERNAL_TECHNICAL_SECURITY,
}


def parse_classification(raw_value: str | None) -> DocumentClassification:
    """Strictly parse a classification label; never defaults or downgrades."""
    if raw_value is None or not isinstance(raw_value, str):
        raise InvalidClassificationError(
            "Classification is required and cannot be empty.",
            detail="Missing classification value",
        )

    normalized = raw_value.strip().lower()
    if not normalized:
        raise InvalidClassificationError(
            "Classification is required and cannot be empty.",
            detail="Blank classification value",
        )

    parsed = _CLASSIFICATION_ALIASES.get(normalized)
    if parsed is None:
        allowed = ", ".join(c.value for c in DocumentClassification)
        raise InvalidClassificationError(
            f"Unsupported classification '{raw_value}'. Allowed: {allowed}.",
            detail=f"Invalid classification: {raw_value}",
        )
    return parsed


def is_customer_safe(classification: DocumentClassification) -> bool:
    return classification in CUSTOMER_ALLOWED_CLASSIFICATIONS


def assert_customer_safe(classification: DocumentClassification) -> None:
    """Defense-in-depth guard for customer-facing retrieval paths."""
    if not is_customer_safe(classification):
        raise InvalidClassificationError(
            "Customer-facing retrieval only permits customer_safe documents.",
            detail=f"Blocked non-customer-safe classification: {classification.value}",
        )


def collection_name_for_classification(
    classification: DocumentClassification,
    settings: AISettings,
) -> str:
    """Resolve the isolated storage collection name for a classification."""
    if classification == DocumentClassification.CUSTOMER_SAFE:
        return settings.AI_CUSTOMER_COLLECTION_NAME
    if classification == DocumentClassification.INTERNAL_BUSINESS:
        return settings.AI_INTERNAL_BUSINESS_COLLECTION_NAME
    if classification == DocumentClassification.INTERNAL_TECHNICAL_SECURITY:
        return settings.AI_INTERNAL_TECH_COLLECTION_NAME
    raise InvalidClassificationError(f"Unknown classification: {classification}")
