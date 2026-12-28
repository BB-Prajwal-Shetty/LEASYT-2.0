from __future__ import annotations

from decimal import Decimal
import uuid

import pytest

from app.services.ml.recommendation_service import (
    ProductRecommendation,
    RecommendationCandidate,
    RecommendationMode,
    RecommendationService,
)
from app.services.ml.similarity_engine import ProductProfile

UUID_1 = "00000000-0000-4000-8000-000000000001"
UUID_2 = "00000000-0000-4000-8000-000000000002"
UUID_3 = "00000000-0000-4000-8000-000000000003"
UUID_4 = "00000000-0000-4000-8000-000000000004"
UUID_5 = "00000000-0000-4000-8000-000000000005"
UUID_6 = "00000000-0000-4000-8000-000000000006"
UUID_7 = "00000000-0000-4000-8000-000000000007"
UUID_10 = "00000000-0000-4000-8000-000000000010"
UUID_20 = "00000000-0000-4000-8000-000000000020"
UUID_30 = "00000000-0000-4000-8000-000000000030"


def _make_candidate(
    product_id: str,
    name: str,
    *,
    description: str | None = None,
    category_name: str | None = None,
    attributes: dict[str, object] | None = None,
    daily_price: Decimal | None = Decimal("25.00"),
    available_quantity: int | None = 3,
    is_active: bool = True,
) -> RecommendationCandidate:
    return RecommendationCandidate(
        profile=ProductProfile(
            product_id=product_id,
            name=name,
            description=description,
            category_name=category_name,
            attributes=attributes,
        ),
        daily_price=daily_price,
        available_quantity=available_quantity,
        is_active=is_active,
    )


@pytest.fixture
def service() -> RecommendationService:
    return RecommendationService()


def test_similar_products_restricted_to_same_category(service: RecommendationService) -> None:
    source = _make_candidate(
        UUID_1,
        "Bosch Cordless Hammer Drill",
        description="18V brushless lithium hammer drill for concrete and wood.",
        category_name="Power Tools",
    )
    same_cat_close = _make_candidate(
        UUID_2,
        "DeWalt Cordless Hammer Drill",
        description="18V brushless lithium hammer drill for masonry.",
        category_name="power tools",
    )
    same_cat_far = _make_candidate(
        UUID_3,
        "Orbital Sander",
        description="Electric finishing sander for wood.",
        category_name="Power Tools",
    )
    other_cat_high_overlap = _make_candidate(
        UUID_4,
        "Cordless Hammer Work Light",
        description="18V brushless lithium hammer site light.",
        category_name="Lighting",
    )

    results = service.recommend(
        source,
        [source, same_cat_far, other_cat_high_overlap, same_cat_close],
        mode=RecommendationMode.SIMILAR,
    )

    assert [item.profile.product_id for item in results] == [UUID_2, UUID_3]
    assert all(isinstance(item, ProductRecommendation) for item in results)
    assert all(item.mode == RecommendationMode.SIMILAR for item in results)
    assert results[0].similarity_score > results[1].similarity_score


def test_related_products_across_categories(service: RecommendationService) -> None:
    source = _make_candidate(
        UUID_1,
        "18V Cordless Drill",
        description="Portable 18V lithium battery powered drill with carry case.",
        category_name="Power Tools",
    )
    cross_category_match = _make_candidate(
        UUID_2,
        "18V Cordless Floodlight",
        description="Portable 18V lithium battery powered LED floodlight with carry case.",
        category_name="Worksite Lighting",
    )
    unrelated_item = _make_candidate(
        UUID_3,
        "Acoustic Guitar",
        description="Spruce top concert instrument with gig bag.",
        category_name="Musical Instruments",
    )

    results = service.recommend(
        source,
        [source, cross_category_match, unrelated_item],
        mode=RecommendationMode.RELATED,
    )

    assert [item.profile.product_id for item in results] == [UUID_2]
    assert results[0].mode == RecommendationMode.RELATED
    assert results[0].similarity_score > 0.0
    combined_reasons = " ".join(results[0].reasons).lower()
    assert "compatible" not in combined_reasons
    assert "complementary" not in combined_reasons


