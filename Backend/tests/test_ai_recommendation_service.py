"""Unit tests for the Jinjurli deterministic product recommendation service."""

from dataclasses import fields
from decimal import Decimal
from typing import Any

import pytest

from app.services.ai.catalogue_service import (
    CatalogueAttribute,
    CatalogueImage,
    CatalogueProduct,
    CatalogueService,
)
from app.services.ai.recommendation_service import (
    RecommendationService,
    RecommendedProduct,
)


def _uuid(num: int) -> str:
    return f"00000000-0000-0000-0000-{num:012d}"


def _make_product(
    *,
    num: int,
    name: str,
    slug: str | None = None,
    description: str | None = "Quality rental product.",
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
    """Lightweight fake implementing only CatalogueService.search_products()."""

    def __init__(
        self,
        products: list[CatalogueProduct],
        *,
        featured_ids: set[Any] | None = None,
    ) -> None:
        self._products = products
        self._featured_ids = featured_ids or set()
        self.calls: list[dict[str, Any]] = []

    def search_products(
        self,
        query: str | None = None,
        category_slug: str | None = None,
        limit: int = CatalogueService.DEFAULT_LIMIT,
        min_daily_price: Decimal | int | None = None,
        max_daily_price: Decimal | int | None = None,
        min_available_quantity: int | None = None,
        is_featured: bool | None = None,
    ) -> list[CatalogueProduct]:
        self.calls.append(
            {
                "query": query,
                "category_slug": category_slug,
                "limit": limit,
                "min_daily_price": min_daily_price,
                "max_daily_price": max_daily_price,
                "min_available_quantity": min_available_quantity,
                "is_featured": is_featured,
            }
        )
        matched: list[CatalogueProduct] = []
        for product in self._products:
            if (
                category_slug is not None
                and product.category_slug.lower() != category_slug.lower()
            ):
                continue
            if (
                min_daily_price is not None
                and product.daily_rental_price < Decimal(min_daily_price)
            ):
                continue
            if (
                max_daily_price is not None
                and product.daily_rental_price > Decimal(max_daily_price)
            ):
                continue
            if (
                min_available_quantity is not None
                and product.available_quantity < min_available_quantity
            ):
                continue
            if is_featured is True and product.id not in self._featured_ids:
                continue
            if is_featured is False and product.id in self._featured_ids:
                continue
            if query is not None:
                needle = query.lower()
                haystack = f"{product.name} {product.description or ''}".lower()
                if needle not in haystack:
                    continue
            matched.append(product)

        matched.sort(
            key=lambda product: (
                0 if product.id in self._featured_ids else 1,
                product.name.lower(),
                product.id,
            )
        )
        return matched[: min(limit, CatalogueService.MAX_LIMIT)]


class UnfilteredStubCatalogueService:
    """Stub returning unfiltered products to verify defensive filtering in RecommendationService."""

    def __init__(self, products: list[CatalogueProduct]) -> None:
        self._products = products

    def search_products(self, **_kwargs: Any) -> list[CatalogueProduct]:
        return list(self._products)


def test_query_relevance_and_token_matching_ranks_best_matches_first() -> None:
    exact_phrase = _make_product(
        num=1,
        name="Canon DSLR Camera",
        description="Full-frame kit.",
        available_quantity=2,
    )
    attr_and_name_match = _make_product(
        num=2,
        name="Canon Mirrorless Kit",
        description="Compact body.",
        attributes=[CatalogueAttribute(name="Style", value="DSLR alternative")],
        available_quantity=2,
    )
    description_only = _make_product(
        num=3,
        name="Travel Tripod",
        description="Works great with any DSLR camera.",
        available_quantity=2,
    )
    unrelated = _make_product(
        num=4,
        name="Silk Sherwani",
        description="Traditional wedding wear.",
        category_name="Costumes",
        category_slug="costumes",
        available_quantity=5,
    )

    fake = FakeCatalogueService([unrelated, description_only, attr_and_name_match, exact_phrase])
    service = RecommendationService(fake)  # type: ignore[arg-type]

    results = service.recommend_products(query="Canon DSLR")

    assert [item.product.id for item in results] == [
        exact_phrase.id,
        attr_and_name_match.id,
        description_only.id,
    ]
    assert results[0].relevance_score > results[1].relevance_score > results[2].relevance_score
    assert "Matches your request" in results[0].reasons


def test_category_filtering_and_scoring() -> None:
    gadget_camera = _make_product(
        num=1,
        name="Sony Camera",
        category_name="Gadgets",
        category_slug="gadgets",
        available_quantity=3,
    )
    costume_item = _make_product(
        num=2,
        name="Royal Sherwani",
        category_name="Costumes",
        category_slug="costumes",
        available_quantity=10,
    )

    fake = FakeCatalogueService([costume_item, gadget_camera])
    service = RecommendationService(fake)  # type: ignore[arg-type]

    results = service.recommend_products(category_slug="  Gadgets  ")

    assert [item.product.id for item in results] == [gadget_camera.id]
    assert "Matches requested category" in results[0].reasons
    # Base score: category (25) + availability (min(3, 5) * 3 = 9) = 34
    assert results[0].relevance_score == 34


def test_minimum_and_maximum_daily_price_constraints() -> None:
    too_cheap = _make_product(num=1, name="Budget Mic", daily_rental_price=Decimal("150.00"))
    in_range = _make_product(num=2, name="Studio Mic", daily_rental_price=Decimal("400.00"))
    at_bounds = _make_product(num=3, name="Pro Mic", daily_rental_price=Decimal("700.00"))
    too_expensive = _make_product(num=4, name="Cinema Rig", daily_rental_price=Decimal("950.00"))

    # Use unfiltered stub as well to confirm defensive price enforcement
    stub = UnfilteredStubCatalogueService([too_cheap, in_range, at_bounds, too_expensive])
    service = RecommendationService(stub)  # type: ignore[arg-type]

    results = service.recommend_products(
        min_daily_price=Decimal("300.00"),
        max_daily_price=700,
    )

    assert {item.product.id for item in results} == {in_range.id, at_bounds.id}
    assert all("Within your daily budget" in item.reasons for item in results)


def test_excludes_products_with_zero_availability() -> None:
    in_stock = _make_product(num=1, name="Available Camera", available_quantity=2)
    out_of_stock = _make_product(num=2, name="Out Of Stock Camera", available_quantity=0)

    stub = UnfilteredStubCatalogueService([out_of_stock, in_stock])
    service = RecommendationService(stub)  # type: ignore[arg-type]

    results = service.recommend_products(query="Camera")

    assert [item.product.id for item in results] == [in_stock.id]


def test_featured_products_rank_above_non_featured_peers() -> None:
    non_featured = _make_product(num=1, name="Alpha Camera", available_quantity=3)
    featured = _make_product(num=2, name="Zeta Camera", available_quantity=3)

    fake = FakeCatalogueService([non_featured, featured], featured_ids={featured.id})
    service = RecommendationService(fake)  # type: ignore[arg-type]

    results = service.recommend_products()

    assert [item.product.id for item in results] == [featured.id, non_featured.id]
    assert results[0].relevance_score == results[1].relevance_score + 15
    assert "Featured rental item" in results[0].reasons
    assert "Featured rental item" not in results[1].reasons


def test_availability_ranking_and_deterministic_tie_breaking() -> None:
    low_stock = _make_product(
        num=1,
        name="Alpha Tripod",
        daily_rental_price=Decimal("200.00"),
        available_quantity=2,
    )
    high_stock_pricier = _make_product(
        num=2,
        name="Zeta Tripod",
        daily_rental_price=Decimal("500.00"),
        available_quantity=8,
    )
    high_stock_cheaper = _make_product(
        num=3,
        name="Beta Tripod",
        daily_rental_price=Decimal("300.00"),
        available_quantity=8,
    )
    capped_stock_mid = _make_product(
        num=4,
        name="Gamma Tripod",
        daily_rental_price=Decimal("300.00"),
        available_quantity=6,
    )
    same_all_name_b = _make_product(
        num=5,
        name="Delta Tripod",
        daily_rental_price=Decimal("300.00"),
        available_quantity=8,
    )

    fake = FakeCatalogueService(
        [
            low_stock,
            high_stock_pricier,
            same_all_name_b,
            high_stock_cheaper,
            capped_stock_mid,
        ]
    )
    service = RecommendationService(fake)  # type: ignore[arg-type]

    results = service.recommend_products()

    # Score for qty >= 5 caps at 15, then tie-breakers: -qty, price asc, name asc, id asc
    assert [item.product.id for item in results] == [
        high_stock_cheaper.id,  # qty=8, price=300, name="beta tripod"
        same_all_name_b.id,     # qty=8, price=300, name="delta tripod"
        high_stock_pricier.id,  # qty=8, price=500
        capped_stock_mid.id,    # qty=6, price=300
        low_stock.id,           # qty=2 (score=6)
    ]


def test_default_custom_and_maximum_limits() -> None:
    products = [
        _make_product(num=index, name=f"Rental Item {index:02d}", available_quantity=4)
        for index in range(1, 16)
    ]
    fake = FakeCatalogueService(products)
    service = RecommendationService(fake)  # type: ignore[arg-type]

    default_results = service.recommend_products()
    assert len(default_results) == RecommendationService.DEFAULT_LIMIT == 5

    custom_results = service.recommend_products(limit=3)
    assert len(custom_results) == 3

    clamped_results = service.recommend_products(limit=50)
    assert len(clamped_results) == RecommendationService.MAX_LIMIT == 10


def test_empty_results_and_empty_or_stopword_queries() -> None:
    item = _make_product(num=1, name="DSLR Camera", available_quantity=3)

    empty_service = RecommendationService(FakeCatalogueService([]))  # type: ignore[arg-type]
    assert empty_service.recommend_products(query="camera") == []

    service = RecommendationService(FakeCatalogueService([item]))  # type: ignore[arg-type]
    assert service.recommend_products(query="quantum telescope") == []

    # None, whitespace-only, and stopword-only queries fall back to open-ended ranking
    assert [r.product.id for r in service.recommend_products(query=None)] == [item.id]
    assert [r.product.id for r in service.recommend_products(query="   ")] == [item.id]
    assert [
        r.product.id for r in service.recommend_products(query="recommend something to rent")
    ] == [item.id]


@pytest.mark.parametrize(
    "kwargs",
    [
        {"query": 123},
        {"query": True},
        {"category_slug": 456},
        {"category_slug": False},
        {"min_daily_price": True},
        {"max_daily_price": False},
        {"min_daily_price": 100.5},
        {"max_daily_price": 250.0},
        {"min_daily_price": "200"},
        {"max_daily_price": "500"},
        {"min_daily_price": Decimal("-0.01")},
        {"max_daily_price": Decimal("-10.00")},
        {"min_daily_price": Decimal("NaN")},
        {"max_daily_price": Decimal("Infinity")},
        {"min_daily_price": Decimal("-Infinity")},
        {"min_daily_price": Decimal("600.00"), "max_daily_price": Decimal("300.00")},
        {"limit": True},
        {"limit": False},
        {"limit": 0},
        {"limit": -2},
        {"limit": 2.5},
        {"limit": "5"},
    ],
)
def test_invalid_inputs_raise_value_error(kwargs: dict[str, Any]) -> None:
    service = RecommendationService(FakeCatalogueService([]))  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        service.recommend_products(**kwargs)


def test_constructor_rejects_none_catalogue_service() -> None:
    with pytest.raises(ValueError):
        RecommendationService(None)  # type: ignore[arg-type]


def test_customer_safe_result_structure_and_reasons() -> None:
    product = _make_product(
        num=1,
        name="Bridal Kundan Choker",
        category_name="Jewellery",
        category_slug="jewellery",
        daily_rental_price=Decimal("450.00"),
        security_deposit=Decimal("2000.00"),
        available_quantity=4,
    )
    fake = FakeCatalogueService([product], featured_ids={product.id})
    service = RecommendationService(fake)  # type: ignore[arg-type]

    results = service.recommend_products(
        query="Kundan",
        category_slug="jewellery",
        max_daily_price=Decimal("500.00"),
    )

    assert len(results) == 1
    recommendation = results[0]
    assert isinstance(recommendation, RecommendedProduct)
    assert isinstance(recommendation.relevance_score, int)
    assert isinstance(recommendation.product, CatalogueProduct)
    assert set(recommendation.reasons) == {
        "Matches your request",
        "Matches requested category",
        "Within your daily budget",
        "Currently in stock",
        "Featured rental item",
    }

    product_fields = {f.name for f in fields(CatalogueProduct)}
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
    assert product_fields.isdisjoint(forbidden_fields)
    for reason in recommendation.reasons:
        lowered = reason.lower()
        assert "sku" not in lowered
        assert "warehouse" not in lowered
        assert "reserved" not in lowered


def test_candidate_retrieval_uses_only_search_products_with_expected_filters() -> None:
    item = _make_product(
        num=1,
        name="Professional Mirrorless Camera",
        category_name="Gadgets",
        category_slug="gadgets",
        daily_rental_price=Decimal("600.00"),
        available_quantity=3,
    )
    fake = FakeCatalogueService([item], featured_ids={item.id})
    service = RecommendationService(fake)  # type: ignore[arg-type]

    # 5 distinct meaningful tokens should be capped at 3 token search calls + 2 base calls
    service.recommend_products(
        query="professional mirrorless camera wedding photography",
        category_slug="Gadgets",
        min_daily_price=Decimal("200.00"),
        max_daily_price=Decimal("800.00"),
    )

    assert len(fake.calls) == 5

    featured_call = fake.calls[0]
    assert featured_call == {
        "query": None,
        "category_slug": "gadgets",
        "limit": CatalogueService.MAX_LIMIT,
        "min_daily_price": Decimal("200.00"),
        "max_daily_price": Decimal("800.00"),
        "min_available_quantity": 1,
        "is_featured": True,
    }

    broad_call = fake.calls[1]
    assert broad_call == {
        "query": None,
        "category_slug": "gadgets",
        "limit": CatalogueService.MAX_LIMIT,
        "min_daily_price": Decimal("200.00"),
        "max_daily_price": Decimal("800.00"),
        "min_available_quantity": 1,
        "is_featured": None,
    }

    token_queries = [call["query"] for call in fake.calls[2:]]
    # Longest tokens prioritized and capped at 3
    assert token_queries == ["professional", "photography", "mirrorless"]
    for token_call in fake.calls[2:]:
        assert token_call["category_slug"] == "gadgets"
        assert token_call["min_daily_price"] == Decimal("200.00")
        assert token_call["max_daily_price"] == Decimal("800.00")
        assert token_call["min_available_quantity"] == 1
        assert token_call["limit"] == CatalogueService.MAX_LIMIT