from collections.abc import Generator
from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.core import security
from app.database.base import Base
from app.database.connection import get_db
from app.main import app
from app.models import (
    Category,
    DeliverySettings,
    Inventory,
    PaymentMethod,
    Product,
    ProductAttribute,
    ProductImage,
    RentalSettings,
    User,
    UserAddress,
    Warehouse,
)
from app.models.admin import AdminRole, AdminUser

ADMIN_PRODUCTS_PREFIX = "/api/v1/admin/products"
PUBLIC_PRODUCTS_PREFIX = "/api/v1/products"
TEST_JWT_SECRET = "test-only-jwt-secret-key-for-leasyt-admin-auth-32bytes"
TEST_JWT_ALGORITHM = "HS256"
TEST_ACCESS_TOKEN_EXPIRE_MINUTES = 30
DEFAULT_ADMIN_PASSWORD = "AdminStrongPassword123!"
DEFAULT_CUSTOMER_PASSWORD = "CustomerStrongPassword123!"
DEFAULT_PAYMENT_METHOD = next(iter(PaymentMethod))


@pytest.fixture(autouse=True)
def override_jwt_settings(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    settings = SimpleNamespace(
        JWT_SECRET_KEY=TEST_JWT_SECRET,
        JWT_ALGORITHM=TEST_JWT_ALGORITHM,
        ACCESS_TOKEN_EXPIRE_MINUTES=TEST_ACCESS_TOKEN_EXPIRE_MINUTES,
    )
    monkeypatch.setattr(security, "get_settings", lambda: settings)
    return settings


@pytest.fixture()
def db_session_factory() -> Generator[sessionmaker[Session], None, None]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    try:
        yield session_factory
    finally:
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def db_session(
    db_session_factory: sessionmaker[Session],
) -> Generator[Session, None, None]:
    session = db_session_factory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(
    db_session_factory: sessionmaker[Session],
) -> Generator[TestClient, None, None]:
    def override_get_db() -> Generator[Session, None, None]:
        session = db_session_factory()
        try:
            yield session
        finally:
            session.close()

    previous_get_db = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        if previous_get_db is not None:
            app.dependency_overrides[get_db] = previous_get_db
        else:
            app.dependency_overrides.pop(get_db, None)


def _create_role(
    db_session: Session,
    name: str,
    description: str | None = None,
) -> AdminRole:
    role = db_session.scalar(select(AdminRole).where(AdminRole.name == name))
    if role is not None:
        return role
    role = AdminRole(name=name, description=description)
    db_session.add(role)
    db_session.commit()
    db_session.refresh(role)
    return role


def _create_admin(
    db_session: Session,
    *,
    full_name: str = "Priya Nair",
    email: str = "priya.nair@leasyt.example",
    password: str = DEFAULT_ADMIN_PASSWORD,
    is_active: bool = True,
    role_names: list[str] | None = None,
) -> AdminUser:
    roles = [_create_role(db_session, name) for name in (role_names or [])]
    admin = AdminUser(
        full_name=full_name,
        email=email,
        password_hash=security.hash_password(password),
        is_active=is_active,
        roles=roles,
    )
    db_session.add(admin)
    db_session.commit()
    db_session.refresh(admin)
    return admin


def _login_admin(
    client: TestClient,
    *,
    email: str,
    password: str = DEFAULT_ADMIN_PASSWORD,
):
    return client.post(
        "/api/v1/admin/auth/login",
        json={"email": email, "password": password},
    )


def _auth_headers_for_role(
    client: TestClient,
    db_session: Session,
    *,
    email: str,
    role_names: list[str],
) -> dict[str, str]:
    _create_admin(db_session, email=email, role_names=role_names)
    login_response = _login_admin(client, email=email)
    assert login_response.status_code == 200
    token = login_response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _register_and_login_customer(
    client: TestClient,
    *,
    full_name: str = "Aarav Sharma",
    email: str = "aarav.sharma@leasyt.example",
    password: str = DEFAULT_CUSTOMER_PASSWORD,
) -> dict[str, str]:
    register_response = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": full_name,
            "email": email,
            "password": password,
        },
    )
    assert register_response.status_code in (200, 201)

    login_response = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert login_response.status_code == 200
    token = login_response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _create_category(
    db_session: Session,
    *,
    name: str = "Cameras",
    slug: str = "cameras",
    is_active: bool = True,
) -> Category:
    category = Category(name=name, slug=slug, is_active=is_active)
    db_session.add(category)
    db_session.commit()
    db_session.refresh(category)
    return category


