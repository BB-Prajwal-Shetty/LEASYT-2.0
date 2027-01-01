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
from app.models.product import Product, ProductAttribute, ProductImage

PRODUCTS_PREFIX = "/api/v1/products"

EXPECTED_LIST_ENVELOPE_FIELDS = {"items", "total", "skip", "limit"}
EXPECTED_PRODUCT_FIELDS = {
    "id",
    "name",
    "slug",
    "description",
    "daily_rental_price",
    "security_deposit",
    "is_featured",
    "category",
    "images",
    "attributes",
}
EXPECTED_CATEGORY_FIELDS = {"id", "name", "slug"}
EXPECTED_IMAGE_FIELDS = {"id", "image_url", "alt_text", "display_order", "is_primary"}
EXPECTED_ATTRIBUTE_FIELDS = {"id", "name", "value"}


@pytest.fixture()
def test_engine() -> Generator[Engine, None, None]:
    """Create an isolated in-memory SQLite engine with foreign keys enabled per test."""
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
    description: str | None = None,
    image_url: str | None = None,
    display_order: int = 0,
    is_active: bool = True,
) -> Category:
    category = Category(
        name=name,
        slug=slug,
        description=description,
        image_url=image_url,
        display_order=display_order,
        is_active=is_active,
    )
    db_session.add(category)
    db_session.commit()
    db_session.refresh(category)
    return category


