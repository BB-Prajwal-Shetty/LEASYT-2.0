from __future__ import annotations

import uuid

import numpy as np
import pytest

from app.services.ml.similarity_engine import (
    ProductProfile,
    SimilarityEngine,
    SimilarityResult,
    build_product_text,
    compute_tfidf_matrix,
    cosine_similarity,
    is_valid_product_id,
    tokenize_text,
)

UUID_1 = "00000000-0000-4000-8000-000000000001"
UUID_2 = "00000000-0000-4000-8000-000000000002"
UUID_3 = "00000000-0000-4000-8000-000000000003"
UUID_4 = "00000000-0000-4000-8000-000000000004"
UUID_5 = "00000000-0000-4000-8000-000000000005"
UUID_6 = "00000000-0000-4000-8000-000000000006"
UUID_10 = "00000000-0000-4000-8000-000000000010"
UUID_11 = "00000000-0000-4000-8000-000000000011"
UUID_20 = "00000000-0000-4000-8000-000000000020"
UUID_30 = "00000000-0000-4000-8000-000000000030"
UUID_40 = "00000000-0000-4000-8000-000000000040"
UUID_50 = "00000000-0000-4000-8000-000000000050"
UUID_999 = "00000000-0000-4000-8000-000000000999"


@pytest.fixture
def engine() -> SimilarityEngine:
    return SimilarityEngine()


def test_identical_product_descriptions(engine: SimilarityEngine) -> None:
    catalogue = [
        ProductProfile(
            product_id=UUID_1,
            name="Cordless Hammer Drill",
            description="Heavy-duty 18V brushless drill with two lithium batteries and case.",
            category_name="Power Tools",
            attributes={"brand": "Bosch", "voltage": "18V"},
        ),
        ProductProfile(
            product_id=UUID_2,
            name="Cordless Hammer Drill",
            description="Heavy-duty 18V brushless drill with two lithium batteries and case.",
            category_name="Power Tools",
            attributes={"brand": "Bosch", "voltage": "18V"},
        ),
        ProductProfile(
            product_id=UUID_3,
            name="Four Person Tent",
            description="Waterproof dome camping tent with fiberglass poles.",
            category_name="Camping",
        ),
    ]

    results = engine.rank_similar(UUID_1, catalogue)

    assert len(results) == 2
    assert results[0].product_id == UUID_2
    assert results[0].score == pytest.approx(1.0)
    assert results[1].product_id == UUID_3
    assert results[1].score == pytest.approx(0.0)


def test_highly_similar_products(engine: SimilarityEngine) -> None:
    catalogue = [
        ProductProfile(
            product_id=UUID_10,
            name="Bosch 18V Cordless Drill",
            description="Compact brushless hammer drill for wood and masonry.",
            category_name="Power Tools",
        ),
        ProductProfile(
            product_id=UUID_20,
            name="DeWalt 18V Cordless Drill",
            description="Lightweight brushless hammer drill for wood and metal.",
            category_name="Power Tools",
        ),
        ProductProfile(
            product_id=UUID_30,
            name="Corded Circular Saw",
            description="High torque saw for cutting wood timber boards.",
            category_name="Power Tools",
        ),
        ProductProfile(
            product_id=UUID_40,
            name="DSLR Camera Tripod",
            description="Aluminum photography stand with fluid pan head.",
            category_name="Photography",
        ),
    ]

    results = engine.rank_similar(UUID_10, catalogue)

    assert [result.product_id for result in results] == [UUID_20, UUID_30, UUID_40]
    assert results[0].score > results[1].score > results[2].score
    assert results[0].score > 0.5
    assert results[2].score == pytest.approx(0.0)


def test_unrelated_products(engine: SimilarityEngine) -> None:
    catalogue = [
        ProductProfile(
            product_id=UUID_1,
            name="Electric Pressure Washer",
            description="High pressure patio cleaner with spray lance.",
            category_name="Garden Equipment",
        ),
        ProductProfile(
            product_id=UUID_2,
            name="Acoustic Guitar",
            description="Spruce top concert instrument with gig bag.",
            category_name="Musical Instruments",
        ),
    ]

    results = engine.rank_similar(UUID_1, catalogue)

    assert results == [SimilarityResult(product_id=UUID_2, score=0.0)]