def _create_product(
    db_session: Session,
    *,
    category_id: str,
    name: str = "Sony A7 IV",
    slug: str = "sony-a7-iv",
    sku: str = "CAM-SONY-A7IV",
    description: str | None = "Full-frame mirrorless camera",
    daily_rental_price: Decimal = Decimal("499.00"),
    security_deposit: Decimal = Decimal("2000.00"),
    is_active: bool = True,
    is_featured: bool = False,
) -> Product:
    product = Product(
        category_id=category_id,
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
    product_id: str,
    image_url: str,
    alt_text: str | None = None,
    display_order: int = 0,
    is_primary: bool = False,
) -> ProductImage:
    image = ProductImage(
        product_id=product_id,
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
    product_id: str,
    name: str,
    value: str,
) -> ProductAttribute:
    attr = ProductAttribute(product_id=product_id, name=name, value=value)
    db_session.add(attr)
    db_session.commit()
    db_session.refresh(attr)
    return attr


def _create_warehouse(
    db_session: Session,
    *,
    name: str = "Bengaluru Central",
    code: str = "BLR-CEN",
    is_active: bool = True,
) -> Warehouse:
    warehouse = Warehouse(
        name=name,
        code=code,
        address="12 Industrial Layout",
        locality="Koramangala",
        city="Bengaluru",
        state="Karnataka",
        postal_code="560034",
        is_active=is_active,
    )
    db_session.add(warehouse)
    db_session.commit()
    db_session.refresh(warehouse)
    return warehouse


def _create_inventory(
    db_session: Session,
    *,
    product_id: str,
    warehouse_id: str,
    total_quantity: int = 10,
    reserved_quantity: int = 2,
) -> Inventory:
    inventory = Inventory(
        product_id=product_id,
        warehouse_id=warehouse_id,
        total_quantity=total_quantity,
        reserved_quantity=reserved_quantity,
    )
    db_session.add(inventory)
    db_session.commit()
    db_session.refresh(inventory)
    return inventory


def _create_user_address(db_session: Session, *, user_id: str) -> UserAddress:
    address = UserAddress(
        user_id=user_id,
        full_name="Aarav Sharma",
        phone="9876543210",
        address_line_1="42 Residency Road",
        address_line_2="Apt 3B",
        locality="Ashok Nagar",
        landmark="Near Metro",
        city="Bengaluru",
        state="Karnataka",
        postal_code="560025",
        is_default=True,
    )
    db_session.add(address)
    db_session.commit()
    db_session.refresh(address)
    return address


# --- RBAC & Authentication Tests ---


def test_admin_products_require_authentication(client: TestClient) -> None:
    assert client.get(ADMIN_PRODUCTS_PREFIX).status_code == 401
    assert client.get(f"{ADMIN_PRODUCTS_PREFIX}/prod-1").status_code == 401
    assert client.post(ADMIN_PRODUCTS_PREFIX, json={}).status_code == 401
    assert client.patch(f"{ADMIN_PRODUCTS_PREFIX}/prod-1", json={}).status_code == 401
    assert (
        client.patch(
            f"{ADMIN_PRODUCTS_PREFIX}/prod-1/status",
            json={"is_active": False},
        ).status_code
        == 401
    )