def test_alternative_products_in_same_category(service: RecommendationService) -> None:
    source = _make_candidate(
        UUID_1,
        "Sony Mirror Camera",
        description="Full frame 4K mirrorless digital camera.",
        category_name="Cameras",
        daily_price=Decimal("80.00"),
    )
    same_category_alt = _make_candidate(
        UUID_2,
        "Canon Mirror Camera",
        description="Full frame 4K mirrorless camera body.",
        category_name="Cameras",
        daily_price=Decimal("85.00"),
    )
    other_category_exact_price = _make_candidate(
        UUID_3,
        "Full Frame Camera Gimbal",
        description="Full frame 4K mirrorless camera stabilizer.",
        category_name="Stabilizers",
        daily_price=Decimal("80.00"),
    )

    results = service.recommend(
        source,
        [source, other_category_exact_price, same_category_alt],
        mode=RecommendationMode.ALTERNATIVE,
    )

    assert [item.profile.product_id for item in results] == [UUID_2]
    assert results[0].mode == RecommendationMode.ALTERNATIVE


def test_source_product_exclusion(service: RecommendationService) -> None:
    source = _make_candidate(UUID_1, "Portable Generator", description="Inverter generator 2000W", category_name="Power")
    other = _make_candidate(UUID_2, "Backup Generator", description="Inverter generator 2500W", category_name="Power")

    for mode in RecommendationMode:
        assert service.recommend(source, [source], mode=mode) == []
        results = service.recommend(source, [source, other], mode=mode)
        assert all(item.profile.product_id != UUID_1 for item in results)


def test_inactive_product_exclusion(service: RecommendationService) -> None:
    source = _make_candidate(UUID_1, "Pressure Washer", description="Electric patio washer", category_name="Garden")
    inactive = _make_candidate(
        UUID_2,
        "Heavy Pressure Washer",
        description="Electric patio washer",
        category_name="Garden",
        is_active=False,
    )
    active = _make_candidate(
        UUID_3,
        "Compact Pressure Washer",
        description="Electric patio washer",
        category_name="Garden",
        is_active=True,
    )

    for mode in RecommendationMode:
        results = service.recommend(source, [inactive, active], mode=mode)
        assert [item.profile.product_id for item in results] == [UUID_3]


def test_unavailable_product_exclusion(service: RecommendationService) -> None:
    source = _make_candidate(UUID_1, "Tile Saw", description="Wet diamond tile saw", category_name="Masonry")
    zero_qty = _make_candidate(
        UUID_2,
        "Pro Tile Saw",
        description="Wet diamond tile saw",
        category_name="Masonry",
        available_quantity=0,
    )
    negative_qty = _make_candidate(
        UUID_3,
        "Max Tile Saw",
        description="Wet diamond tile saw",
        category_name="Masonry",
        available_quantity=-2,
    )
    available = _make_candidate(
        UUID_4,
        "Mini Tile Saw",
        description="Wet diamond tile saw",
        category_name="Masonry",
        available_quantity=1,
    )

    for mode in RecommendationMode:
        results = service.recommend(source, [zero_qty, negative_qty, available], mode=mode)
        assert [item.profile.product_id for item in results] == [UUID_4]


def test_zero_similarity_exclusion(service: RecommendationService) -> None:
    source = _make_candidate(
        UUID_1,
        "Electric Planer",
        description="Woodworking hand planer",
        category_name="Tools",
        daily_price=Decimal("40.00"),
    )
    zero_sim_same_cat = _make_candidate(
        UUID_2,
        "Steel Crowbar",
        description="Forged demolition pry bar",
        category_name="Equipment",
        daily_price=Decimal("40.00"),
    )
    matching = _make_candidate(
        UUID_3,
        "Bench Planer",
        description="Woodworking thickness planer",
        category_name="Tools",
        daily_price=Decimal("55.00"),
    )

    for mode in RecommendationMode:
        results = service.recommend(source, [zero_sim_same_cat, matching], mode=mode)
        assert [item.profile.product_id for item in results] == [UUID_3]


def test_price_proximity_ranking_for_alternatives(service: RecommendationService) -> None:
    source = _make_candidate(
        UUID_1,
        "Laser Level",
        description="Self-leveling cross line construction laser",
        category_name="Measurement",
        daily_price=Decimal("100.00"),
    )
    # Closest price diff: 5.00 (less similar text than UUID_3, but closer price wins)
    closest_price = _make_candidate(
        UUID_2,
        "Line Laser",
        description="Construction alignment unit",
        category_name="Measurement",
        daily_price=Decimal("95.00"),
    )
    # Price diff: 10.00, higher similarity than UUID_4 (also diff 10.00)
    mid_price_high_sim = _make_candidate(
        UUID_3,
        "Cross Line Laser Level",
        description="Self-leveling cross line construction laser",
        category_name="Measurement",
        daily_price=Decimal("110.00"),
    )
    # Price diff: 10.00, lower similarity than UUID_3
    mid_price_low_sim = _make_candidate(
        UUID_4,
        "Rotary Laser",
        description="Construction laser unit",
        category_name="Measurement",
        daily_price=Decimal("90.00"),
    )

    results = service.recommend(
        source,
        [mid_price_low_sim, mid_price_high_sim, closest_price],
        mode=RecommendationMode.ALTERNATIVE,
    )

    assert [item.profile.product_id for item in results] == [UUID_2, UUID_3, UUID_4]


