"""Unit tests for the Jinjurli deterministic product comparison service."""

from dataclasses import FrozenInstanceError, fields
from decimal import Decimal
from typing import Any

import pytest

from app.services.ai.catalogue_service import (
    CatalogueAttribute,
    CatalogueImage,
    CatalogueProduct,
    CatalogueService,
)
from app.services.ai.comparison_service import (
    AmbiguousComparisonProductError,
    AttributeComparison,
    ComparisonError,
    InvalidComparisonInputError,
    ProductComparison,
    ProductComparisonService,
    ProductNotFoundForComparisonError,
)


def _uuid(num: int) -> str:
    return f"00000000-0000-0000-0000-{num:012d}"


def _make_product(
    *,
    num: int,
    name: str,
    slug: str | None = None,
    description: str | None = "Customer-safe product description.",
    daily_rental_price: Decimal = Decimal("500.00"),
    security_deposit: Decimal = Decimal("2000.00"),
    category_name: str = "Gadgets",
    category_slug: str = "gadgets",
    attributes: list[CatalogueAttribute] | None = None,
    available_quantity: int = 3,
) -> CatalogueProduct:
    return CatalogueProduct(
        id=_uuid(num),  # type: ignore[arg-type]
        name=name,
        slug=slug or name.lower().replace(" ", "-"),
        description=description,
        daily_rental_price=daily_rental_price,
        security_deposit=security_deposit,
        category_name=category_name,
        category_slug=category_slug,
        images=[
            CatalogueImage(
                image_url=f"https://cdn.example.com/{num}.jpg",
                alt_text=name,
                display_order=1,
                is_primary=True,
            )
        ],
        attributes=attributes or [],
        available_quantity=available_quantity,
    )


class FakeCatalogueService:
    """Lightweight fake exposing only get_product_by_slug() and search_products()."""

    def __init__(self, active_products: list[CatalogueProduct]) -> None:
        self._products = active_products
        self.slug_calls: list[str] = []
        self.search_calls: list[dict[str, Any]] = []

    def get_product_by_slug(self, slug: str) -> CatalogueProduct | None:
        self.slug_calls.append(slug)
        normalized = slug.strip().lower()
        for product in self._products:
            if product.slug.lower() == normalized:
                return product
        return None

    def search_products(
        self,
        query: str | None = None,
        category_slug: str | None = None,
        limit: int = CatalogueService.DEFAULT_LIMIT,
    ) -> list[CatalogueProduct]:
        self.search_calls.append(
            {
                "query": query,
                "category_slug": category_slug,
                "limit": limit,
            }
        )
        matched: list[CatalogueProduct] = []
        for product in self._products:
            if query is not None:
                needle = query.strip().lower()
                haystack = f"{product.name} {product.description or ''}".lower()
                if needle not in haystack:
                    continue
            matched.append(product)
        return matched[: min(limit, CatalogueService.MAX_LIMIT)]


def test_compare_products_by_exact_slug_and_case_insensitive_name() -> None:
    canon = _make_product(
        num=1,
        name="Canon EOS R50",
        slug="canon-eos-r50",
        daily_rental_price=Decimal("750.00"),
        security_deposit=Decimal("4000.00"),
        available_quantity=4,
    )
    sony = _make_product(
        num=2,
        name="Sony ZV-E10",
        slug="sony-zv-e10",
        daily_rental_price=Decimal("650.00"),
        security_deposit=Decimal("3500.00"),
        available_quantity=6,
    )
    fake = FakeCatalogueService([canon, sony])
    service = ProductComparisonService(fake)  # type: ignore[arg-type]

    by_slug = service.compare_products("canon-eos-r50", "SONY-ZV-E10")
    assert by_slug.first_product.id == canon.id
    assert by_slug.second_product.id == sony.id
    assert fake.search_calls == []

    by_name = service.compare_products("  canon eos r50  ", "SONY ZV-E10")
    assert by_name.first_product.id == canon.id
    assert by_name.second_product.id == sony.id
    assert len(fake.search_calls) == 2

    mixed = service.compare_products("canon-eos-r50", "Sony ZV-E10")
    assert mixed.first_product.id == canon.id
    assert mixed.second_product.id == sony.id


