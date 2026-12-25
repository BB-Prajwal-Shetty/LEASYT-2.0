"""Deterministic, customer-safe product recommendation service for Jinjurli."""

from dataclasses import dataclass
from decimal import Decimal
import re

from app.services.ai.catalogue_service import CatalogueProduct, CatalogueService

_TOKEN_PATTERN = re.compile(r"[a-z0-9]+")

_STOP_WORDS: frozenset[str] = frozenset(
    {
        "a",
        "an",
        "and",
        "any",
        "are",
        "best",
        "between",
        "can",
        "could",
        "day",
        "daily",
        "do",
        "find",
        "for",
        "from",
        "get",
        "good",
        "help",
        "i",
        "in",
        "is",
        "item",
        "items",
        "looking",
        "me",
        "my",
        "need",
        "of",
        "on",
        "options",
        "or",
        "pick",
        "please",
        "popular",
        "product",
        "products",
        "recommend",
        "recommendation",
        "recommendations",
        "rent",
        "rental",
        "rentals",
        "should",
        "show",
        "some",
        "something",
        "suggest",
        "suggestion",
        "suggestions",
        "the",
        "to",
        "top",
        "under",
        "want",
        "what",
        "which",
        "with",
        "would",
        "you",
    }
)


@dataclass(frozen=True)
class RecommendedProduct:
    """Customer-safe product recommendation with transparent ranking metadata."""

    product: CatalogueProduct
    relevance_score: int
    reasons: list[str]