def test_optional_price_difference_filtering(service: RecommendationService) -> None:
    source = _make_candidate(
        UUID_1,
        "Portable Compressor",
        description="Oil-free air compressor",
        category_name="Air Tools",
        daily_price=Decimal("100.00"),
    )
    exact = _make_candidate(
        UUID_2,
        "Compact Air Compressor",
        description="Oil-free air compressor",
        category_name="Air Tools",
        daily_price=Decimal("100.00"),
    )
    at_boundary = _make_candidate(
        UUID_3,
        "Twin Tank Air Compressor",
        description="Oil-free air compressor",
        category_name="Air Tools",
        daily_price=Decimal("120.00"),
    )
    outside_limit = _make_candidate(
        UUID_4,
        "Industrial Air Compressor",
        description="Oil-free air compressor",
        category_name="Air Tools",
        daily_price=Decimal("125.00"),
    )

    within_20 = service.recommend(
        source,
        [exact, at_boundary, outside_limit],
        mode=RecommendationMode.ALTERNATIVE,
        max_price_diff_pct=20.0,
    )
    assert [item.profile.product_id for item in within_20] == [UUID_2, UUID_3]

    exact_only = service.recommend(
        source,
        [exact, at_boundary, outside_limit],
        mode=RecommendationMode.ALTERNATIVE,
        max_price_diff_pct=0.0,
    )
    assert [item.profile.product_id for item in exact_only] == [UUID_2]


def test_missing_source_product(service: RecommendationService) -> None:
    candidate = _make_candidate(UUID_2, "Hammer Drill", description="Cordless drill", category_name="Tools")
    invalid_sources = [
        _make_candidate("", "Empty ID Source", description="Cordless drill", category_name="Tools"),
        _make_candidate("not-a-uuid", "Malformed ID Source", description="Cordless drill", category_name="Tools"),
        _make_candidate(
            "00000000-0000-4000-8000-00000000000A",
            "Uppercase UUID Source",
            description="Cordless drill",
            category_name="Tools",
        ),
        _make_candidate(
            "00000000000040008000000000000001",
            "Unhyphenated UUID Source",
            description="Cordless drill",
            category_name="Tools",
        ),
        _make_candidate(0, "Int ID Source", description="Cordless drill", category_name="Tools"),  # type: ignore[arg-type]
        _make_candidate(True, "Bool ID Source", description="Cordless drill", category_name="Tools"),  # type: ignore[arg-type]
        _make_candidate(None, "None ID Source", description="Cordless drill", category_name="Tools"),  # type: ignore[arg-type]
    ]

    for mode in RecommendationMode:
        assert service.recommend(None, [candidate], mode=mode) == []
        for invalid_source in invalid_sources:
            assert service.recommend(invalid_source, [candidate], mode=mode) == []


def test_invalid_candidate_product_ids_ignored(service: RecommendationService) -> None:
    source = _make_candidate(UUID_1, "Hammer Drill", description="Cordless hammer drill", category_name="Tools")
    invalid_candidates = [
        _make_candidate("", "Empty ID Drill", description="Cordless hammer drill", category_name="Tools"),
        _make_candidate("invalid-uuid", "Malformed ID Drill", description="Cordless hammer drill", category_name="Tools"),
        _make_candidate(
            "00000000-0000-4000-8000-00000000000A",
            "Uppercase UUID Drill",
            description="Cordless hammer drill",
            category_name="Tools",
        ),
        _make_candidate(
            "{00000000-0000-4000-8000-000000000009}",
            "Braced UUID Drill",
            description="Cordless hammer drill",
            category_name="Tools",
        ),
        _make_candidate(2, "Int ID Drill", description="Cordless hammer drill", category_name="Tools"),  # type: ignore[arg-type]
        _make_candidate(uuid.UUID(UUID_3), "UUID Object Drill", description="Cordless hammer drill", category_name="Tools"),  # type: ignore[arg-type]
    ]
    valid_candidate = _make_candidate(
        UUID_2,
        "Rotary Hammer Drill",
        description="Cordless hammer drill",
        category_name="Tools",
    )

    for mode in RecommendationMode:
        results = service.recommend(source, [*invalid_candidates, valid_candidate], mode=mode)
        assert [item.profile.product_id for item in results] == [UUID_2]