def _create_product(
    db_session: Session,
    *,
    category: Category,
    name: str,
    slug: str,
    sku: str,
    description: str | None = None,
    daily_rental_price: Decimal = Decimal("49.00"),
    security_deposit: Decimal = Decimal("500.00"),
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


def _add_image(
    db_session: Session,
    *,
    product: Product,
    image_url: str,
    alt_text: str | None = None,
    display_order: int = 0,
    is_primary: bool = False,
) -> ProductImage:
    image = ProductImage(
        product_id=product.id,
        image_url=image_url,
        alt_text=alt_text,
        display_order=display_order,
        is_primary=is_primary,
    )
    db_session.add(image)
    db_session.commit()
    db_session.refresh(image)
    return image


def _add_attribute(
    db_session: Session,
    *,
    product: Product,
    name: str,
    value: str,
) -> ProductAttribute:
    attribute = ProductAttribute(
        product_id=product.id,
        name=name,
        value=value,
    )
    db_session.add(attribute)
    db_session.commit()
    db_session.refresh(attribute)
    return attribute


def test_list_active_products(client: TestClient, db_session: Session) -> None:
    furniture = _create_category(db_session, name="Furniture", slug="furniture")
    sofa = _create_product(
        db_session,
        category=furniture,
        name="3-Seater Fabric Sofa",
        slug="3-seater-fabric-sofa",
        sku="FUR-SOFA-001",
        description="Comfortable living room sofa",
        daily_rental_price=Decimal("75.00"),
        security_deposit=Decimal("1500.00"),
        is_featured=True,
    )
    desk = _create_product(
        db_session,
        category=furniture,
        name="Compact Study Desk",
        slug="compact-study-desk",
        sku="FUR-DESK-001",
        description="Engineered wood study desk",
        daily_rental_price=Decimal("35.50"),
        security_deposit=Decimal("600.00"),
    )

    response = client.get(PRODUCTS_PREFIX)

    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 2
    assert data["skip"] == 0
    assert data["limit"] == 20
    assert [item["id"] for item in data["items"]] == [sofa.id, desk.id]
    assert data["items"][0]["daily_rental_price"] == "75.00"
    assert data["items"][0]["security_deposit"] == "1500.00"
    assert data["items"][1]["daily_rental_price"] == "35.50"


def test_list_products_excludes_inactive_products(
    client: TestClient,
    db_session: Session,
) -> None:
    appliances = _create_category(db_session, name="Appliances", slug="appliances")
    active = _create_product(
        db_session,
        category=appliances,
        name="Front Load Washing Machine",
        slug="front-load-washing-machine",
        sku="APP-WM-001",
        is_active=True,
    )
    _create_product(
        db_session,
        category=appliances,
        name="Old Microwave Oven",
        slug="old-microwave-oven",
        sku="APP-MW-001",
        is_active=False,
    )

    response = client.get(PRODUCTS_PREFIX)

    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 1
    assert [item["id"] for item in data["items"]] == [active.id]


def test_list_products_excludes_inactive_category_products(
    client: TestClient,
    db_session: Session,
) -> None:
    active_cat = _create_category(db_session, name="Furniture", slug="furniture", is_active=True)
    inactive_cat = _create_category(db_session, name="Archived", slug="archived", is_active=False)

    visible = _create_product(
        db_session,
        category=active_cat,
        name="Queen Bed Frame",
        slug="queen-bed-frame",
        sku="FUR-BED-001",
        is_active=True,
    )
    _create_product(
        db_session,
        category=inactive_cat,
        name="Retired Dining Table",
        slug="retired-dining-table",
        sku="ARC-DT-001",
        is_active=True,
    )

    response = client.get(PRODUCTS_PREFIX)

    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 1
    assert [item["id"] for item in data["items"]] == [visible.id]


def test_list_products_filter_by_category_slug(
    client: TestClient,
    db_session: Session,
) -> None:
    furniture = _create_category(db_session, name="Furniture", slug="furniture")
    appliances = _create_category(db_session, name="Appliances", slug="appliances")

    _create_product(
        db_session,
        category=furniture,
        name="Ergonomic Mesh Chair",
        slug="ergonomic-mesh-chair",
        sku="FUR-CHR-001",
    )
    fridge = _create_product(
        db_session,
        category=appliances,
        name="Single Door Fridge 190L",
        slug="single-door-fridge-190l",
        sku="APP-FR-001",
    )

    response = client.get(PRODUCTS_PREFIX, params={"category_slug": "appliances"})

    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 1
    assert [item["id"] for item in data["items"]] == [fridge.id]


def test_list_products_search_name(
    client: TestClient,
    db_session: Session,
) -> None:
    electronics = _create_category(db_session, name="Electronics", slug="electronics")
    monitor = _create_product(
        db_session,
        category=electronics,
        name="27-Inch IPS Monitor",
        slug="27-inch-ips-monitor",
        sku="ELC-MON-001",
        description="Crisp display for remote work",
    )
    _create_product(
        db_session,
        category=electronics,
        name="Bluetooth Soundbar",
        slug="bluetooth-soundbar",
        sku="ELC-SND-001",
        description="Living room audio system",
    )

    response = client.get(PRODUCTS_PREFIX, params={"search": "monitor"})

    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 1
    assert [item["id"] for item in data["items"]] == [monitor.id]


def test_list_products_search_description(
    client: TestClient,
    db_session: Session,
) -> None:
    appliances = _create_category(db_session, name="Appliances", slug="appliances")
    purifier = _create_product(
        db_session,
        category=appliances,
        name="Breeze Air Unit",
        slug="breeze-air-unit",
        sku="APP-AP-001",
        description="HEPA filtration ideal for Bengaluru apartments",
    )
    _create_product(
        db_session,
        category=appliances,
        name="Mini Toaster Oven",
        slug="mini-toaster-oven",
        sku="APP-TO-001",
        description="Compact kitchen oven",
    )

    response = client.get(PRODUCTS_PREFIX, params={"search": "bengaluru"})

    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 1
    assert [item["id"] for item in data["items"]] == [purifier.id]


def test_list_products_search_matches_active_category_only(
    client: TestClient,
    db_session: Session,
) -> None:
    gadgets = _create_category(db_session, name="Gadgets", slug="gadgets", is_active=True)
    archived = _create_category(db_session, name="Archived Books", slug="archived-books", is_active=False)

    camera = _create_product(
        db_session,
        category=gadgets,
        name="Mirrorless Kit",
        slug="mirrorless-kit",
        sku="GAD-CAM-001",
    )
    _create_product(
        db_session,
        category=archived,
        name="Hidden Gadget Book",
        slug="hidden-gadget-book",
        sku="ARC-BK-001",
    )

    response = client.get(PRODUCTS_PREFIX, params={"search": "gadgets"})

    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 1
    assert [item["id"] for item in data["items"]] == [camera.id]


def test_list_products_filter_featured(
    client: TestClient,
    db_session: Session,
) -> None:
    furniture = _create_category(db_session, name="Furniture", slug="furniture")
    featured_product = _create_product(
        db_session,
        category=furniture,
        name="Teak Accent Armchair",
        slug="teak-accent-armchair",
        sku="FUR-ARM-001",
        is_featured=True,
    )
    regular_product = _create_product(
        db_session,
        category=furniture,
        name="Wooden Bookshelf",
        slug="wooden-bookshelf",
        sku="FUR-BKS-001",
        is_featured=False,
    )

    featured_res = client.get(PRODUCTS_PREFIX, params={"featured": "true"})
    assert featured_res.status_code == 200
    featured_data = featured_res.json()
    assert featured_data["total"] == 1
    assert [item["id"] for item in featured_data["items"]] == [featured_product.id]

    non_featured_res = client.get(PRODUCTS_PREFIX, params={"featured": "false"})
    assert non_featured_res.status_code == 200
    non_featured_data = non_featured_res.json()
    assert non_featured_data["total"] == 1
    assert [item["id"] for item in non_featured_data["items"]] == [regular_product.id]


def test_list_products_pagination_and_total_count(
    client: TestClient,
    db_session: Session,
) -> None:
    furniture = _create_category(db_session, name="Furniture", slug="furniture")
    names = ["Alpha Desk", "Bravo Chair", "Charlie Sofa", "Delta Bed", "Echo Table"]
    for idx, name in enumerate(names):
        _create_product(
            db_session,
            category=furniture,
            name=name,
            slug=name.lower().replace(" ", "-"),
            sku=f"FUR-PG-{idx:03d}",
        )

    page = client.get(PRODUCTS_PREFIX, params={"skip": 1, "limit": 2})
    assert page.status_code == 200
    page_data = page.json()
    assert page_data["total"] == 5
    assert page_data["skip"] == 1
    assert page_data["limit"] == 2
    assert [item["name"] for item in page_data["items"]] == ["Bravo Chair", "Charlie Sofa"]

    beyond = client.get(PRODUCTS_PREFIX, params={"skip": 10, "limit": 2})
    assert beyond.status_code == 200
    beyond_data = beyond.json()
    assert beyond_data["total"] == 5
    assert beyond_data["items"] == []


def test_list_products_alphabetical_ordering(
    client: TestClient,
    db_session: Session,
) -> None:
    furniture = _create_category(db_session, name="Furniture", slug="furniture")
    for idx, name in enumerate(["Zen Wardrobe", "Atlas Desk", "Modern Coffee Table"]):
        _create_product(
            db_session,
            category=furniture,
            name=name,
            slug=name.lower().replace(" ", "-"),
            sku=f"FUR-ORD-{idx:03d}",
        )

    response = client.get(PRODUCTS_PREFIX)

    assert response.status_code == 200
    assert [item["name"] for item in response.json()["items"]] == [
        "Atlas Desk",
        "Modern Coffee Table",
        "Zen Wardrobe",
    ]


def test_get_product_detail_success(
    client: TestClient,
    db_session: Session,
) -> None:
    appliances = _create_category(db_session, name="Appliances", slug="appliances")
    product = _create_product(
        db_session,
        category=appliances,
        name="Split AC 1.5 Ton",
        slug="split-ac-1-5-ton",
        sku="APP-AC-001",
        description="Energy-efficient inverter air conditioner",
        daily_rental_price=Decimal("120"),
        security_deposit=Decimal("2500.5"),
        is_featured=True,
    )

    response = client.get(f"{PRODUCTS_PREFIX}/split-ac-1-5-ton")

    assert response.status_code == 200
    data = response.json()
    assert data["id"] == product.id
    assert data["name"] == "Split AC 1.5 Ton"
    assert data["slug"] == "split-ac-1-5-ton"
    assert data["description"] == "Energy-efficient inverter air conditioner"
    assert data["daily_rental_price"] == "120.00"
    assert data["security_deposit"] == "2500.50"
    assert data["is_featured"] is True


def test_get_missing_product_returns_404(client: TestClient) -> None:
    response = client.get(f"{PRODUCTS_PREFIX}/does-not-exist")

    assert response.status_code == 404
    assert response.json()["detail"] == "Product not found."


def test_get_inactive_product_returns_404(
    client: TestClient,
    db_session: Session,
) -> None:
    furniture = _create_category(db_session, name="Furniture", slug="furniture")
    _create_product(
        db_session,
        category=furniture,
        name="Discontinued Recliner",
        slug="discontinued-recliner",
        sku="FUR-REC-001",
        is_active=False,
    )

    response = client.get(f"{PRODUCTS_PREFIX}/discontinued-recliner")

    assert response.status_code == 404
    assert response.json()["detail"] == "Product not found."


def test_get_product_with_inactive_category_returns_404(
    client: TestClient,
    db_session: Session,
) -> None:
    inactive_cat = _create_category(
        db_session,
        name="Legacy Category",
        slug="legacy-category",
        is_active=False,
    )
    _create_product(
        db_session,
        category=inactive_cat,
        name="Legacy Lamp",
        slug="legacy-lamp",
        sku="LEG-LMP-001",
        is_active=True,
    )

    response = client.get(f"{PRODUCTS_PREFIX}/legacy-lamp")

    assert response.status_code == 404
    assert response.json()["detail"] == "Product not found."


def test_product_images_returned_in_display_order(
    client: TestClient,
    db_session: Session,
) -> None:
    furniture = _create_category(db_session, name="Furniture", slug="furniture")
    product = _create_product(
        db_session,
        category=furniture,
        name="King Size Bed",
        slug="king-size-bed",
        sku="FUR-KING-001",
    )
    img_last = _add_image(
        db_session,
        product=product,
        image_url="https://example.com/bed-2.jpg",
        alt_text="Side angle",
        display_order=2,
        is_primary=False,
    )
    img_first = _add_image(
        db_session,
        product=product,
        image_url="https://example.com/bed-0.jpg",
        alt_text="Front view",
        display_order=0,
        is_primary=True,
    )
    img_middle = _add_image(
        db_session,
        product=product,
        image_url="https://example.com/bed-1.jpg",
        alt_text="Detail view",
        display_order=1,
        is_primary=False,
    )

    response = client.get(f"{PRODUCTS_PREFIX}/king-size-bed")

    assert response.status_code == 200
    images = response.json()["images"]
    assert [img["id"] for img in images] == [img_first.id, img_middle.id, img_last.id]
    assert [img["display_order"] for img in images] == [0, 1, 2]
    assert images[0]["is_primary"] is True
    assert images[0]["alt_text"] == "Front view"


def test_product_attributes_and_nested_category(
    client: TestClient,
    db_session: Session,
) -> None:
    workstation = _create_category(
        db_session,
        name="Workstation",
        slug="workstation",
        description="WFH desks and chairs",
        image_url="https://example.com/workstation.jpg",
        display_order=1,
    )
    product = _create_product(
        db_session,
        category=workstation,
        name="Height Adjustable Desk",
        slug="height-adjustable-desk",
        sku="WKS-DESK-001",
    )
    attr_color = _add_attribute(db_session, product=product, name="Color", value="Walnut")
    attr_width = _add_attribute(db_session, product=product, name="Width", value="140 cm")

    response = client.get(f"{PRODUCTS_PREFIX}/height-adjustable-desk")

    assert response.status_code == 200
    data = response.json()
    assert data["category"] == {
        "id": workstation.id,
        "name": "Workstation",
        "slug": "workstation",
    }
    attrs_by_id = {attr["id"]: attr for attr in data["attributes"]}
    assert attrs_by_id == {
        attr_color.id: {"id": attr_color.id, "name": "color", "value": "Walnut"},
        attr_width.id: {"id": attr_width.id, "name": "width", "value": "140 cm"},
    }


def test_product_responses_expose_only_approved_public_fields(
    client: TestClient,
    db_session: Session,
) -> None:
    furniture = _create_category(db_session, name="Furniture", slug="furniture")
    product = _create_product(
        db_session,
        category=furniture,
        name="L-Shaped Corner Sofa",
        slug="l-shaped-corner-sofa",
        sku="SECRET-INTERNAL-SKU-999",
    )
    _add_image(
        db_session,
        product=product,
        image_url="https://example.com/sofa.jpg",
        alt_text="Corner sofa",
        display_order=0,
        is_primary=True,
    )
    _add_attribute(db_session, product=product, name="Material", value="Linen")

    list_response = client.get(PRODUCTS_PREFIX)
    assert list_response.status_code == 200
    list_data = list_response.json()
    assert set(list_data.keys()) == EXPECTED_LIST_ENVELOPE_FIELDS
    assert len(list_data["items"]) == 1
    assert set(list_data["items"][0].keys()) == EXPECTED_PRODUCT_FIELDS
    assert set(list_data["items"][0]["category"].keys()) == EXPECTED_CATEGORY_FIELDS
    assert set(list_data["items"][0]["images"][0].keys()) == EXPECTED_IMAGE_FIELDS
    assert set(list_data["items"][0]["attributes"][0].keys()) == EXPECTED_ATTRIBUTE_FIELDS
    assert "SECRET-INTERNAL-SKU-999" not in list_response.text

    detail_response = client.get(f"{PRODUCTS_PREFIX}/l-shaped-corner-sofa")
    assert detail_response.status_code == 200
    detail_data = detail_response.json()
    assert set(detail_data.keys()) == EXPECTED_PRODUCT_FIELDS
    assert set(detail_data["category"].keys()) == EXPECTED_CATEGORY_FIELDS
    assert set(detail_data["images"][0].keys()) == EXPECTED_IMAGE_FIELDS
    assert set(detail_data["attributes"][0].keys()) == EXPECTED_ATTRIBUTE_FIELDS
    assert "SECRET-INTERNAL-SKU-999" not in detail_response.text


@pytest.mark.parametrize(
    "params",
    [
        {"skip": -1},
        {"limit": 0},
        {"limit": -5},
        {"limit": 101},
    ],
)
def test_list_products_rejects_invalid_pagination(
    client: TestClient,
    params: dict[str, int],
) -> None:
    response = client.get(PRODUCTS_PREFIX, params=params)

    assert response.status_code == 422