def test_category_and_attribute_information(engine: SimilarityEngine) -> None:
    catalogue = [
        ProductProfile(
            product_id=UUID_1,
            name="Model Alpha",
            category_name="Audio Equipment",
            attributes={
                "brand": "Shure",
                "wireless": True,
                "accessories": ["receiver", "windscreen"],
                "specs": {"frequency": "UHF"},
                "deprecated": False,
            },
        ),
        ProductProfile(
            product_id=UUID_2,
            name="Model Beta",
            category_name="Audio Equipment",
            attributes={
                "brand": "Shure",
                "wireless": True,
                "accessories": ["windscreen"],
            },
        ),
        ProductProfile(
            product_id=UUID_3,
            name="Model Gamma",
            category_name="Kitchen Appliances",
            attributes={"brand": "Breville", "power": "1500W"},
        ),
    ]

    text_1 = build_product_text(catalogue[0])
    assert "deprecated" not in text_1.lower()
    assert "uhf" in text_1.lower()

    results = engine.rank_similar(UUID_1, catalogue)
    assert results[0].product_id == UUID_2
    assert results[0].score > results[1].score
    assert results[1].score > 0.0


def test_missing_descriptions(engine: SimilarityEngine) -> None:
    catalogue = [
        ProductProfile(product_id=UUID_1, name="Tile Wet Saw", description=None, category_name="Masonry"),
        ProductProfile(product_id=UUID_2, name="Diamond Tile Saw", description="", category_name="Masonry"),
        ProductProfile(product_id=UUID_3, name="Folding Kayak", description="   ", category_name="Water Sports"),
    ]

    results = engine.rank_similar(UUID_1, catalogue)

    assert [result.product_id for result in results] == [UUID_2, UUID_3]
    assert results[0].score > 0.0
    assert results[1].score == pytest.approx(0.0)


def test_missing_attributes(engine: SimilarityEngine) -> None:
    catalogue = [
        ProductProfile(product_id=UUID_1, name="Laser Level", description="Self-leveling cross line laser", attributes=None),
        ProductProfile(product_id=UUID_2, name="Rotary Laser Level", description="Self-leveling construction laser", attributes={}),
    ]

    results = engine.rank_similar(UUID_1, catalogue)

    assert len(results) == 1
    assert results[0].product_id == UUID_2
    assert results[0].score > 0.0


def test_empty_catalogue(engine: SimilarityEngine) -> None:
    assert engine.rank_similar(UUID_1, []) == []


def test_empty_product_text(engine: SimilarityEngine) -> None:
    catalogue = [
        ProductProfile(product_id=UUID_1, name="The and or!!!", description="   ", category_name=None, attributes=None),
        ProductProfile(product_id=UUID_2, name="...", description="of in to", category_name=""),
        ProductProfile(product_id=UUID_3, name="Concrete Mixer", description="Portable electric drum mixer."),
    ]

    assert tokenize_text("The and or!!!") == []
    tfidf_matrix, vocab = compute_tfidf_matrix([tokenize_text(build_product_text(p)) for p in catalogue[:2]])
    assert tfidf_matrix.shape == (2, 0)
    assert vocab == ()

    results = engine.rank_similar(UUID_1, catalogue)
    assert results == [
        SimilarityResult(product_id=UUID_2, score=0.0),
        SimilarityResult(product_id=UUID_3, score=0.0),
    ]


def test_zero_vector_cosine_similarity() -> None:
    assert cosine_similarity(np.zeros(4), np.array([1.0, 2.0, 3.0, 4.0])) == 0.0
    assert cosine_similarity(np.zeros(3), np.zeros(3)) == 0.0
    assert cosine_similarity([], []) == 0.0