def test_unrelated_admin_role_forbidden_on_all_endpoints(
    client: TestClient,
    db_session: Session,
) -> None:
    headers = _auth_headers_for_role(
        client,
        db_session,
        email="support@leasyt.example",
        role_names=["support"],
    )

    assert client.get(ADMIN_PRODUCTS_PREFIX, headers=headers).status_code == 403
    assert client.get(f"{ADMIN_PRODUCTS_PREFIX}/prod-1", headers=headers).status_code == 403
    assert client.post(ADMIN_PRODUCTS_PREFIX, json={}, headers=headers).status_code == 403
    assert (
        client.patch(f"{ADMIN_PRODUCTS_PREFIX}/prod-1", json={}, headers=headers).status_code
        == 403
    )
    assert (
        client.patch(
            f"{ADMIN_PRODUCTS_PREFIX}/prod-1/status",
            json={"is_active": False},
            headers=headers,
        ).status_code
        == 403
    )


def test_warehouse_ops_can_read_but_cannot_mutate_products(
    client: TestClient,
    db_session: Session,
) -> None:
    headers = _auth_headers_for_role(
        client,
        db_session,
        email="ops@leasyt.example",
        role_names=["warehouse_ops"],
    )
    category = _create_category(db_session)
    product = _create_product(db_session, category_id=category.id)

    list_res = client.get(ADMIN_PRODUCTS_PREFIX, headers=headers)
    assert list_res.status_code == 200
    assert list_res.json()["total"] == 1

    detail_res = client.get(f"{ADMIN_PRODUCTS_PREFIX}/{product.id}", headers=headers)
    assert detail_res.status_code == 200
    assert detail_res.json()["id"] == product.id

    create_res = client.post(
        ADMIN_PRODUCTS_PREFIX,
        json={
            "category_id": category.id,
            "name": "New Camera",
            "slug": "new-camera",
            "sku": "CAM-NEW-1",
            "daily_rental_price": "100.00",
        },
        headers=headers,
    )
    assert create_res.status_code == 403

    patch_res = client.patch(
        f"{ADMIN_PRODUCTS_PREFIX}/{product.id}",
        json={"name": "Updated Name"},
        headers=headers,
    )
    assert patch_res.status_code == 403

    status_res = client.patch(
        f"{ADMIN_PRODUCTS_PREFIX}/{product.id}/status",
        json={"is_active": False},
        headers=headers,
    )
    assert status_res.status_code == 403


# --- Listing, Filtering, Pagination & Detail Tests ---


def test_list_admin_products_includes_active_and_inactive_ordered(
    client: TestClient,
    db_session: Session,
) -> None:
    headers = _auth_headers_for_role(
        client,
        db_session,
        email="list.super@leasyt.example",
        role_names=["super_admin"],
    )
    category = _create_category(db_session)
    prod_z = _create_product(
        db_session,
        category_id=category.id,
        name="Zebra Tripod",
        slug="zebra-tripod",
        sku="ACC-ZEB-1",
        is_active=False,
    )
    prod_a = _create_product(
        db_session,
        category_id=category.id,
        name="Alpha Lens",
        slug="alpha-lens",
        sku="LNS-ALP-1",
        is_active=True,
    )

    response = client.get(ADMIN_PRODUCTS_PREFIX, headers=headers)

    assert response.status_code == 200
    payload = response.json()
    assert set(payload.keys()) == {"items", "total", "skip", "limit"}
    assert payload["total"] == 2
    assert [item["id"] for item in payload["items"]] == [prod_a.id, prod_z.id]
    assert payload["items"][0]["is_active"] is True
    assert payload["items"][1]["is_active"] is False