def test_missing_inactive_partial_and_ambiguous_products_raise_appropriately() -> None:
    canon = _make_product(
        num=1,
        name="Canon EOS R50 Camera",
        slug="canon-eos-r50-camera",
    )
    sony = _make_product(
        num=2,
        name="Sony Alpha Camera",
        slug="sony-alpha-camera",
    )
    duplicate_a = _make_product(
        num=3,
        name="Wedding Lehenga",
        slug="wedding-lehenga-red",
        category_name="Costumes",
        category_slug="costumes",
    )
    duplicate_b = _make_product(
        num=4,
        name="Wedding Lehenga",
        slug="wedding-lehenga-gold",
        category_name="Costumes",
        category_slug="costumes",
    )
    # Inactive products are not returned by customer-safe CatalogueService methods
    fake = FakeCatalogueService([canon, sony, duplicate_a, duplicate_b])
    service = ProductComparisonService(fake)  # type: ignore[arg-type]

    with pytest.raises(ProductNotFoundForComparisonError) as exc_missing:
        service.compare_products("canon-eos-r50-camera", "nonexistent-item")
    assert isinstance(exc_missing.value, ComparisonError)
    assert isinstance(exc_missing.value, ValueError)

    with pytest.raises(ProductNotFoundForComparisonError):
        service.compare_products("retired-inactive-projector", "sony-alpha-camera")

    # Partial name matching a single product must not count as exact match
    with pytest.raises(ProductNotFoundForComparisonError):
        service.compare_products("Canon EOS", "sony-alpha-camera")

    # Query matching multiple products without an exact match is ambiguous
    with pytest.raises(AmbiguousComparisonProductError):
        service.compare_products("Camera", "wedding-lehenga-red")

    # Multiple products sharing the exact same name is ambiguous
    with pytest.raises(AmbiguousComparisonProductError):
        service.compare_products("Wedding Lehenga", "canon-eos-r50-camera")


def test_zero_availability_active_products_can_still_be_compared() -> None:
    in_stock = _make_product(
        num=1,
        name="Canon EOS R50",
        slug="canon-eos-r50",
        available_quantity=3,
    )
    zero_stock = _make_product(
        num=2,
        name="Sony ZV-E10",
        slug="sony-zv-e10",
        available_quantity=0,
    )
    fake = FakeCatalogueService([in_stock, zero_stock])
    service = ProductComparisonService(fake)  # type: ignore[arg-type]

    result = service.compare_products("canon-eos-r50", "sony-zv-e10")
    assert result.available_quantity_difference == 3
    assert result.higher_availability_slug == "canon-eos-r50"


def test_identical_identifiers_and_same_resolved_product_are_rejected() -> None:
    canon = _make_product(num=1, name="Canon EOS R50", slug="canon-eos-r50")
    fake = FakeCatalogueService([canon])
    service = ProductComparisonService(fake)  # type: ignore[arg-type]

    with pytest.raises(InvalidComparisonInputError):
        service.compare_products("canon-eos-r50", "CANON-EOS-R50")

    with pytest.raises(InvalidComparisonInputError):
        service.compare_products("Canon EOS R50", "canon-eos-r50")


@pytest.mark.parametrize(
    ("first", "second"),
    [
        (None, "canon-eos-r50"),
        ("canon-eos-r50", None),
        (123, "canon-eos-r50"),
        ("canon-eos-r50", True),
        ("", "canon-eos-r50"),
        ("canon-eos-r50", ""),
        ("   \t\n  ", "canon-eos-r50"),
        ("canon-eos-r50", "   "),
        ("a" * 201, "canon-eos-r50"),
        ("canon-eos-r50", "b" * 201),
    ],
)
def test_invalid_identifiers_raise_invalid_comparison_input_error(
    first: Any,
    second: Any,
) -> None:
    canon = _make_product(num=1, name="Canon EOS R50", slug="canon-eos-r50")
    service = ProductComparisonService(FakeCatalogueService([canon]))  # type: ignore[arg-type]

    with pytest.raises(InvalidComparisonInputError):
        service.compare_products(first, second)


def test_constructor_rejects_none_catalogue_service() -> None:
    with pytest.raises(ValueError):
        ProductComparisonService(None)  # type: ignore[arg-type]


def test_price_deposit_and_category_comparisons_including_ties() -> None:
    first = _make_product(
        num=1,
        name="Canon EOS R50",
        slug="canon-eos-r50",
        daily_rental_price=Decimal("600.00"),
        security_deposit=Decimal("5000.00"),
        category_name="Gadgets",
        category_slug="gadgets",
    )
    second = _make_product(
        num=2,
        name="Sony ZV-E10",
        slug="sony-zv-e10",
        daily_rental_price=Decimal("750.50"),
        security_deposit=Decimal("3500.00"),
        category_name="Gadgets",
        category_slug="gadgets",
    )
    tied = _make_product(
        num=3,
        name="Temple Necklace",
        slug="temple-necklace",
        daily_rental_price=Decimal("600.00"),
        security_deposit=Decimal("5000.00"),
        category_name="Jewellery",
        category_slug="jewellery",
    )

    service = ProductComparisonService(FakeCatalogueService([first, second, tied]))  # type: ignore[arg-type]

    diff_result = service.compare_products("canon-eos-r50", "sony-zv-e10")
    assert diff_result.same_category is True
    assert type(diff_result.daily_rental_price_difference) is Decimal
    assert type(diff_result.security_deposit_difference) is Decimal
    assert diff_result.daily_rental_price_difference == Decimal("150.50")
    assert diff_result.lower_daily_price_slug == "canon-eos-r50"
    assert diff_result.security_deposit_difference == Decimal("1500.00")
    assert diff_result.lower_security_deposit_slug == "sony-zv-e10"

    tie_result = service.compare_products("canon-eos-r50", "temple-necklace")
    assert tie_result.same_category is False
    assert tie_result.daily_rental_price_difference == Decimal("0.00")
    assert tie_result.lower_daily_price_slug is None
    assert tie_result.security_deposit_difference == Decimal("0.00")
    assert tie_result.lower_security_deposit_slug is None