def test_empty_catalogue(service: RecommendationService) -> None:
    source = _make_candidate(UUID_1, "Hammer Drill", description="Cordless drill", category_name="Tools")

    for mode in RecommendationMode:
        assert service.recommend(source, [], mode=mode) == []


def test_duplicate_product_ids(service: RecommendationService) -> None:
    source = _make_candidate(UUID_1, "Circular Saw", description="Corded wood saw", category_name="Saws")
    first_inactive = _make_candidate(
        UUID_2,
        "Track Saw",
        description="Corded wood saw",
        category_name="Saws",
        is_active=False,
    )
    duplicate_active = _make_candidate(
        UUID_2,
        "Track Saw",
        description="Corded wood saw",
        category_name="Saws",
        is_active=True,
    )
    valid_first = _make_candidate(
        UUID_3,
        "Miter Saw",
        description="Corded wood saw",
        category_name="Saws",
        daily_price=Decimal("30.00"),
    )
    results = service.recommend(
        source,
        [first_inactive, duplicate_active, valid_first],
        mode=RecommendationMode.ALTERNATIVE,
    )

    assert [item.profile.product_id for item in results] == [UUID_3]
    reversed_results = service.recommend(
        source,
        [valid_first, duplicate_active, first_inactive],
        mode=RecommendationMode.ALTERNATIVE,
    )

    assert results == reversed_results
    assert [item.profile.product_id for item in reversed_results] == [UUID_3]
    assert "20.0%" in " ".join(results[0].reasons)


def test_top_k_behaviour(service: RecommendationService) -> None:
    source = _make_candidate(UUID_1, "Camping Tent", description="Waterproof dome tent", category_name="Camping")
    c1 = _make_candidate(UUID_2, "Dome Tent", description="Waterproof dome tent", category_name="Camping")
    c2 = _make_candidate(UUID_3, "Family Tent", description="Waterproof camping tent", category_name="Camping")
    c3 = _make_candidate(UUID_4, "Hiking Tent", description="Lightweight dome", category_name="Camping")

    results = service.recommend(source, [c1, c2, c3], mode=RecommendationMode.SIMILAR, top_k=2)

    assert len(results) == 2
    assert [item.profile.product_id for item in results] == [UUID_2, UUID_3]


def test_minimum_similarity_filtering(service: RecommendationService) -> None:
    source = _make_candidate(
        UUID_1,
        "Heavy Duty Cordless Impact Driver",
        description="18V brushless lithium impact driver with battery pack and charger.",
        category_name="Power Tools",
    )
    high_sim = _make_candidate(
        UUID_2,
        "Cordless Impact Driver",
        description="18V brushless lithium impact driver with battery pack.",
        category_name="Power Tools",
    )
    low_sim = _make_candidate(
        UUID_3,
        "Heavy Duty Workbench",
        description="Steel folding garage table with vise clamp and storage tray.",
        category_name="Power Tools",
    )
    weak_cross_cat = _make_candidate(
        UUID_4,
        "Heavy Folding Ladder",
        description="Aluminum step ladder with wide platform and rubber feet.",
        category_name="Ladders",
    )

    filtered_similar = service.recommend(
        source,
        [high_sim, low_sim],
        mode=RecommendationMode.SIMILAR,
        min_similarity=0.4,
    )
    assert [item.profile.product_id for item in filtered_similar] == [UUID_2]

    default_related = service.recommend(
        source,
        [high_sim, weak_cross_cat],
        mode=RecommendationMode.RELATED,
    )
    assert [item.profile.product_id for item in default_related] == [UUID_2]