def test_list_admin_products_filters(
    client: TestClient,
    db_session: Session,
) -> None:
    headers = _auth_headers_for_role(
        client,
        db_session,
        email="filters.super@leasyt.example",
        role_names=["super_admin"],
    )
    cat_cam = _create_category(db_session, name="Cameras", slug="cameras")
    cat_aud = _create_category(db_session, name="Audio", slug="audio")

    cam_active = _create_product(
        db_session,
        category_id=cat_cam.id,
        name="Sony FX3",
        slug="sony-fx3",
        sku="CAM-FX3-01",
        description="Cinema line camera for Bengaluru shoots",
        is_active=True,
        is_featured=True,
    )
    _create_product(
        db_session,
        category_id=cat_cam.id,
        name="Canon R5",
        slug="canon-r5",
        sku="CAM-R5-01",
        description="Mirrorless camera",
        is_active=False,
        is_featured=False,
    )
    aud_inactive = _create_product(
        db_session,
        category_id=cat_aud.id,
        name="Rode NTG5",
        slug="rode-ntg5",
        sku="AUD-NTG5-99",
        description="Shotgun mic",
        is_active=False,
        is_featured=True,
    )

    res_cat = client.get(
        ADMIN_PRODUCTS_PREFIX,
        params={"category_id": cat_cam.id},
        headers=headers,
    )
    assert res_cat.status_code == 200
    assert res_cat.json()["total"] == 2

    res_active = client.get(
        ADMIN_PRODUCTS_PREFIX,
        params={"is_active": "false"},
        headers=headers,
    )
    assert res_active.status_code == 200
    assert res_active.json()["total"] == 2

    res_featured = client.get(
        ADMIN_PRODUCTS_PREFIX,
        params={"featured": "true", "is_active": "true"},
        headers=headers,
    )
    assert res_featured.status_code == 200
    assert [i["id"] for i in res_featured.json()["items"]] == [cam_active.id]

    res_sku_search = client.get(
        ADMIN_PRODUCTS_PREFIX,
        params={"search": "NTG5-99"},
        headers=headers,
    )
    assert res_sku_search.status_code == 200
    assert [i["id"] for i in res_sku_search.json()["items"]] == [aud_inactive.id]

    res_desc_search = client.get(
        ADMIN_PRODUCTS_PREFIX,
        params={"search": "bengaluru"},
        headers=headers,
    )
    assert res_desc_search.status_code == 200
    assert [i["id"] for i in res_desc_search.json()["items"]] == [cam_active.id]


def test_list_admin_products_pagination_and_validation(
    client: TestClient,
    db_session: Session,
) -> None:
    headers = _auth_headers_for_role(
        client,
        db_session,
        email="page.super@leasyt.example",
        role_names=["super_admin"],
    )
    category = _create_category(db_session)
    created_ids: list[str] = []
    for idx in range(5):
        prod = _create_product(
            db_session,
            category_id=category.id,
            name=f"Product {idx:02d}",
            slug=f"product-{idx:02d}",
            sku=f"SKU-{idx:02d}",
        )
        created_ids.append(prod.id)

    page = client.get(
        ADMIN_PRODUCTS_PREFIX,
        params={"skip": 1, "limit": 2},
        headers=headers,
    )
    assert page.status_code == 200
    payload = page.json()
    assert payload["total"] == 5
    assert payload["skip"] == 1
    assert payload["limit"] == 2
    assert [item["id"] for item in payload["items"]] == created_ids[1:3]

    beyond = client.get(
        ADMIN_PRODUCTS_PREFIX,
        params={"skip": 10, "limit": 2},
        headers=headers,
    )
    assert beyond.status_code == 200
    assert beyond.json()["total"] == 5
    assert beyond.json()["items"] == []

    for bad_params in ({"skip": -1}, {"limit": 0}, {"limit": 101}):
        assert (
            client.get(ADMIN_PRODUCTS_PREFIX, params=bad_params, headers=headers).status_code
            == 422
        )


