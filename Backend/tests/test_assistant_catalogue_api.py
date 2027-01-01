"""Integration tests for Jinjurli assistant API catalogue and intent routing."""

from __future__ import annotations

from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.api.v1.assistant import get_ai_settings_dep, get_rag_service
from app.core.ai_config import AISettings
from app.core.assistant_rate_limit import InMemoryRateLimiter, get_rate_limiter
from app.database.connection import get_db
from app.main import app
from app.models import (
    Base,
    Category,
    Inventory,
    Product,
    ProductAttribute,
    ProductImage,
    Warehouse,
)
from app.schemas.assistant import SourceReference
from app.services.ai.intent_classifier import AssistantIntent


class StubRAGService:
    """Deterministic RAG test double to verify routing without calling Ollama."""

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    async def answer_turn(
        self,
        *,
        message: str,
        history: list[Any],
        model_tier: str,
    ) -> SimpleNamespace:
        self.calls.append(
            {
                "message": message,
                "history": history,
                "model_tier": model_tier,
            }
        )
        return SimpleNamespace(
            answer="Security deposits are refunded within 5 business days after inspection [Source: policy.pdf, Page 1].",
            sources=[
                SourceReference(
                    document="policy.pdf",
                    page=1,
                    section="Deposits",
                    score=0.95,
                )
            ],
            grounded=True,
            model="qwen3:4b",
            status="ok",
        )