def test_invalid_price_and_quantity_handling(service: RecommendationService) -> None:
    valid_source = _make_candidate(
        UUID_1,
        "Concrete Mixer",
        description="Portable electric drum concrete mixer",
        category_name="Construction",
        daily_price=Decimal("50.00"),
    )
    missing_qty = _make_candidate(
        UUID_2,
        "Mini Concrete Mixer",
        description="Portable electric drum concrete mixer",
        category_name="Construction",
        available_quantity=None,
    )
    bool_qty = _make_candidate(
        UUID_3,
        "Compact Concrete Mixer",
        description="Portable electric drum concrete mixer",
        category_name="Construction",
        available_quantity=True,  # type: ignore[arg-type]
    )
    bad_price_none = _make_candidate(
        UUID_4,
        "Heavy Concrete Mixer",
        description="Portable electric drum concrete mixer",
        category_name="Construction",
        daily_price=None,
    )
    bad_price_zero = _make_candidate(
        UUID_5,
        "Pro Concrete Mixer",
        description="Portable electric drum concrete mixer",
        category_name="Construction",
        daily_price=Decimal("0"),
    )
    bad_price_nan = _make_candidate(
        UUID_6,
        "Max Concrete Mixer",
        description="Portable electric drum concrete mixer",
        category_name="Construction",
        daily_price=Decimal("NaN"),
    )
    valid_candidate = _make_candidate(
        UUID_7,
        "Electric Concrete Mixer",
        description="Portable electric drum concrete mixer",
        category_name="Construction",
        daily_price=Decimal("55.00"),
    )

    alt_results = service.recommend(
        valid_source,
        [missing_qty, bool_qty, bad_price_none, bad_price_zero, bad_price_nan, valid_candidate],
        mode=RecommendationMode.ALTERNATIVE,
    )
    assert [item.profile.product_id for item in alt_results] == [UUID_7]

    for bad_source_price in (None, Decimal("0"), Decimal("-10.00"), Decimal("NaN")):
        bad_source = _make_candidate(
            UUID_1,
            "Concrete Mixer",
            description="Portable electric drum concrete mixer",
            category_name="Construction",
            daily_price=bad_source_price,
        )
        assert (
            service.recommend(bad_source, [valid_candidate], mode=RecommendationMode.ALTERNATIVE)
            == []
        )


def test_deterministic_ranking(service: RecommendationService) -> None:
    source = _make_candidate(
        UUID_1,
        "DSLR Camera",
        description="Full frame photography camera",
        category_name="Cameras",
        daily_price=Decimal("60.00"),
    )
    tied_30 = _make_candidate(
        UUID_30,
        "Mirrorless Camera",
        description="Full frame photography camera",
        category_name="Cameras",
        daily_price=Decimal("65.00"),
    )
    tied_10 = _make_candidate(
        UUID_10,
        "Mirrorless Camera",
        description="Full frame photography camera",
        category_name="Cameras",
        daily_price=Decimal("65.00"),
    )
    tied_20 = _make_candidate(
        UUID_20,
        "Mirrorless Camera",
        description="Full frame photography camera",
        category_name="Cameras",
        daily_price=Decimal("65.00"),
    )

    for mode in RecommendationMode:
        forward = service.recommend(source, [tied_30, tied_10, tied_20], mode=mode)
        backward = service.recommend(source, [tied_20, tied_10, tied_30], mode=mode)
        assert forward == backward
        assert [item.profile.product_id for item in forward] == [UUID_10, UUID_20, UUID_30]


def test_invalid_recommendation_modes_and_arguments(service: RecommendationService) -> None:
    source = _make_candidate(UUID_1, "Drill", description="Cordless drill", category_name="Tools")
    catalogue = [_make_candidate(UUID_2, "Hammer Drill", description="Cordless drill", category_name="Tools")]

    for invalid_mode in ("similar", "unknown", 123, None):
        with pytest.raises(ValueError):
            service.recommend(source, catalogue, mode=invalid_mode)  # type: ignore[arg-type]

    for invalid_top_k in (0, -1, True):
        with pytest.raises(ValueError):
            service.recommend(source, catalogue, top_k=invalid_top_k)  # type: ignore[arg-type]

    for invalid_min_sim in (-0.1, 1.1, float("nan"), True):
        with pytest.raises(ValueError):
            service.recommend(source, catalogue, min_similarity=invalid_min_sim)  # type: ignore[arg-type]

    for invalid_price_pct in (-5.0, float("nan"), float("inf"), Decimal("NaN"), True, "10"):
        with pytest.raises(ValueError):
            service.recommend(
                source,
                catalogue,
                mode=RecommendationMode.ALTERNATIVE,
                max_price_diff_pct=invalid_price_pct,  # type: ignore[arg-type]
            )

    with pytest.raises(TypeError):
        service.recommend(source, None)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        service.recommend(source, ["not a candidate"])  # type: ignore[list-item]
    with pytest.raises(TypeError):
        service.recommend("not a candidate", catalogue)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        RecommendationService(similarity_engine="not an engine")  # type: ignore[arg-type]