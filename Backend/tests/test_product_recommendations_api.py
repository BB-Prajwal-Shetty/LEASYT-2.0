from collections.abc import Generator
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.database.base import Base
from app.database.connection import get_db
from app.main import app
from app.models.category import Category
from app.models.inventory import Inventory
from app.models.product import Product, ProductAttribute, ProductImage
from app.models.warehouse import Warehouse

PRODUCTS_PREFIX = "/api/v1/products"

EXPECTED_RECOMMENDATION_PRODUCT_FIELDS = {
    "id",
    "name",
    "slug",
    "description",
    "daily_rental_price",
    "security_deposit",
    "category_name",
    "category_slug",
    "available_quantity",
    "images",
    "attributes",
}


@pytest.fixture()
def test_engine() -> Generator[Engine, None, None]:
    """Create an isolated in-memory SQLite engine with foreign keys enabled."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _enable_sqlite_foreign_keys(dbapi_connection: object, _connection_record: object) -> None:
        cursor = dbapi_connection.cursor()  # type: ignore[attr-defined]
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    try:
        yield engine
    finally:
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def db_session_factory(test_engine: Engine) -> sessionmaker[Session]:
    """Session factory bound to the shared test_engine."""
    return sessionmaker(bind=test_engine, autocommit=False, autoflush=False)


@pytest.fixture()
def db_session(
    db_session_factory: sessionmaker[Session],
) -> Generator[Session, None, None]:
    """Provide a SQLAlchemy session sharing test_engine with TestClient."""
    session = db_session_factory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(
    db_session_factory: sessionmaker[Session],
) -> Generator[TestClient, None, None]:
    """Provide a TestClient wired to the isolated test database."""

    def _override_get_db() -> Generator[Session, None, None]:
        db = db_session_factory()
        try:
            yield db
        finally:
            db.close()

    previous_override = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = _override_get_db
    try:
        yield TestClient(app)
    finally:
        if previous_override is None:
            app.dependency_overrides.pop(get_db, None)
        else:
            app.dependency_overrides[get_db] = previous_override


def _create_category(
    db_session: Session,
    *,
    name: str,
    slug: str,
    is_active: bool = True,
) -> Category:
    category = Category(name=name, slug=slug, is_active=is_active)
    db_session.add(category)
    db_session.commit()
    db_session.refresh(category)
    return category


def _create_warehouse(
    db_session: Session,
    *,
    name: str = "Bengaluru Central",
    code: str = "BLR-CEN-01",
    is_active: bool = True,
) -> Warehouse:
    warehouse = Warehouse(
        name=name,
        code=code,
        address="100 Feet Road",
        locality="Indiranagar",
        city="Bengaluru",
        state="Karnataka",
        postal_code="560038",
        is_active=is_active,
    )
    db_session.add(warehouse)
    db_session.commit()
    db_session.refresh(warehouse)
    return warehouse


def _create_product(
    db_session: Session,
    *,
    category: Category,
    name: str,
    slug: str,
    sku: str,
    description: str | None = None,
    daily_rental_price: Decimal = Decimal("500.00"),
    security_deposit: Decimal = Decimal("2000.00"),
    is_active: bool = True,
    is_featured: bool = False,
) -> Product:
    product = Product(
        category_id=category.id,
        name=name,
        slug=slug,
        sku=sku,
        description=description,
        daily_rental_price=daily_rental_price,
        security_deposit=security_deposit,
        is_active=is_active,
        is_featured=is_featured,
    )
    db_session.add(product)
    db_session.commit()
    db_session.refresh(product)
    return product


def _set_stock(
    db_session: Session,
    *,
    product: Product,
    warehouse: Warehouse,
    total_quantity: int,
    reserved_quantity: int = 0,
) -> Inventory:
    inventory = Inventory(
        product_id=product.id,
        warehouse_id=warehouse.id,
        total_quantity=total_quantity,
        reserved_quantity=reserved_quantity,
    )
    db_session.add(inventory)
    db_session.commit()
    db_session.refresh(inventory)
    return inventory


def test_recommendations_similar_mode_default_and_response_structure(
    client: TestClient,
    db_session: Session,
) -> None:
    gadgets = _create_category(db_session, name="Gadgets", slug="gadgets")
    accessories = _create_category(db_session, name="Accessories", slug="accessories")
    warehouse = _create_warehouse(db_session)

    source = _create_product(
        db_session,
        category=gadgets,
        name="Sony Alpha Mirrorless Camera",
        slug="sony-alpha-mirrorless-camera",
        sku="SECRET-SKU-SRC-1",
        description="Full frame 4K mirrorless camera kit for Bengaluru events.",
        daily_rental_price=Decimal("800.00"),
        security_deposit=Decimal("4000.00"),
        is_featured=True,
    )
    close_same_cat = _create_product(
        db_session,
        category=gadgets,
        name="Canon Mirrorless Camera",
        slug="canon-mirrorless-camera",
        sku="SECRET-SKU-SIM-1",
        description="Full frame 4K mirrorless camera kit for shoots.",
        daily_rental_price=Decimal("850"),
        security_deposit=Decimal("3500.5"),
    )
    far_same_cat = _create_product(
        db_session,
        category=gadgets,
        name="Studio Condenser Microphone",
        slug="studio-condenser-microphone",
        sku="SECRET-SKU-SIM-2",
        description="XLR microphone for podcasting.",
        daily_rental_price=Decimal("300.00"),
    )
    cross_cat = _create_product(
        db_session,
        category=accessories,
        name="Mirrorless Camera Carry Bag",
        slug="mirrorless-camera-carry-bag",
        sku="SECRET-SKU-ACC-1",
        description="Full frame 4K mirrorless camera kit travel bag.",
        daily_rental_price=Decimal("150.00"),
    )

    db_session.add_all(
        [
            ProductImage(
                product=close_same_cat,
                image_url="https://cdn.example.com/canon-front.jpg",
                alt_text="Front",
                display_order=0,
                is_primary=True,
            ),
            ProductAttribute(product=close_same_cat, name="Sensor", value="Full Frame"),
        ]
    )
    db_session.commit()

    for prod, qty in (
        (source, 2),
        (close_same_cat, 4),
        (far_same_cat, 3),
        (cross_cat, 5),
    ):
        _set_stock(db_session, product=prod, warehouse=warehouse, total_quantity=qty)

    response = client.get(f"{PRODUCTS_PREFIX}/{source.id}/recommendations")

    assert response.status_code == 200
    data = response.json()
    assert set(data.keys()) == {"source_product_id", "mode", "limit", "total", "items"}
    assert data["source_product_id"] == source.id
    assert data["mode"] == "similar"
    assert data["limit"] == 8
    assert data["total"] == 1

    item = data["items"][0]
    assert set(item.keys()) == {"product", "similarity_score", "mode", "reasons"}
    assert item["mode"] == "similar"
    assert 0.0 < item["similarity_score"] <= 1.0
    assert "Same category" in item["reasons"]
    assert "Similar product metadata" in item["reasons"]

    product_payload = item["product"]
    assert set(product_payload.keys()) == EXPECTED_RECOMMENDATION_PRODUCT_FIELDS
    assert product_payload["id"] == close_same_cat.id
    assert product_payload["name"] == "Canon Mirrorless Camera"
    assert product_payload["slug"] == "canon-mirrorless-camera"
    assert product_payload["daily_rental_price"] == "850.00"
    assert product_payload["security_deposit"] == "3500.50"
    assert product_payload["category_name"] == "Gadgets"
    assert product_payload["category_slug"] == "gadgets"
    assert product_payload["available_quantity"] == 4
    assert product_payload["images"] == [
        {
            "image_url": "https://cdn.example.com/canon-front.jpg",
            "alt_text": "Front",
            "display_order": 0,
            "is_primary": True,
        }
    ]
    assert product_payload["attributes"] == [{"name": "sensor", "value": "Full Frame"}]
    assert "SECRET-SKU" not in response.text


def test_recommendations_related_and_alternative_modes(
    client: TestClient,
    db_session: Session,
) -> None:
    gadgets = _create_category(db_session, name="Gadgets", slug="gadgets")
    accessories = _create_category(db_session, name="Accessories", slug="accessories")
    warehouse = _create_warehouse(db_session)

    source = _create_product(
        db_session,
        category=gadgets,
        name="18V Cordless Drill",
        slug="18v-cordless-drill",
        sku="GAD-DRL-01",
        description="Portable 18V lithium battery powered drill with carry case.",
        daily_rental_price=Decimal("400.00"),
    )
    same_cat_close_price = _create_product(
        db_session,
        category=gadgets,
        name="18V Hammer Drill",
        slug="18v-hammer-drill",
        sku="GAD-DRL-02",
        description="Portable 18V lithium battery drill.",
        daily_rental_price=Decimal("420.00"),
    )
    same_cat_far_price_higher_sim = _create_product(
        db_session,
        category=gadgets,
        name="18V Cordless Drill Pro",
        slug="18v-cordless-drill-pro",
        sku="GAD-DRL-03",
        description="Portable 18V lithium battery powered drill with carry case.",
        daily_rental_price=Decimal("700.00"),
    )
    cross_cat_related = _create_product(
        db_session,
        category=accessories,
        name="18V Cordless Floodlight",
        slug="18v-cordless-floodlight",
        sku="ACC-FLD-01",
        description="Portable 18V lithium battery powered LED floodlight with carry case.",
        daily_rental_price=Decimal("180.00"),
    )

    for prod in (
        source,
        same_cat_close_price,
        same_cat_far_price_higher_sim,
        cross_cat_related,
    ):
        _set_stock(db_session, product=prod, warehouse=warehouse, total_quantity=3)

    related_res = client.get(
        f"{PRODUCTS_PREFIX}/{source.id}/recommendations",
        params={"mode": "related"},
    )
    assert related_res.status_code == 200
    related_data = related_res.json()
    assert related_data["mode"] == "related"
    related_ids = [item["product"]["id"] for item in related_data["items"]]
    assert cross_cat_related.id in related_ids
    cross_item = next(
        item for item in related_data["items"] if item["product"]["id"] == cross_cat_related.id
    )
    assert "Different category with shared product metadata" in cross_item["reasons"]

    alt_res = client.get(
        f"{PRODUCTS_PREFIX}/{source.id}/recommendations",
        params={"mode": "alternative"},
    )
    assert alt_res.status_code == 200
    alt_data = alt_res.json()
    assert alt_data["mode"] == "alternative"
    assert [item["product"]["id"] for item in alt_data["items"]] == [
        same_cat_close_price.id,
        same_cat_far_price_higher_sim.id,
    ]
    assert "Daily price difference: 5.0%" in alt_data["items"][0]["reasons"]
    assert "Currently available" in alt_data["items"][0]["reasons"]


def test_recommendations_exclude_inactive_and_unavailable_products(
    client: TestClient,
    db_session: Session,
) -> None:
    costumes = _create_category(db_session, name="Costumes", slug="costumes", is_active=True)
    inactive_cat = _create_category(db_session, name="Archived", slug="archived", is_active=False)
    active_wh = _create_warehouse(db_session, name="Main Hub", code="BLR-MAIN", is_active=True)
    inactive_wh = _create_warehouse(db_session, name="Closed Hub", code="BLR-OLD", is_active=False)

    source = _create_product(
        db_session,
        category=costumes,
        name="Royal Silk Sherwani",
        slug="royal-silk-sherwani",
        sku="COS-SHW-01",
        description="Embroidered wedding sherwani.",
    )
    valid_candidate = _create_product(
        db_session,
        category=costumes,
        name="Classic Silk Sherwani",
        slug="classic-silk-sherwani",
        sku="COS-SHW-02",
        description="Embroidered wedding sherwani.",
    )
    inactive_product = _create_product(
        db_session,
        category=costumes,
        name="Retired Silk Sherwani",
        slug="retired-silk-sherwani",
        sku="COS-SHW-03",
        description="Embroidered wedding sherwani.",
        is_active=False,
    )
    inactive_cat_product = _create_product(
        db_session,
        category=inactive_cat,
        name="Hidden Silk Sherwani",
        slug="hidden-silk-sherwani",
        sku="COS-SHW-04",
        description="Embroidered wedding sherwani.",
        is_active=True,
    )
    zero_stock = _create_product(
        db_session,
        category=costumes,
        name="Out Of Stock Sherwani",
        slug="out-of-stock-sherwani",
        sku="COS-SHW-05",
        description="Embroidered wedding sherwani.",
    )
    fully_reserved = _create_product(
        db_session,
        category=costumes,
        name="Reserved Sherwani",
        slug="reserved-sherwani",
        sku="COS-SHW-06",
        description="Embroidered wedding sherwani.",
    )
    inactive_wh_only = _create_product(
        db_session,
        category=costumes,
        name="Closed Depot Sherwani",
        slug="closed-depot-sherwani",
        sku="COS-SHW-07",
        description="Embroidered wedding sherwani.",
    )

    # Source has 0 stock, yet still receives available recommendations.
    _set_stock(db_session, product=valid_candidate, warehouse=active_wh, total_quantity=5, reserved_quantity=2)
    _set_stock(db_session, product=inactive_product, warehouse=active_wh, total_quantity=5, reserved_quantity=0)
    _set_stock(db_session, product=inactive_cat_product, warehouse=active_wh, total_quantity=5, reserved_quantity=0)
    _set_stock(db_session, product=fully_reserved, warehouse=active_wh, total_quantity=3, reserved_quantity=3)
    _set_stock(db_session, product=inactive_wh_only, warehouse=inactive_wh, total_quantity=10, reserved_quantity=0)
    assert zero_stock.id != valid_candidate.id

    for mode in ("similar", "related", "alternative"):
        res = client.get(
            f"{PRODUCTS_PREFIX}/{source.id}/recommendations",
            params={"mode": mode},
        )
        assert res.status_code == 200
        ids = [item["product"]["id"] for item in res.json()["items"]]
        assert ids == [valid_candidate.id]


def test_recommendations_respects_limit_and_handles_more_than_twenty_products(
    client: TestClient,
    db_session: Session,
) -> None:
    books = _create_category(db_session, name="Books", slug="books")
    warehouse = _create_warehouse(db_session)

    # Create 22 active products starting with AAA that do not match the source text,
    # ensuring list_active_products retrieves beyond CatalogueService.MAX_LIMIT (20).
    for idx in range(22):
        filler = _create_product(
            db_session,
            category=books,
            name=f"AAA Unrelated Novel {idx:02d}",
            slug=f"aaa-unrelated-novel-{idx:02d}",
            sku=f"BK-FIL-{idx:02d}",
            description="Historical fiction paperback.",
        )
        _set_stock(db_session, product=filler, warehouse=warehouse, total_quantity=2)

    source = _create_product(
        db_session,
        category=books,
        name="Zebra Quantum Computing Textbook",
        slug="zebra-quantum-computing-textbook",
        sku="BK-QC-01",
        description="Linear algebra and quantum circuits guide.",
    )
    match_1 = _create_product(
        db_session,
        category=books,
        name="Zebra Quantum Circuits Handbook",
        slug="zebra-quantum-circuits-handbook",
        sku="BK-QC-02",
        description="Linear algebra and quantum computing guide.",
    )
    match_2 = _create_product(
        db_session,
        category=books,
        name="Zebra Quantum Algorithms Manual",
        slug="zebra-quantum-algorithms-manual",
        sku="BK-QC-03",
        description="Quantum computing reference.",
    )
    for prod in (source, match_1, match_2):
        _set_stock(db_session, product=prod, warehouse=warehouse, total_quantity=4)

    res = client.get(
        f"{PRODUCTS_PREFIX}/{source.id}/recommendations",
        params={"mode": "similar", "limit": 1},
    )

    assert res.status_code == 200
    payload = res.json()
    assert payload["limit"] == 1
    assert payload["total"] == 1
    assert [item["product"]["id"] for item in payload["items"]] == [match_1.id]


def test_recommendations_empty_results(
    client: TestClient,
    db_session: Session,
) -> None:
    jewellery = _create_category(db_session, name="Jewellery", slug="jewellery")
    warehouse = _create_warehouse(db_session)

    source = _create_product(
        db_session,
        category=jewellery,
        name="Kundan Bridal Necklace",
        slug="kundan-bridal-necklace",
        sku="JWL-KND-01",
        description="Gold plated wedding choker.",
    )
    _set_stock(db_session, product=source, warehouse=warehouse, total_quantity=2)

    for mode in ("similar", "related", "alternative"):
        res = client.get(
            f"{PRODUCTS_PREFIX}/{source.id}/recommendations",
            params={"mode": mode},
        )
        assert res.status_code == 200
        assert res.json() == {
            "source_product_id": source.id,
            "mode": mode,
            "limit": 8,
            "total": 0,
            "items": [],
        }


def test_recommendations_missing_or_inactive_source_returns_404(
    client: TestClient,
    db_session: Session,
) -> None:
    active_cat = _create_category(db_session, name="Gadgets", slug="gadgets", is_active=True)
    inactive_cat = _create_category(db_session, name="Legacy", slug="legacy", is_active=False)

    inactive_prod = _create_product(
        db_session,
        category=active_cat,
        name="Inactive Camera",
        slug="inactive-camera",
        sku="GAD-INACT-1",
        is_active=False,
    )
    inactive_cat_prod = _create_product(
        db_session,
        category=inactive_cat,
        name="Hidden Camera",
        slug="hidden-camera",
        sku="LEG-HID-1",
        is_active=True,
    )

    missing_uuid = "00000000-0000-4000-8000-000000000999"
    for target_id in (missing_uuid, inactive_prod.id, inactive_cat_prod.id):
        res = client.get(f"{PRODUCTS_PREFIX}/{target_id}/recommendations")
        assert res.status_code == 404
        assert res.json()["detail"] == "Product not found."


@pytest.mark.parametrize(
    "bad_uuid",
    [
        "not-a-uuid",
        "00000000-0000-4000-8000-00000000000A",
        "00000000000040008000000000000001",
    ],
)
def test_recommendations_invalid_uuid_returns_422(
    client: TestClient,
    bad_uuid: str,
) -> None:
    res = client.get(f"{PRODUCTS_PREFIX}/{bad_uuid}/recommendations")
    assert res.status_code == 422


@pytest.mark.parametrize(
    "params",
    [
        {"mode": "invalid"},
        {"mode": "SIMILAR"},
        {"limit": 0},
        {"limit": -1},
        {"limit": 21},
        {"limit": "not-an-int"},
    ],
)
def test_recommendations_invalid_mode_and_limit_return_422(
    client: TestClient,
    params: dict[str, object],
) -> None:
    valid_uuid = "00000000-0000-4000-8000-000000000001"
    res = client.get(
        f"{PRODUCTS_PREFIX}/{valid_uuid}/recommendations",
        params=params,
    )
    assert res.status_code == 422