@pytest.fixture()
def db_session() -> Iterator[Session]:
    """Provide an isolated in-memory SQLite session with foreign keys enabled."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(engine, "connect")
    def _enable_sqlite_foreign_keys(
        dbapi_connection: Any,
        _connection_record: Any,
    ) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(bind=engine, class_=Session, expire_on_commit=False)
    session = session_factory()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def _seed_catalogue(db_session: Session) -> dict[str, Any]:
    active_gadgets = Category(name="Gadgets", slug="gadgets", is_active=True)
    inactive_books = Category(name="Books", slug="books", is_active=False)
    db_session.add_all([active_gadgets, inactive_books])
    db_session.flush()

    camera = Product(
        category=active_gadgets,
        name="Canon EOS DSLR Camera",
        slug="canon-eos-dslr-camera",
        sku="SECRET-SKU-CAM-01",
        description="Full-frame DSLR kit for events.",
        daily_rental_price=Decimal("799.50"),
        security_deposit=Decimal("5000.00"),
        is_active=True,
        is_featured=True,
    )
    second_camera = Product(
        category=active_gadgets,
        name="Sony Alpha Camera",
        slug="sony-alpha-camera",
        sku="SECRET-SKU-CAM-02",
        description="Compact mirrorless camera.",
        daily_rental_price=Decimal("650.00"),
        security_deposit=Decimal("4000.00"),
        is_active=True,
        is_featured=False,
    )
    inactive_product = Product(
        category=active_gadgets,
        name="Retired Projector",
        slug="retired-projector",
        sku="SECRET-SKU-PRJ-99",
        description="No longer rented.",
        daily_rental_price=Decimal("400.00"),
        security_deposit=Decimal("2000.00"),
        is_active=False,
        is_featured=False,
    )
    inactive_category_product = Product(
        category=inactive_books,
        name="Hidden Camera Guide",
        slug="hidden-camera-guide",
        sku="SECRET-SKU-BK-01",
        description="Book in inactive category.",
        daily_rental_price=Decimal("50.00"),
        security_deposit=Decimal("200.00"),
        is_active=True,
        is_featured=False,
    )
    db_session.add_all(
        [camera, second_camera, inactive_product, inactive_category_product]
    )
    db_session.flush()

    db_session.add_all(
        [
            ProductImage(
                product=camera,
                image_url="https://cdn.example.com/canon-2.jpg",
                alt_text="Side angle",
                display_order=2,
                is_primary=False,
            ),
            ProductImage(
                product=camera,
                image_url="https://cdn.example.com/canon-1.jpg",
                alt_text="Front view",
                display_order=1,
                is_primary=True,
            ),
            ProductAttribute(product=camera, name="Sensor", value="Full Frame"),
            ProductAttribute(product=camera, name="Mount", value="EF"),
        ]
    )

    active_wh = Warehouse(
        name="Indiranagar Secret Hub",
        code="BLR-IND-INTERNAL",
        address="12 Private Lane",
        locality="Indiranagar",
        city="Bengaluru",
        state="Karnataka",
        postal_code="560038",
        is_active=True,
    )
    inactive_wh = Warehouse(
        name="Old Closed Depot",
        code="BLR-OLD-INTERNAL",
        address="99 Old Road",
        locality="Whitefield",
        city="Bengaluru",
        state="Karnataka",
        postal_code="560066",
        is_active=False,
    )
    db_session.add_all([active_wh, inactive_wh])
    db_session.flush()

    db_session.add_all(
        [
            Inventory(
                product=camera,
                warehouse=active_wh,
                total_quantity=6,
                reserved_quantity=2,
            ),
            Inventory(
                product=camera,
                warehouse=inactive_wh,
                total_quantity=40,
                reserved_quantity=0,
            ),
            Inventory(
                product=second_camera,
                warehouse=active_wh,
                total_quantity=3,
                reserved_quantity=1,
            ),
        ]
    )
    db_session.commit()
    return {"camera": camera, "second_camera": second_camera}


def _configure_overrides(
    tmp_path: Path,
    db_session: Session,
    *,
    ai_enabled: bool = True,
    max_requests: int = 10,
) -> tuple[AISettings, StubRAGService]:
    settings = AISettings(
        _env_file=None,
        AI_ENABLED=ai_enabled,
        AI_KB_DIR=str(tmp_path / "kb"),
        AI_VECTOR_STORE_DIR=str(tmp_path / "vs"),
        AI_MAX_INPUT_LENGTH=200,
        AI_MAX_HISTORY_MESSAGES=4,
        AI_MAX_HISTORY_TOTAL_CHARS=1000,
        AI_MAX_REQUEST_BODY_BYTES=16384,
    )
    rag_stub = StubRAGService()
    limiter = InMemoryRateLimiter(max_requests=max_requests, window_seconds=60)

    def _override_get_db() -> Iterator[Session]:
        yield db_session

    app.dependency_overrides[get_ai_settings_dep] = lambda: settings
    app.dependency_overrides[get_rag_service] = lambda: rag_stub
    app.dependency_overrides[get_rate_limiter] = lambda: limiter
    app.dependency_overrides[get_db] = _override_get_db
    return settings, rag_stub


@pytest.mark.asyncio
async def test_knowledge_query_preserves_rag_flow(
    tmp_path: Path,
    db_session: Session,
) -> None:
    _, rag_stub = _configure_overrides(tmp_path, db_session)
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            resp = await client.post(
                "/api/v1/assistant/turn",
                json={
                    "message": "What is your security deposit refund policy?",
                    "history": [{"role": "user", "content": "Hello"}],
                    "model_tier": "complex",
                },
            )

        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "ok"
        assert body["grounded"] is True
        assert body["model"] == "qwen3:4b"
        assert body["intent"] == AssistantIntent.KNOWLEDGE_QUERY
        assert body["products"] == []
        assert [s["document"] for s in body["sources"]] == ["policy.pdf"]
        assert len(rag_stub.calls) == 1
        assert rag_stub.calls[0]["model_tier"] == "complex"
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_product_search_returns_customer_safe_catalogue_results_without_rag(
    tmp_path: Path,
    db_session: Session,
) -> None:
    _seed_catalogue(db_session)
    _, rag_stub = _configure_overrides(tmp_path, db_session)

    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            resp = await client.post(
                "/api/v1/assistant/turn",
                json={"message": "Show me camera for rent"},
            )
            plural_resp = await client.post(
                "/api/v1/assistant/turn",
                json={"message": "Show me cameras available for rent"},
            )

        assert resp.status_code == 200
        body = resp.json()
        assert plural_resp.status_code == 200
        plural_body = plural_resp.json()
        assert plural_body["status"] == "ok"
        assert plural_body["grounded"] is True
        assert [p["slug"] for p in plural_body["products"]] == [
            "canon-eos-dslr-camera",
            "sony-alpha-camera",
        ]
        assert body["status"] == "ok"
        assert body["grounded"] is True
        assert body["model"] is None
        assert body["sources"] == []
        assert body["intent"] == AssistantIntent.PRODUCT_SEARCH
        assert len(rag_stub.calls) == 0

        assert "does not guarantee booking or reservation" in body["answer"].lower()
        assert "3-hour" not in body["answer"].lower()
        assert "three-hour" not in body["answer"].lower()

        products = body["products"]
        assert [p["slug"] for p in products] == [
            "canon-eos-dslr-camera",
            "sony-alpha-camera",
        ]

        canon = products[0]
        assert canon["name"] == "Canon EOS DSLR Camera"
        assert canon["description"] == "Full-frame DSLR kit for events."
        assert canon["daily_rental_price"] == "799.50"
        assert canon["security_deposit"] == "5000.00"
        assert canon["category_name"] == "Gadgets"
        assert canon["category_slug"] == "gadgets"
        assert canon["available_quantity"] == 4
        assert [img["image_url"] for img in canon["images"]] == [
            "https://cdn.example.com/canon-1.jpg",
            "https://cdn.example.com/canon-2.jpg",
        ]
        assert canon["attributes"] == [
            {"name": "mount", "value": "EF"},
            {"name": "sensor", "value": "Full Frame"},
        ]

        serialized = resp.text
        for secret in (
            "SECRET-SKU",
            "Indiranagar Secret Hub",
            "BLR-IND-INTERNAL",
            "12 Private Lane",
            "Old Closed Depot",
            "retired-projector",
            "hidden-camera-guide",
        ):
            assert secret not in serialized

        for forbidden_key in (
            "sku",
            "warehouse",
            "warehouse_id",
            "total_quantity",
            "reserved_quantity",
            "inventory_records",
        ):
            assert forbidden_key not in canon
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_product_search_extracts_category_price_featured_and_quantity_filters(
    tmp_path: Path,
    db_session: Session,
) -> None:
    _seed_catalogue(db_session)
    jewellery = Category(name="Jewellery", slug="jewellery", is_active=True)
    db_session.add(jewellery)
    db_session.flush()

    necklace = Product(
        category=jewellery,
        name="Kundan Temple Necklace",
        slug="kundan-temple-necklace",
        sku="SECRET-SKU-JWL-01",
        description="Traditional gold-plated necklace.",
        daily_rental_price=Decimal("350.00"),
        security_deposit=Decimal("1500.00"),
        is_active=True,
        is_featured=True,
    )
    db_session.add(necklace)
    db_session.flush()

    active_wh = db_session.query(Warehouse).filter(Warehouse.is_active.is_(True)).first()
    assert active_wh is not None

    db_session.add(
        Inventory(
            product=necklace,
            warehouse=active_wh,
            total_quantity=6,
            reserved_quantity=1,
        )
    )
    db_session.commit()

    _configure_overrides(tmp_path, db_session)

    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            under_price = await client.post(
                "/api/v1/assistant/turn",
                json={"message": "Show me gadgets under 700"},
            )
            featured_stock = await client.post(
                "/api/v1/assistant/turn",
                json={"message": "Find featured gadgets with at least 2 available"},
            )
            jewelry_range = await client.post(
                "/api/v1/assistant/turn",
                json={"message": "Show me jewelry between 200 and 500"},
            )
            no_match = await client.post(
                "/api/v1/assistant/turn",
                json={"message": "Show me gadgets above 2000"},
            )

        assert under_price.status_code == 200
        assert [p["slug"] for p in under_price.json()["products"]] == [
            "sony-alpha-camera"
        ]

        assert featured_stock.status_code == 200
        assert [p["slug"] for p in featured_stock.json()["products"]] == [
            "canon-eos-dslr-camera"
        ]

        assert jewelry_range.status_code == 200
        assert [p["slug"] for p in jewelry_range.json()["products"]] == [
            "kundan-temple-necklace"
        ]

        assert no_match.status_code == 200
        assert no_match.json()["status"] == "no_results"
        assert no_match.json()["products"] == []
    finally:
        app.dependency_overrides.clear()

@pytest.mark.asyncio
@pytest.mark.parametrize(
    "message",
    [
        "Show me gadgets between 1000 and 500",
        "Show me gadgets under -100",
        "Find gadgets with at least -2 available",
    ],
)
async def test_product_search_rejects_invalid_extracted_filters(
    tmp_path: Path,
    db_session: Session,
    message: str,
) -> None:
    _seed_catalogue(db_session)
    _configure_overrides(tmp_path, db_session)

    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            response = await client.post(
                "/api/v1/assistant/turn",
                json={"message": message},
            )

        assert response.status_code == 422
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_product_search_for_inactive_or_nonexistent_returns_no_results(
    tmp_path: Path,
    db_session: Session,
) -> None:
    _seed_catalogue(db_session)
    _, rag_stub = _configure_overrides(tmp_path, db_session)

    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            resp_inactive = await client.post(
                "/api/v1/assistant/turn",
                json={"message": "Search for Retired Projector"},
            )
            resp_hidden_cat = await client.post(
                "/api/v1/assistant/turn",
                json={"message": "Find Hidden Camera Guide"},
            )

        for resp in (resp_inactive, resp_hidden_cat):
            assert resp.status_code == 200
            body = resp.json()
            assert body["status"] == "no_results"
            assert body["grounded"] is False
            assert body["products"] == []
            assert body["sources"] == []
            assert body["intent"] == AssistantIntent.PRODUCT_SEARCH

        assert len(rag_stub.calls) == 0
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_product_details_handles_clarification_and_verified_slug(
    tmp_path: Path,
    db_session: Session,
) -> None:
    _seed_catalogue(db_session)
    _, rag_stub = _configure_overrides(tmp_path, db_session)

    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            ambiguous_resp = await client.post(
                "/api/v1/assistant/turn",
                json={"message": "What is the daily rental price of camera?"},
            )
            missing_resp = await client.post(
                "/api/v1/assistant/turn",
                json={"message": "Is the retired-projector available?"},
            )
            verified_resp = await client.post(
                "/api/v1/assistant/turn",
                json={"message": "Tell me more about canon-eos-dslr-camera"},
            )

        for clarification in (ambiguous_resp, missing_resp):
            assert clarification.status_code == 200
            body = clarification.json()
            assert body["status"] == "clarification"
            assert body["grounded"] is False
            assert body["products"] == []
            assert body["sources"] == []
            assert body["intent"] == AssistantIntent.PRODUCT_DETAILS

        assert verified_resp.status_code == 200
        verified_body = verified_resp.json()
        assert verified_body["status"] == "ok"
        assert verified_body["grounded"] is True
        assert verified_body["intent"] == AssistantIntent.PRODUCT_DETAILS
        assert len(verified_body["products"]) == 1
        assert verified_body["products"][0]["slug"] == "canon-eos-dslr-camera"
        assert verified_body["products"][0]["available_quantity"] == 4
        assert "does not guarantee booking or reservation" in verified_body["answer"].lower()
        assert len(rag_stub.calls) == 0
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("message", "expected_intent"),
    [
        ("Can you recommend a camera for a wedding?", AssistantIntent.PRODUCT_RECOMMENDATION),
        ("Compare Canon EOS DSLR Camera vs Sony Alpha Camera", AssistantIntent.PRODUCT_COMPARISON),
        ("Hello there!", AssistantIntent.UNKNOWN),
        ("show me something", AssistantIntent.UNKNOWN),
    ],
)
async def test_recommendation_comparison_and_unknown_return_clarification_without_rag(
    tmp_path: Path,
    db_session: Session,
    message: str,
    expected_intent: AssistantIntent,
) -> None:
    _seed_catalogue(db_session)
    _, rag_stub = _configure_overrides(tmp_path, db_session)

    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            resp = await client.post(
                "/api/v1/assistant/turn",
                json={"message": message},
            )

        assert resp.status_code == 200
        body = resp.json()
        assert body["intent"] == expected_intent
        assert body["sources"] == []
        assert body["model"] is None
        assert len(rag_stub.calls) == 0

        if expected_intent is AssistantIntent.PRODUCT_RECOMMENDATION:
            assert body["status"] == "ok"
            assert body["grounded"] is True
            assert len(body["products"]) > 0
            assert all(product["available_quantity"] > 0 for product in body["products"])
        elif expected_intent is AssistantIntent.PRODUCT_COMPARISON:
            assert body["status"] == "ok"
            assert body["grounded"] is True
            assert len(body["products"]) == 2
            assert "Canon EOS DSLR Camera" in body["answer"]
            assert "Sony Alpha Camera" in body["answer"]
        else:
            assert body["status"] == "clarification"
            assert body["grounded"] is False
            assert body["products"] == []
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_rate_limit_validation_size_limit_and_disabled_behavior_preserved(
    tmp_path: Path,
    db_session: Session,
) -> None:
    _seed_catalogue(db_session)
    _configure_overrides(tmp_path, db_session, ai_enabled=True, max_requests=3)

    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            too_long = await client.post(
                "/api/v1/assistant/turn",
                json={"message": "x" * 250},
            )
            assert too_long.status_code == 422

            oversized_body = await client.post(
                "/api/v1/assistant/turn",
                content=b'{"message": "' + (b"a" * 20000) + b'"}',
                headers={"Content-Type": "application/json"},
            )
            assert oversized_body.status_code == 413

            first = await client.post(
                "/api/v1/assistant/turn",
                json={"message": "Show me camera for rent"},
            )
            assert first.status_code == 200

            second = await client.post(
                "/api/v1/assistant/turn",
                json={"message": "Hello there!"},
            )
            assert second.status_code == 200

            rate_limited = await client.post(
                "/api/v1/assistant/turn",
                json={"message": "Show me camera for rent"},
            )
            assert rate_limited.status_code == 429
            assert "retry-after" in rate_limited.headers

        _configure_overrides(tmp_path, db_session, ai_enabled=False, max_requests=10)
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            disabled_resp = await client.post(
                "/api/v1/assistant/turn",
                json={"message": "Show me camera for rent"},
            )
            assert disabled_resp.status_code == 503
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_product_search_handles_rent_suffixes_tell_me_prefix_price_units_and_featured(
    tmp_path: Path,
    db_session: Session,
) -> None:
    seeded = _seed_catalogue(db_session)
    books = db_session.query(Category).filter(Category.slug == "books").one()
    books.is_active = True
    db_session.flush()

    clean_code = Product(
        category=books,
        name="Clean Code",
        slug="clean-code",
        sku="SECRET-SKU-BK-10",
        description="Agile software craftsmanship.",
        daily_rental_price=Decimal("85.00"),
        security_deposit=Decimal("300.00"),
        is_active=True,
        is_featured=False,
    )
    ddia = Product(
        category=books,
        name="Designing Data-Intensive Applications",
        slug="designing-data-intensive-applications",
        sku="SECRET-SKU-BK-11",
        description="Distributed systems architecture.",
        daily_rental_price=Decimal("120.00"),
        security_deposit=Decimal("300.00"),
        is_active=True,
        is_featured=False,
    )
    db_session.add_all([clean_code, ddia])
    db_session.commit()

    _, rag_stub = _configure_overrides(tmp_path, db_session)

    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            find_books = await client.post(
                "/api/v1/assistant/turn",
                json={"message": "Find books for rent"},
            )
            browse_gadgets = await client.post(
                "/api/v1/assistant/turn",
                json={"message": "Browse gadgets for rent"},
            )
            show_all_gadgets = await client.post(
                "/api/v1/assistant/turn",
                json={"message": "Show all gadgets for rent"},
            )
            tell_me_books = await client.post(
                "/api/v1/assistant/turn",
                json={"message": "Tell me books under 100"},
            )
            tell_me_which_books = await client.post(
                "/api/v1/assistant/turn",
                json={"message": "Tell me which books are under 100"},
            )
            books_rupees_day = await client.post(
                "/api/v1/assistant/turn",
                json={"message": "Find books under ₹100/day"},
            )
            featured_present = await client.post(
                "/api/v1/assistant/turn",
                json={"message": "Show featured rentals"},
            )

            for resp, expected_slugs in (
                (
                    find_books,
                    [
                        "clean-code",
                        "designing-data-intensive-applications",
                        "hidden-camera-guide",
                    ],
                ),
                (browse_gadgets, ["canon-eos-dslr-camera", "sony-alpha-camera"]),
                (show_all_gadgets, ["canon-eos-dslr-camera", "sony-alpha-camera"]),
                (tell_me_books, ["clean-code", "hidden-camera-guide"]),
                (tell_me_which_books, ["clean-code", "hidden-camera-guide"]),
                (books_rupees_day, ["clean-code", "hidden-camera-guide"]),
                (featured_present, ["canon-eos-dslr-camera"]),
            ):
                assert resp.status_code == 200
                body = resp.json()
                assert body["intent"] == AssistantIntent.PRODUCT_SEARCH
                assert body["status"] == "ok"
                assert body["grounded"] is True
                assert [p["slug"] for p in body["products"]] == expected_slugs

            # When no active products are marked featured, return an honest no_results response
            seeded["camera"].is_featured = False
            db_session.commit()

            featured_empty = await client.post(
                "/api/v1/assistant/turn",
                json={"message": "Show featured rentals"},
            )
            assert featured_empty.status_code == 200
            empty_body = featured_empty.json()
            assert empty_body["intent"] == AssistantIntent.PRODUCT_SEARCH
            assert empty_body["status"] == "no_results"
            assert empty_body["grounded"] is False
            assert empty_body["products"] == []
            assert "featured" in empty_body["answer"].lower()
            assert len(rag_stub.calls) == 0
    finally:
        app.dependency_overrides.clear()


def test_singularize_search_query_preserves_non_plural_words_and_fixes_lenses() -> None:
    from app.api.v1.assistant import _singularize_search_query

    assert _singularize_search_query("news") is None
    assert _singularize_search_query("tech news") is None
    assert _singularize_search_query("lens") is None
    assert _singularize_search_query("camera lens") is None
    assert _singularize_search_query("canvas") is None
    assert _singularize_search_query("series") is None
    assert _singularize_search_query("books") == "book"
    assert _singularize_search_query("lenses") == "lens"
    assert _singularize_search_query("camera lenses") == "camera lens"
    assert _singularize_search_query("watches") == "watch"
    assert _singularize_search_query("accessories") == "accessory"


@pytest.mark.asyncio
async def test_product_search_singularization_edge_cases_via_api(
    tmp_path: Path,
    db_session: Session,
) -> None:
    _seed_catalogue(db_session)
    books = db_session.query(Category).filter(Category.slug == "books").one()
    books.is_active = True
    gadgets = db_session.query(Category).filter(Category.slug == "gadgets").one()
    db_session.flush()

    new_arrival = Product(
        category=books,
        name="New Arrival Guide",
        slug="new-arrival-guide",
        sku="SECRET-SKU-NEW-01",
        description="Fresh seasonal guide.",
        daily_rental_price=Decimal("45.00"),
        security_deposit=Decimal("200.00"),
        is_active=True,
        is_featured=False,
    )
    prime_lens = Product(
        category=gadgets,
        name="Sony 50mm Prime Lens",
        slug="sony-50mm-prime-lens",
        sku="SECRET-SKU-LENS-01",
        description="Fast portrait lens.",
        daily_rental_price=Decimal("320.00"),
        security_deposit=Decimal("1500.00"),
        is_active=True,
        is_featured=False,
    )
    db_session.add_all([new_arrival, prime_lens])
    db_session.commit()

    _configure_overrides(tmp_path, db_session)
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            news_resp = await client.post(
                "/api/v1/assistant/turn",
                json={"message": "Find news products for rent"},
            )
            lenses_resp = await client.post(
                "/api/v1/assistant/turn",
                json={"message": "Search portrait lenses for rent"},
            )
            lens_resp = await client.post(
                "/api/v1/assistant/turn",
                json={"message": "Show me lens for rent"},
            )

        assert news_resp.status_code == 200
        news_body = news_resp.json()
        assert news_body["intent"] == AssistantIntent.PRODUCT_SEARCH
        assert news_body["status"] == "no_results"
        assert news_body["products"] == []

        for resp in (lenses_resp, lens_resp):
            assert resp.status_code == 200
            body = resp.json()
            assert body["intent"] == AssistantIntent.PRODUCT_SEARCH
            assert body["status"] == "ok"
            assert [p["slug"] for p in body["products"]] == ["sony-50mm-prime-lens"]
    finally:
        app.dependency_overrides.clear()