def test_get_admin_product_detail_includes_inventory_and_relations(
    client: TestClient,
    db_session: Session,
) -> None:
    headers = _auth_headers_for_role(
        client,
        db_session,
        email="detail.super@leasyt.example",
        role_names=["super_admin"],
    )
    category = _create_category(db_session, name="Lighting", slug="lighting")
    product = _create_product(
        db_session,
        category_id=category.id,
        name="Aputure 300d",
        slug="aputure-300d",
        sku="LGT-APU-300D",
        daily_rental_price=Decimal("350"),
        security_deposit=Decimal("1500.5"),
        is_active=False,
        is_featured=True,
    )
    img = _add_image(
        db_session,
        product_id=product.id,
        image_url="https://example.com/300d.jpg",
        alt_text="Front",
        display_order=0,
        is_primary=True,
    )
    attr = _add_attribute(db_session, product_id=product.id, name="Wattage", value="300W")
    warehouse = _create_warehouse(db_session, name="Koramangala Hub", code="BLR-KOR")
    inv = _create_inventory(
        db_session,
        product_id=product.id,
        warehouse_id=warehouse.id,
        total_quantity=9,
        reserved_quantity=3,
    )

    response = client.get(f"{ADMIN_PRODUCTS_PREFIX}/{product.id}", headers=headers)

    assert response.status_code == 200
    data = response.json()
    assert data["id"] == product.id
    assert data["sku"] == "LGT-APU-300D"
    assert data["is_active"] is False
    assert data["is_featured"] is True
    assert data["daily_rental_price"] == "350.00"
    assert data["security_deposit"] == "1500.50"
    assert data["category"] == {"id": category.id, "name": "Lighting", "slug": "lighting"}
    assert data["images"] == [
        {
            "id": img.id,
            "image_url": "https://example.com/300d.jpg",
            "alt_text": "Front",
            "display_order": 0,
            "is_primary": True,
        }
    ]
    assert data["attributes"] == [{"id": attr.id, "name": "wattage", "value": "300W"}]
    assert data["inventory_records"] == [
        {
            "id": inv.id,
            "warehouse": {
                "id": warehouse.id,
                "name": "Koramangala Hub",
                "code": "BLR-KOR",
                "is_active": True,
            },
            "total_quantity": 9,
            "reserved_quantity": 3,
            "available_quantity": 6,
        }
    ]

    assert (
        client.get(f"{ADMIN_PRODUCTS_PREFIX}/nonexistent-id", headers=headers).status_code
        == 404
    )


# --- Product Creation Tests ---


def test_create_admin_product_success_normalizes_fields(
    client: TestClient,
    db_session: Session,
) -> None:
    headers = _auth_headers_for_role(
        client,
        db_session,
        email="create.super@leasyt.example",
        role_names=["super_admin"],
    )
    category = _create_category(db_session)

    response = client.post(
        ADMIN_PRODUCTS_PREFIX,
        json={
            "category_id": category.id,
            "name": "  DJI Ronin RS4  ",
            "slug": "  DJI-Ronin-RS4 ",
            "sku": "  gim-dji-rs4 ",
            "description": "  3-axis gimbal stabilizer  ",
            "daily_rental_price": "450.5",
            "security_deposit": "1200",
            "is_active": True,
            "is_featured": True,
            "images": [
                {
                    "image_url": "https://example.com/rs4-main.jpg",
                    "alt_text": "Main view",
                    "display_order": 0,
                    "is_primary": True,
                }
            ],
            "attributes": [
                {"name": " Payload ", "value": " 3 kg "},
            ],
        },
        headers=headers,
    )

    assert response.status_code == 201
    data = response.json()
    assert data["name"] == "DJI Ronin RS4"
    assert data["slug"] == "dji-ronin-rs4"
    assert data["sku"] == "GIM-DJI-RS4"
    assert data["description"] == "3-axis gimbal stabilizer"
    assert data["daily_rental_price"] == "450.50"
    assert data["security_deposit"] == "1200.00"
    assert data["is_active"] is True
    assert data["is_featured"] is True
    assert len(data["images"]) == 1
    assert data["attributes"][0]["name"] == "payload"
    assert data["attributes"][0]["value"] == "3 kg"
    assert data["inventory_records"] == []


def test_create_admin_product_missing_category_returns_404(
    client: TestClient,
    db_session: Session,
) -> None:
    headers = _auth_headers_for_role(
        client,
        db_session,
        email="create.nocat@leasyt.example",
        role_names=["super_admin"],
    )

    response = client.post(
        ADMIN_PRODUCTS_PREFIX,
        json={
            "category_id": "nonexistent-category-id",
            "name": "Orphan Product",
            "slug": "orphan-product",
            "sku": "ORP-001",
            "daily_rental_price": "100.00",
        },
        headers=headers,
    )

    assert response.status_code == 404