def test_source_product_exclusion(engine: SimilarityEngine) -> None:
    single_item_catalogue = [ProductProfile(product_id=UUID_5, name="Generator", description="Inverter generator")]
    assert engine.rank_similar(UUID_5, single_item_catalogue) == []

    catalogue = [
        ProductProfile(product_id=UUID_5, name="Generator", description="Portable inverter generator"),
        ProductProfile(product_id=UUID_6, name="Power Station", description="Portable battery generator"),
    ]
    results = engine.rank_similar(UUID_5, catalogue)
    assert all(result.product_id != UUID_5 for result in results)
    assert [result.product_id for result in results] == [UUID_6]


def test_duplicate_product_ids(engine: SimilarityEngine) -> None:
    catalogue = [
        ProductProfile(product_id=UUID_1, name="Extension Ladder", description="Aluminum telescopic ladder"),
        ProductProfile(product_id=UUID_2, name="Step Ladder", description="Aluminum folding ladder"),
        ProductProfile(product_id=UUID_2, name="Duplicate Ignored", description="Unrelated cello instrument"),
        ProductProfile(product_id=UUID_1, name="Duplicate Source Ignored", description="Something else"),
    ]

    results = engine.rank_similar(UUID_1, catalogue)

    assert len(results) == 1
    assert results[0].product_id == UUID_2
    assert results[0].score > 0.0


def test_uuid_validation_helper() -> None:
    assert is_valid_product_id(UUID_1) is True
    assert is_valid_product_id("550e8400-e29b-41d4-a716-446655440000") is True

    invalid_values = [
        "",
        "   ",
        "not-a-uuid",
        "12345",
        "00000000-0000-4000-8000-00000000000g",
        "00000000-0000-4000-8000-00000000000",
        "00000000-0000-4000-8000-00000000000A",
        "00000000000040008000000000000001",
        "{00000000-0000-4000-8000-000000000001}",
        "urn:uuid:00000000-0000-4000-8000-000000000001",
        f" {UUID_1} ",
        None,
        0,
        10,
        True,
        uuid.UUID(UUID_1),
    ]
    for invalid_value in invalid_values:
        assert is_valid_product_id(invalid_value) is False


def test_invalid_product_ids(engine: SimilarityEngine) -> None:
    catalogue = [
        ProductProfile(product_id="", name="Empty ID Product", description="Hammer drill"),
        ProductProfile(product_id="not-a-uuid", name="Malformed ID Product", description="Hammer drill"),
        ProductProfile(
            product_id="00000000-0000-4000-8000-00000000000A",
            name="Uppercase UUID Product",
            description="Hammer drill",
        ),
        ProductProfile(
            product_id="00000000000040008000000000000001",
            name="Unhyphenated UUID Product",
            description="Hammer drill",
        ),
        ProductProfile(product_id=123, name="Integer ID Product", description="Hammer drill"),  # type: ignore[arg-type]
        ProductProfile(product_id=True, name="Boolean ID Product", description="Hammer drill"),  # type: ignore[arg-type]
        ProductProfile(product_id=None, name="None ID Product", description="Hammer drill"),  # type: ignore[arg-type]
        ProductProfile(product_id=UUID_10, name="Hammer Drill", description="Cordless hammer drill"),
        ProductProfile(product_id=UUID_11, name="Rotary Hammer", description="Heavy duty hammer drill"),
    ]

    assert engine.rank_similar("", catalogue) == []
    assert engine.rank_similar("not-a-uuid", catalogue) == []
    assert engine.rank_similar("00000000-0000-4000-8000-00000000000A", catalogue) == []
    assert engine.rank_similar("00000000000040008000000000000001", catalogue) == []
    assert engine.rank_similar(UUID_999, catalogue) == []
    assert engine.rank_similar(123, catalogue) == []  # type: ignore[arg-type]
    assert engine.rank_similar(True, catalogue) == []  # type: ignore[arg-type]
    assert engine.rank_similar(None, catalogue) == []  # type: ignore[arg-type]

    results = engine.rank_similar(UUID_10, catalogue)
    assert [result.product_id for result in results] == [UUID_11]