def test_available_quantity_comparisons_including_ties() -> None:
    low = _make_product(num=1, name="Item A", slug="item-a", available_quantity=2)
    high = _make_product(num=2, name="Item B", slug="item-b", available_quantity=7)
    tied = _make_product(num=3, name="Item C", slug="item-c", available_quantity=7)

    service = ProductComparisonService(FakeCatalogueService([low, high, tied]))  # type: ignore[arg-type]

    first_higher = service.compare_products("item-b", "item-a")
    assert first_higher.available_quantity_difference == 5
    assert first_higher.higher_availability_slug == "item-b"

    second_higher = service.compare_products("item-a", "item-b")
    assert second_higher.available_quantity_difference == 5
    assert second_higher.higher_availability_slug == "item-b"

    tied_qty = service.compare_products("item-b", "item-c")
    assert tied_qty.available_quantity_difference == 0
    assert tied_qty.higher_availability_slug is None


def test_public_attribute_comparisons_are_sorted_immutable_tuples() -> None:
    first = _make_product(
        num=1,
        name="Canon EOS R50",
        slug="canon-eos-r50",
        attributes=[
            CatalogueAttribute(name="Sensor", value="APS-C"),
            CatalogueAttribute(name="Mount", value="RF"),
            CatalogueAttribute(name="Weight", value="375g"),
        ],
    )
    second = _make_product(
        num=2,
        name="Sony ZV-E10",
        slug="sony-zv-e10",
        attributes=[
            CatalogueAttribute(name="sensor", value="aps-c"),
            CatalogueAttribute(name="Mount", value="E"),
            CatalogueAttribute(name="Stabilization", value="Digital"),
        ],
    )
    service = ProductComparisonService(FakeCatalogueService([first, second]))  # type: ignore[arg-type]

    result = service.compare_products("canon-eos-r50", "sony-zv-e10")

    assert isinstance(result, ProductComparison)
    assert isinstance(result.attribute_comparisons, tuple)
    assert result.attribute_comparisons == (
        AttributeComparison(
            name="Mount",
            first_value="RF",
            second_value="E",
            is_equal=False,
        ),
        AttributeComparison(
            name="Sensor",
            first_value="APS-C",
            second_value="aps-c",
            is_equal=True,
        ),
        AttributeComparison(
            name="Stabilization",
            first_value=None,
            second_value="Digital",
            is_equal=False,
        ),
        AttributeComparison(
            name="Weight",
            first_value="375g",
            second_value=None,
            is_equal=False,
        ),
    )

    with pytest.raises(FrozenInstanceError):
        result.same_category = False  # type: ignore[misc]


def test_service_uses_only_customer_safe_methods_and_never_exposes_internal_fields() -> None:
    first = _make_product(num=1, name="Canon EOS R50", slug="canon-eos-r50")
    second = _make_product(num=2, name="Sony ZV-E10", slug="sony-zv-e10")
    fake = FakeCatalogueService([first, second])
    service = ProductComparisonService(fake)  # type: ignore[arg-type]

    result = service.compare_products("canon-eos-r50", "Sony ZV-E10")

    assert fake.slug_calls == ["canon-eos-r50", "sony zv-e10"]
    assert fake.search_calls == [
        {
            "query": "Sony ZV-E10",
            "category_slug": None,
            "limit": CatalogueService.MAX_LIMIT,
        }
    ]

    forbidden_fields = {
        "sku",
        "warehouse",
        "warehouse_id",
        "warehouses",
        "inventory",
        "inventory_records",
        "total_quantity",
        "reserved_quantity",
        "is_active",
        "is_featured",
        "category_id",
    }
    comparison_fields = {f.name for f in fields(ProductComparison)}
    attribute_fields = {f.name for f in fields(AttributeComparison)}
    product_fields = {f.name for f in fields(CatalogueProduct)}

    assert comparison_fields.isdisjoint(forbidden_fields)
    assert attribute_fields.isdisjoint(forbidden_fields)
    assert product_fields.isdisjoint(forbidden_fields)
    for forbidden in forbidden_fields:
        assert not hasattr(result, forbidden)