def test_create_admin_product_duplicate_slug_or_sku_returns_409(
    client: TestClient,
    db_session: Session,
) -> None:
    headers = _auth_headers_for_role(
        client,
        db_session,
        email="create.dup@leasyt.example",
        role_names=["super_admin"],
    )
    category = _create_category(db_session)
    _create_product(
        db_session,
        category_id=category.id,
        name="Existing Product",
        slug="existing-slug",
        sku="EXT-001",
    )

    dup_slug_res = client.post(
        ADMIN_PRODUCTS_PREFIX,
        json={
            "category_id": category.id,
            "name": "Another Product",
            "slug": "EXISTING-SLUG",
            "sku": "NEW-001",
            "daily_rental_price": "100.00",
        },
        headers=headers,
    )
    assert dup_slug_res.status_code == 409

    dup_sku_res = client.post(
        ADMIN_PRODUCTS_PREFIX,
        json={
            "category_id": category.id,
            "name": "Another Product",
            "slug": "new-slug",
            "sku": "ext-001",
            "daily_rental_price": "100.00",
        },
        headers=headers,
    )
    assert dup_sku_res.status_code == 409


@pytest.mark.parametrize(
    "bad_fields",
    [
        {"name": "   "},
        {"slug": "   "},
        {"sku": "   "},
        {"category_id": "   "},
        {"daily_rental_price": "-1.00"},
        {"security_deposit": "-5.00"},
        {"id": "custom-id"},
        {"created_at": "2026-01-01T00:00:00Z"},
        {"inventory_records": []},
        {
            "attributes": [
                {"name": "Color", "value": "Black"},
                {"name": "color", "value": "Silver"},
            ]
        },
    ],
)
def test_create_admin_product_validation_errors_return_422(
    client: TestClient,
    db_session: Session,
    bad_fields: dict[str, object],
) -> None:
    headers = _auth_headers_for_role(
        client,
        db_session,
        email=f"create.bad.{abs(hash(str(bad_fields)))}@leasyt.example",
        role_names=["super_admin"],
    )
    category = _create_category(db_session)

    payload: dict[str, object] = {
        "category_id": category.id,
        "name": "Valid Product",
        "slug": "valid-product",
        "sku": "VAL-001",
        "daily_rental_price": "150.00",
    }
    payload.update(bad_fields)

    response = client.post(ADMIN_PRODUCTS_PREFIX, json=payload, headers=headers)

    assert response.status_code == 422


# --- Partial Update Tests ---


def test_update_admin_product_partial_and_preserves_inventory(
    client: TestClient,
    db_session: Session,
) -> None:
    headers = _auth_headers_for_role(
        client,
        db_session,
        email="patch.super@leasyt.example",
        role_names=["super_admin"],
    )
    cat_1 = _create_category(db_session, name="Cameras", slug="cameras")
    cat_2 = _create_category(db_session, name="Cinema", slug="cinema")
    product = _create_product(
        db_session,
        category_id=cat_1.id,
        name="Sony FX3",
        slug="sony-fx3",
        sku="CAM-FX3",
        description="Original description",
        daily_rental_price=Decimal("500.00"),
        security_deposit=Decimal("2000.00"),
    )
    _add_image(db_session, product_id=product.id, image_url="https://example.com/old.jpg")
    _add_attribute(db_session, product_id=product.id, name="mount", value="E-mount")
    warehouse = _create_warehouse(db_session)
    inventory = _create_inventory(
        db_session,
        product_id=product.id,
        warehouse_id=warehouse.id,
        total_quantity=7,
        reserved_quantity=2,
    )

    response = client.patch(
        f"{ADMIN_PRODUCTS_PREFIX}/{product.id}",
        json={
            "category_id": cat_2.id,
            "name": "Sony FX3 Cinema",
            "slug": "sony-fx3",
            "description": None,
            "daily_rental_price": "650.00",
            "is_featured": True,
        },
        headers=headers,
    )

    assert response.status_code == 200
    data = response.json()
    assert data["name"] == "Sony FX3 Cinema"
    assert data["slug"] == "sony-fx3"
    assert data["sku"] == "CAM-FX3"
    assert data["description"] is None
    assert data["daily_rental_price"] == "650.00"
    assert data["security_deposit"] == "2000.00"
    assert data["is_featured"] is True
    assert data["category"]["id"] == cat_2.id
    assert len(data["images"]) == 1
    assert len(data["attributes"]) == 1
    assert data["inventory_records"][0]["id"] == inventory.id
    assert data["inventory_records"][0]["total_quantity"] == 7
    assert data["inventory_records"][0]["reserved_quantity"] == 2