def test_deterministic_ordering(engine: SimilarityEngine) -> None:
    catalogue_a = [
        ProductProfile(product_id=UUID_1, name="Camping Stove", description="Portable propane burner"),
        ProductProfile(product_id=UUID_30, name="Propane Stove", description="Compact portable burner"),
        ProductProfile(product_id=UUID_10, name="Propane Stove", description="Compact portable burner"),
        ProductProfile(product_id=UUID_20, name="Propane Stove", description="Compact portable burner"),
        ProductProfile(product_id=UUID_50, name="Ceramic Mug", description="Handmade coffee cup"),
        ProductProfile(product_id=UUID_40, name="Ceramic Mug", description="Handmade coffee cup"),
    ]
    catalogue_b = list(reversed(catalogue_a))

    results_a = engine.rank_similar(UUID_1, catalogue_a)
    results_b = engine.rank_similar(UUID_1, catalogue_b)

    assert results_a == results_b
    assert [result.product_id for result in results_a] == [UUID_10, UUID_20, UUID_30, UUID_40, UUID_50]


def test_similarity_score_boundaries(engine: SimilarityEngine) -> None:
    assert cosine_similarity([1.0, 1.0], [1.0, 1.0]) == pytest.approx(1.0)
    assert cosine_similarity([1.0, 0.0], [-1.0, 0.0]) == pytest.approx(-1.0)

    catalogue = [
        ProductProfile(product_id=UUID_1, name="Exact Match", description="Heavy duty demolition breaker"),
        ProductProfile(product_id=UUID_2, name="Exact Match", description="Heavy duty demolition breaker"),
        ProductProfile(product_id=UUID_3, name="Partial Match", description="Heavy duty chisel"),
        ProductProfile(product_id=UUID_4, name="No Match", description="Acoustic violin bow"),
    ]

    all_results = engine.rank_similar(UUID_1, catalogue)
    for result in all_results:
        assert 0.0 <= result.score <= 1.0

    filtered = engine.rank_similar(UUID_1, catalogue, min_score=0.5, top_k=1)
    assert len(filtered) == 1
    assert filtered[0].product_id == UUID_2


def test_input_validation(engine: SimilarityEngine) -> None:
    catalogue = [ProductProfile(product_id=UUID_1, name="Item A"), ProductProfile(product_id=UUID_2, name="Item B")]

    with pytest.raises(ValueError):
        engine.rank_similar(UUID_1, catalogue, top_k=0)
    with pytest.raises(ValueError):
        engine.rank_similar(UUID_1, catalogue, top_k=-2)
    with pytest.raises(ValueError):
        engine.rank_similar(UUID_1, catalogue, top_k=True)  # type: ignore[arg-type]

    with pytest.raises(ValueError):
        engine.rank_similar(UUID_1, catalogue, min_score=-0.1)
    with pytest.raises(ValueError):
        engine.rank_similar(UUID_1, catalogue, min_score=1.1)
    with pytest.raises(ValueError):
        engine.rank_similar(UUID_1, catalogue, min_score=float("nan"))
    with pytest.raises(ValueError):
        engine.rank_similar(UUID_1, catalogue, min_score=True)

    with pytest.raises(TypeError):
        engine.rank_similar(UUID_1, None)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        engine.rank_similar(UUID_1, ["not a profile"])  # type: ignore[list-item]
    with pytest.raises(TypeError):
        ProductProfile(product_id=UUID_1, name="Bad Attrs", attributes="not a mapping")  # type: ignore[arg-type]

    with pytest.raises(ValueError):
        cosine_similarity([[1.0, 2.0]], [[1.0, 2.0]])  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        cosine_similarity([1.0, 2.0], [1.0])
    with pytest.raises(ValueError):
        cosine_similarity([1.0, float("nan")], [1.0, 2.0])