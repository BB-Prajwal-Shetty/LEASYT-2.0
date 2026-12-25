"""Deterministic, customer-safe product comparison service for Jinjurli."""

from dataclasses import dataclass
from decimal import Decimal

from app.services.ai.catalogue_service import CatalogueProduct, CatalogueService


class ComparisonError(ValueError):
    """Base validation/lookup error for deterministic product comparisons."""


class InvalidComparisonInputError(ComparisonError):
    """Raised when comparison inputs are invalid or refer to the same product."""


class ProductNotFoundForComparisonError(ComparisonError):
    """Raised when a requested product cannot be found as an active item."""

    def __init__(self, identifier: str, message: str | None = None) -> None:
        self.identifier = identifier
        super().__init__(
            message or f"No active product matched '{identifier}' by exact name or slug."
        )


class AmbiguousComparisonProductError(ComparisonError):
    """Raised when a comparison identifier matches multiple active products."""

    def __init__(self, identifier: str, message: str | None = None) -> None:
        self.identifier = identifier
        super().__init__(
            message
            or f"Multiple active products matched '{identifier}'. Please specify an exact product name or slug."
        )


@dataclass(frozen=True)
class AttributeComparison:
    """Customer-safe comparison of a single public product attribute."""

    name: str
    first_value: str | None
    second_value: str | None
    is_equal: bool


@dataclass(frozen=True)
class ProductComparison:
    """Customer-safe comparison between two verified active catalogue products."""

    first_product: CatalogueProduct
    second_product: CatalogueProduct
    same_category: bool
    daily_rental_price_difference: Decimal
    lower_daily_price_slug: str | None
    security_deposit_difference: Decimal
    lower_security_deposit_slug: str | None
    available_quantity_difference: int
    higher_availability_slug: str | None
    attribute_comparisons: tuple[AttributeComparison, ...]


class ProductComparisonService:
    """Deterministic comparison service backed exclusively by CatalogueService."""

    MAX_IDENTIFIER_LENGTH: int = 200

    def __init__(self, catalogue_service: CatalogueService) -> None:
        """Initialize the comparison service with a CatalogueService instance."""
        if catalogue_service is None:
            raise ValueError("A valid CatalogueService instance is required.")
        self._catalogue = catalogue_service

    def compare_products(
        self,
        first_identifier: str,
        second_identifier: str,
    ) -> ProductComparison:
        """Compare two uniquely identified active products by exact name or slug."""
        normalized_first = self._validate_identifier(first_identifier, "first_identifier")
        normalized_second = self._validate_identifier(second_identifier, "second_identifier")

        if normalized_first.lower() == normalized_second.lower():
            raise InvalidComparisonInputError(
                "Please provide two different products to compare."
            )

        first_product = self._resolve_exact_product(normalized_first)
        second_product = self._resolve_exact_product(normalized_second)

        if first_product.id == second_product.id:
            raise InvalidComparisonInputError(
                "Both inputs refer to the same product. Please provide two distinct products to compare."
            )

        return self._build_comparison(first_product, second_product)

    @classmethod
    def _validate_identifier(cls, identifier: str, field_name: str) -> str:
        if not isinstance(identifier, str):
            raise InvalidComparisonInputError(f"{field_name} must be a non-empty string.")
        cleaned = " ".join(identifier.split())
        if not cleaned:
            raise InvalidComparisonInputError(f"{field_name} must not be blank.")
        if len(cleaned) > cls.MAX_IDENTIFIER_LENGTH:
            raise InvalidComparisonInputError(
                f"{field_name} exceeds maximum length of {cls.MAX_IDENTIFIER_LENGTH} characters."
            )
        return cleaned

    def _resolve_exact_product(self, identifier: str) -> CatalogueProduct:
        by_slug = self._catalogue.get_product_by_slug(identifier.lower())
        if by_slug is not None:
            return by_slug

        candidates = self._catalogue.search_products(
            query=identifier,
            limit=CatalogueService.MAX_LIMIT,
        )
        if not candidates:
            raise ProductNotFoundForComparisonError(identifier)

        target_lower = identifier.lower()
        exact_name_matches = [
            product
            for product in candidates
            if " ".join(product.name.split()).lower() == target_lower
        ]

        if len(exact_name_matches) == 1:
            return exact_name_matches[0]
        if len(exact_name_matches) > 1:
            raise AmbiguousComparisonProductError(identifier)
        if len(candidates) > 1:
            raise AmbiguousComparisonProductError(identifier)
        raise ProductNotFoundForComparisonError(identifier)

    @classmethod
    def _build_comparison(
        cls,
        first: CatalogueProduct,
        second: CatalogueProduct,
    ) -> ProductComparison:
        same_category = first.category_slug.lower() == second.category_slug.lower()

        price_diff = abs(first.daily_rental_price - second.daily_rental_price)
        if first.daily_rental_price < second.daily_rental_price:
            lower_price_slug: str | None = first.slug
        elif second.daily_rental_price < first.daily_rental_price:
            lower_price_slug = second.slug
        else:
            lower_price_slug = None

        deposit_diff = abs(first.security_deposit - second.security_deposit)
        if first.security_deposit < second.security_deposit:
            lower_deposit_slug: str | None = first.slug
        elif second.security_deposit < first.security_deposit:
            lower_deposit_slug = second.slug
        else:
            lower_deposit_slug = None

        qty_diff = abs(first.available_quantity - second.available_quantity)
        if first.available_quantity > second.available_quantity:
            higher_qty_slug: str | None = first.slug
        elif second.available_quantity > first.available_quantity:
            higher_qty_slug = second.slug
        else:
            higher_qty_slug = None

        attribute_comparisons = cls._compare_attributes(first, second)

        return ProductComparison(
            first_product=first,
            second_product=second,
            same_category=same_category,
            daily_rental_price_difference=price_diff,
            lower_daily_price_slug=lower_price_slug,
            security_deposit_difference=deposit_diff,
            lower_security_deposit_slug=lower_deposit_slug,
            available_quantity_difference=qty_diff,
            higher_availability_slug=higher_qty_slug,
            attribute_comparisons=tuple(attribute_comparisons),
        )

    @staticmethod
    def _compare_attributes(
        first: CatalogueProduct,
        second: CatalogueProduct,
    ) -> list[AttributeComparison]:
        first_map: dict[str, tuple[str, str]] = {}
        for attr in first.attributes:
            key = attr.name.strip().lower()
            if key and key not in first_map:
                first_map[key] = (attr.name.strip(), attr.value.strip())

        second_map: dict[str, tuple[str, str]] = {}
        for attr in second.attributes:
            key = attr.name.strip().lower()
            if key and key not in second_map:
                second_map[key] = (attr.name.strip(), attr.value.strip())

        all_keys = sorted(set(first_map.keys()) | set(second_map.keys()))
        comparisons: list[AttributeComparison] = []
        for key in all_keys:
            first_entry = first_map.get(key)
            second_entry = second_map.get(key)
            display_name = first_entry[0] if first_entry is not None else second_entry[0]  # type: ignore[index]
            first_val = first_entry[1] if first_entry is not None else None
            second_val = second_entry[1] if second_entry is not None else None
            is_equal = (
                first_val is not None
                and second_val is not None
                and first_val.lower() == second_val.lower()
            )
            comparisons.append(
                AttributeComparison(
                    name=display_name,
                    first_value=first_val,
                    second_value=second_val,
                    is_equal=is_equal,
                )
            )
        return comparisons