def test_update_admin_product_replaces_images_and_attributes(
    client: TestClient,
    db_session: Session,
) -> None:
    headers = _auth_headers_for_role(
        client,
        db_session,
        email="patch.children@leasyt.example",
        role_names=["super_admin"],
    )
    category = _create_category(db_session)
    product = _create_product(db_session, category_id=category.id)
    _add_image(db_session, product_id=product.id, image_url="https://example.com/old.jpg")
    _add_attribute(db_session, product_id=product.id, name="sensor", value="Full Frame")
    _add_attribute(db_session, product_id=product.id, name="weight", value="658g")

    response = client.patch(
        f"{ADMIN_PRODUCTS_PREFIX}/{product.id}",
        json={
            "images": [
                {
                    "image_url": "https://example.com/new-1.jpg",
                    "display_order": 0,
                    "is_primary": True,
                },
                {
                    "image_url": "https://example.com/new-2.jpg",
                    "display_order": 1,
                    "is_primary": False,
                },
            ],
            "attributes": [
                {"name": "Sensor", "value": "33MP Exmor R"},
            ],
        },
        headers=headers,
    )

    assert response.status_code == 200
    data = response.json()
    assert [img["image_url"] for img in data["images"]] == [
        "https://example.com/new-1.jpg",
        "https://example.com/new-2.jpg",
    ]
    assert len(data["attributes"]) == 1
    assert data["attributes"][0]["name"] == "sensor"
    assert data["attributes"][0]["value"] == "33MP Exmor R"


def test_update_admin_product_conflicts_missing_and_invalid_payloads(
    client: TestClient,
    db_session: Session,
) -> None:
    headers = _auth_headers_for_role(
        client,
        db_session,
        email="patch.errors@leasyt.example",
        role_names=["super_admin"],
    )
    category = _create_category(db_session)
    prod_1 = _create_product(
        db_session, category_id=category.id, name="Prod 1", slug="prod-1", sku="SKU-1"
    )
    _create_product(
        db_session, category_id=category.id, name="Prod 2", slug="prod-2", sku="SKU-2"
    )

    assert (
        client.patch(
            f"{ADMIN_PRODUCTS_PREFIX}/nonexistent-id",
            json={"name": "Nope"},
            headers=headers,
        ).status_code
        == 404
    )
    assert (
        client.patch(
            f"{ADMIN_PRODUCTS_PREFIX}/{prod_1.id}",
            json={"category_id": "missing-category"},
            headers=headers,
        ).status_code
        == 404
    )
    assert (
        client.patch(
            f"{ADMIN_PRODUCTS_PREFIX}/{prod_1.id}",
            json={"slug": "prod-2"},
            headers=headers,
        ).status_code
        == 409
    )
    assert (
        client.patch(
            f"{ADMIN_PRODUCTS_PREFIX}/{prod_1.id}",
            json={"sku": "sku-2"},
            headers=headers,
        ).status_code
        == 409
    )

    for bad_patch in (
        {},
        {"name": None},
        {"is_active": None},
        {"daily_rental_price": "-1.00"},
        {"id": "new-id"},
        {"inventory_records": []},
    ):
        assert (
            client.patch(
                f"{ADMIN_PRODUCTS_PREFIX}/{prod_1.id}",
                json=bad_patch,
                headers=headers,
            ).status_code
            == 422
        )


# --- Activation, Deactivation & Customer Rental Blocking Tests ---