class RecommendationService:
    """Deterministic recommendation engine backed exclusively by CatalogueService."""

    DEFAULT_LIMIT: int = 5
    MAX_LIMIT: int = 10
    _MAX_QUERY_TOKENS: int = 3

    def __init__(self, catalogue_service: CatalogueService) -> None:
        """Initialize the recommendation service with a CatalogueService instance."""
        if catalogue_service is None:
            raise ValueError("A valid CatalogueService instance is required.")
        self._catalogue = catalogue_service

    def recommend_products(
        self,
        query: str | None = None,
        category_slug: str | None = None,
        min_daily_price: Decimal | int | None = None,
        max_daily_price: Decimal | int | None = None,
        limit: int = DEFAULT_LIMIT,
    ) -> list[RecommendedProduct]:
        """Recommend active, in-stock products matching optional category and budget constraints."""
        normalized_query = self._validate_optional_text(query, "query")
        normalized_category = self._validate_optional_text(category_slug, "category_slug")
        if normalized_category is not None:
            normalized_category = normalized_category.lower()

        validated_min_price = self._validate_price(min_daily_price, "min_daily_price")
        validated_max_price = self._validate_price(max_daily_price, "max_daily_price")
        if (
            validated_min_price is not None
            and validated_max_price is not None
            and validated_min_price > validated_max_price
        ):
            raise ValueError("min_daily_price cannot exceed max_daily_price.")

        bounded_limit = self._validate_limit(limit)
        query_tokens = self._extract_query_tokens(normalized_query)

        candidates_by_id: dict[str, CatalogueProduct] = {}
        featured_ids: set[str] = set()

        featured_candidates = self._catalogue.search_products(
            query=None,
            category_slug=normalized_category,
            limit=CatalogueService.MAX_LIMIT,
            min_daily_price=validated_min_price,
            max_daily_price=validated_max_price,
            min_available_quantity=1,
            is_featured=True,
        )
        for product in featured_candidates:
            featured_ids.add(product.id)
            candidates_by_id.setdefault(product.id, product)

        broad_candidates = self._catalogue.search_products(
            query=None,
            category_slug=normalized_category,
            limit=CatalogueService.MAX_LIMIT,
            min_daily_price=validated_min_price,
            max_daily_price=validated_max_price,
            min_available_quantity=1,
        )
        for product in broad_candidates:
            candidates_by_id.setdefault(product.id, product)

        for token in query_tokens[: self._MAX_QUERY_TOKENS]:
            token_candidates = self._catalogue.search_products(
                query=token,
                category_slug=normalized_category,
                limit=CatalogueService.MAX_LIMIT,
                min_daily_price=validated_min_price,
                max_daily_price=validated_max_price,
                min_available_quantity=1,
            )
            for product in token_candidates:
                candidates_by_id.setdefault(product.id, product)

        eligible_products = [
            product
            for product in candidates_by_id.values()
            if self._is_eligible(
                product=product,
                category_slug=normalized_category,
                min_daily_price=validated_min_price,
                max_daily_price=validated_max_price,
            )
        ]
        if not eligible_products:
            return []

        scored: list[tuple[tuple[int, int, int, Decimal, str, str], RecommendedProduct]] = []
        has_budget = validated_min_price is not None or validated_max_price is not None

        for product in eligible_products:
            is_featured = product.id in featured_ids
            score, matched_token_count, reasons = self._score_product(
                product=product,
                normalized_query=normalized_query,
                query_tokens=query_tokens,
                requested_category_slug=normalized_category,
                is_featured=is_featured,
                has_budget=has_budget,
            )
            if query_tokens and matched_token_count == 0:
                continue

            sort_key = (
                -score,
                0 if is_featured else 1,
                -product.available_quantity,
                product.daily_rental_price,
                product.name.lower(),
                product.id,
            )
            recommendation = RecommendedProduct(
                product=product,
                relevance_score=score,
                reasons=reasons,
            )
            scored.append((sort_key, recommendation))

        scored.sort(key=lambda item: item[0])
        return [recommendation for _, recommendation in scored[:bounded_limit]]

    @staticmethod
    def _validate_optional_text(value: str | None, field_name: str) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError(f"{field_name} must be a string or None.")
        cleaned = " ".join(value.split())
        return cleaned or None

    @staticmethod
    def _validate_price(value: Decimal | int | None, field_name: str) -> Decimal | None:
        if value is None:
            return None
        if isinstance(value, (bool, float)) or not isinstance(value, (Decimal, int)):
            raise ValueError(f"{field_name} must be a Decimal or integer value.")
        decimal_value = value if isinstance(value, Decimal) else Decimal(value)
        if not decimal_value.is_finite():
            raise ValueError(f"{field_name} must be a finite Decimal value.")
        if decimal_value < Decimal("0"):
            raise ValueError(f"{field_name} cannot be negative.")
        return decimal_value

    @classmethod
    def _validate_limit(cls, limit: int) -> int:
        if isinstance(limit, bool) or not isinstance(limit, int):
            raise ValueError("limit must be an integer.")
        if limit < 1:
            raise ValueError("limit must be at least 1.")
        return min(limit, cls.MAX_LIMIT)

    @staticmethod
    def _extract_query_tokens(query: str | None) -> list[str]:
        if not query:
            return []
        seen: set[str] = set()
        tokens: list[str] = []
        for token in _TOKEN_PATTERN.findall(query.lower()):
            if len(token) < 2 or token in _STOP_WORDS or token in seen:
                continue
            seen.add(token)
            tokens.append(token)
        # Prioritize longer, more specific keywords when querying CatalogueService
        tokens.sort(key=lambda tok: (-len(tok), query.lower().find(tok)))
        return tokens

    @staticmethod
    def _is_eligible(
        *,
        product: CatalogueProduct,
        category_slug: str | None,
        min_daily_price: Decimal | None,
        max_daily_price: Decimal | None,
    ) -> bool:
        if product.available_quantity < 1:
            return False
        if category_slug is not None and product.category_slug.lower() != category_slug:
            return False
        if min_daily_price is not None and product.daily_rental_price < min_daily_price:
            return False
        if max_daily_price is not None and product.daily_rental_price > max_daily_price:
            return False
        return True

    @staticmethod
    def _score_product(
        *,
        product: CatalogueProduct,
        normalized_query: str | None,
        query_tokens: list[str],
        requested_category_slug: str | None,
        is_featured: bool,
        has_budget: bool,
    ) -> tuple[int, int, list[str]]:
        score = 0
        matched_token_count = 0
        reasons: list[str] = []

        name_lower = product.name.lower()
        description_lower = (product.description or "").lower()
        category_text = f"{product.category_name} {product.category_slug}".lower()
        attributes_text = " ".join(
            f"{attr.name} {attr.value}".lower() for attr in product.attributes
        )

        if query_tokens:
            if normalized_query and normalized_query.lower() in name_lower:
                score += 40

            for token in query_tokens:
                token_matched = False
                if token in name_lower:
                    score += 20
                    token_matched = True
                if token in attributes_text:
                    score += 12
                    token_matched = True
                if token in description_lower:
                    score += 10
                    token_matched = True
                if token in category_text:
                    score += 8
                    token_matched = True
                if token_matched:
                    matched_token_count += 1

            if matched_token_count > 0:
                reasons.append("Matches your request")

        if (
            requested_category_slug is not None
            and product.category_slug.lower() == requested_category_slug
        ):
            score += 25
            reasons.append("Matches requested category")

        if has_budget:
            reasons.append("Within your daily budget")

        availability_bonus = min(product.available_quantity, 5) * 3
        score += availability_bonus
        reasons.append("Currently in stock")

        if is_featured:
            score += 15
            reasons.append("Featured rental item")

        return score, matched_token_count, reasons