def test_activate_and_deactivate_product_preserves_inventory(
    client: TestClient,
    db_session: Session,
) -> None:
    headers = _auth_headers_for_role(
        client,
        db_session,
        email="status.super@leasyt.example",
        role_names=["super_admin"],
    )
    category = _create_category(db_session)
    product = _create_product(db_session, category_id=category.id, is_active=True)
    warehouse = _create_warehouse(db_session)
    inventory = _create_inventory(
        db_session,
        product_id=product.id,
        warehouse_id=warehouse.id,
        total_quantity=6,
        reserved_quantity=2,
    )

    deactivate_res = client.patch(
        f"{ADMIN_PRODUCTS_PREFIX}/{product.id}/status",
        json={"is_active": False},
        headers=headers,
    )
    assert deactivate_res.status_code == 200
    assert deactivate_res.json()["is_active"] is False
    assert deactivate_res.json()["inventory_records"][0]["total_quantity"] == 6
    assert deactivate_res.json()["inventory_records"][0]["reserved_quantity"] == 2

    activate_res = client.patch(
        f"{ADMIN_PRODUCTS_PREFIX}/{product.id}/status",
        json={"is_active": True},
        headers=headers,
    )
    assert activate_res.status_code == 200
    assert activate_res.json()["is_active"] is True

    db_session.expire_all()
    persisted_inv = db_session.scalar(select(Inventory).where(Inventory.id == inventory.id))
    assert persisted_inv is not None
    assert persisted_inv.total_quantity == 6
    assert persisted_inv.reserved_quantity == 2


def test_deactivated_product_cannot_be_rented_by_customers(
    client: TestClient,
    db_session: Session,
) -> None:
    admin_headers = _auth_headers_for_role(
        client,
        db_session,
        email="rental.block.admin@leasyt.example",
        role_names=["super_admin"],
    )
    customer_email = "rental.block.customer@leasyt.example"
    customer_headers = _register_and_login_customer(client, email=customer_email)
    user = db_session.scalar(select(User).where(User.email == customer_email))
    assert user is not None

    db_session.add(RentalSettings(min_rental_days=1, max_rental_days=14))
    db_session.add(
        DeliverySettings(
            service_area="Bengaluru",
            estimated_delivery_days=2,
            delivery_fee=Decimal("99.00"),
            free_delivery_threshold=Decimal("1000.00"),
        )
    )
    db_session.commit()

    address = _create_user_address(db_session, user_id=user.id)
    category = _create_category(db_session)
    product = _create_product(
        db_session,
        category_id=category.id,
        name="Rentable Camera",
        slug="rentable-camera",
        sku="CAM-RENT-01",
        is_active=True,
    )

    # While active: visible publicly and can be added to cart
    assert client.get(f"{PUBLIC_PRODUCTS_PREFIX}/rentable-camera").status_code == 200
    add_res = client.post(
        "/api/v1/cart/items",
        json={
            "product_id": product.id,
            "rental_start_date": (date.today() + timedelta(days=2)).isoformat(),
            "rental_duration_days": 2,
            "quantity": 1,
        },
        headers=customer_headers,
    )
    assert add_res.status_code == 200

    # Admin deactivates the product
    deactivate_res = client.patch(
        f"{ADMIN_PRODUCTS_PREFIX}/{product.id}/status",
        json={"is_active": False},
        headers=admin_headers,
    )
    assert deactivate_res.status_code == 200

    # Public catalog hides it, new cart additions return 404, checkout returns 422
    assert client.get(PUBLIC_PRODUCTS_PREFIX).json()["total"] == 0
    assert client.get(f"{PUBLIC_PRODUCTS_PREFIX}/rentable-camera").status_code == 404
    assert (
        client.post(
            "/api/v1/cart/items",
            json={
                "product_id": product.id,
                "rental_start_date": (date.today() + timedelta(days=3)).isoformat(),
                "rental_duration_days": 2,
                "quantity": 1,
            },
            headers=customer_headers,
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/api/v1/orders",
            json={
                "address_id": address.id,
                "payment_method": DEFAULT_PAYMENT_METHOD.value,
            },
            headers=customer_headers,
        ).status_code
        == 422
    )