from collections.abc import Generator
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
from app.models import Category, Inventory, Product, Warehouse
from app.models.admin import AdminRole, AdminUser

TEST_JWT_SECRET = "test-only-jwt-secret-key-for-leasyt-admin-auth-32bytes"
TEST_JWT_ALGORITHM = "HS256"
TEST_ACCESS_TOKEN_EXPIRE_MINUTES = 30
DEFAULT_ADMIN_PASSWORD = "AdminStrongPassword123!"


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


def _create_role(db_session: Session, name: str, description: str | None = None) -> AdminRole:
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


def _login_admin(client: TestClient, *, email: str, password: str = DEFAULT_ADMIN_PASSWORD):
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


def _create_category(
    db_session: Session,
    *,
    name: str = "Cameras",
    slug: str = "cameras",
) -> Category:
    category = Category(name=name, slug=slug)
    db_session.add(category)
    db_session.commit()
    db_session.refresh(category)
    return category


def _create_product(
    db_session: Session,
    *,
    category_id: str,
    name: str,
    slug: str,
    sku: str,
    daily_rental_price: Decimal = Decimal("499.00"),
    is_active: bool = True,
) -> Product:
    product = Product(
        category_id=category_id,
        name=name,
        slug=slug,
        sku=sku,
        daily_rental_price=daily_rental_price,
        is_active=is_active,
    )
    db_session.add(product)
    db_session.commit()
    db_session.refresh(product)
    return product


def _create_warehouse(
    db_session: Session,
    *,
    name: str,
    code: str,
    address: str = "12 Industrial Layout",
    locality: str = "Koramangala",
    city: str = "Bengaluru",
    state: str = "Karnataka",
    postal_code: str = "560034",
    is_active: bool = True,
) -> Warehouse:
    warehouse = Warehouse(
        name=name,
        code=code,
        address=address,
        locality=locality,
        city=city,
        state=state,
        postal_code=postal_code,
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


def test_super_admin_can_access_inventory(client: TestClient, db_session: Session) -> None:
    headers = _auth_headers_for_role(
        client,
        db_session,
        email="super.admin@leasyt.example",
        role_names=["super_admin"],
    )
    category = _create_category(db_session)
    product = _create_product(
        db_session,
        category_id=category.id,
        name="Sony A7 IV",
        slug="sony-a7-iv",
        sku="CAM-SONY-A7IV",
    )
    warehouse = _create_warehouse(db_session, name="Bengaluru Central", code="BLR-CEN")
    inventory = _create_inventory(
        db_session,
        product_id=product.id,
        warehouse_id=warehouse.id,
        total_quantity=8,
        reserved_quantity=3,
    )

    response = client.get("/api/v1/admin/inventory", headers=headers)

    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 1
    assert len(payload["items"]) == 1
    assert payload["items"][0]["id"] == inventory.id


def test_warehouse_ops_can_access_inventory(client: TestClient, db_session: Session) -> None:
    headers = _auth_headers_for_role(
        client,
        db_session,
        email="warehouse.ops@leasyt.example",
        role_names=["warehouse_ops"],
    )
    category = _create_category(db_session)
    product = _create_product(
        db_session,
        category_id=category.id,
        name="DJI Ronin RS3",
        slug="dji-ronin-rs3",
        sku="GIM-DJI-RS3",
    )
    warehouse = _create_warehouse(db_session, name="Mumbai West", code="BOM-WST")
    _create_inventory(db_session, product_id=product.id, warehouse_id=warehouse.id)

    response = client.get("/api/v1/admin/inventory", headers=headers)

    assert response.status_code == 200
    assert response.json()["total"] == 1


def test_missing_token_returns_401(client: TestClient) -> None:
    response = client.get("/api/v1/admin/inventory")

    assert response.status_code == 401


def test_unrelated_admin_role_returns_403(client: TestClient, db_session: Session) -> None:
    headers = _auth_headers_for_role(
        client,
        db_session,
        email="support.agent@leasyt.example",
        role_names=["support"],
    )

    response = client.get("/api/v1/admin/inventory", headers=headers)

    assert response.status_code == 403


def test_response_contains_expected_nested_fields(
    client: TestClient, db_session: Session
) -> None:
    headers = _auth_headers_for_role(
        client,
        db_session,
        email="fields.admin@leasyt.example",
        role_names=["super_admin"],
    )
    category = _create_category(db_session, name="Audio", slug="audio")
    product = _create_product(
        db_session,
        category_id=category.id,
        name="Rode Wireless Pro",
        slug="rode-wireless-pro",
        sku="AUD-RODE-WP",
        is_active=True,
    )
    warehouse = _create_warehouse(
        db_session,
        name="Delhi North",
        code="DEL-NTH",
        is_active=True,
    )
    inventory = _create_inventory(
        db_session,
        product_id=product.id,
        warehouse_id=warehouse.id,
        total_quantity=12,
        reserved_quantity=5,
    )

    response = client.get("/api/v1/admin/inventory", headers=headers)

    assert response.status_code == 200
    payload = response.json()
    assert set(payload.keys()) == {"items", "total", "skip", "limit"}
    assert payload["total"] == 1
    assert payload["skip"] == 0
    assert payload["limit"] == 20

    item = payload["items"][0]
    assert set(item.keys()) == {
        "id",
        "product",
        "warehouse",
        "total_quantity",
        "reserved_quantity",
        "available_quantity",
    }
    assert item["id"] == inventory.id
    assert item["total_quantity"] == 12
    assert item["reserved_quantity"] == 5
    assert item["available_quantity"] == 7

    assert item["product"] == {
        "id": product.id,
        "name": "Rode Wireless Pro",
        "sku": "AUD-RODE-WP",
        "is_active": True,
    }
    assert item["warehouse"] == {
        "id": warehouse.id,
        "name": "Delhi North",
        "code": "DEL-NTH",
        "is_active": True,
    }


def test_inventory_ordering_by_product_name_warehouse_name_and_id(
    client: TestClient, db_session: Session
) -> None:
    headers = _auth_headers_for_role(
        client,
        db_session,
        email="ordering.admin@leasyt.example",
        role_names=["warehouse_ops"],
    )
    category = _create_category(db_session, name="Lighting", slug="lighting")

    prod_alpha_1 = _create_product(
        db_session,
        category_id=category.id,
        name="Alpha Light",
        slug="alpha-light-1",
        sku="LGT-ALP-01",
    )
    prod_alpha_2 = _create_product(
        db_session,
        category_id=category.id,
        name="Alpha Light",
        slug="alpha-light-2",
        sku="LGT-ALP-02",
    )
    prod_beta = _create_product(
        db_session,
        category_id=category.id,
        name="Beta Light",
        slug="beta-light",
        sku="LGT-BET-01",
    )

    wh_alpha = _create_warehouse(db_session, name="Alpha Hub", code="HUB-A")
    wh_beta = _create_warehouse(db_session, name="Beta Hub", code="HUB-B")

    inv_beta_alpha = _create_inventory(
        db_session, product_id=prod_beta.id, warehouse_id=wh_alpha.id
    )
    inv_alpha1_beta = _create_inventory(
        db_session, product_id=prod_alpha_1.id, warehouse_id=wh_beta.id
    )
    inv_alpha1_alpha = _create_inventory(
        db_session, product_id=prod_alpha_1.id, warehouse_id=wh_alpha.id
    )
    inv_alpha2_alpha = _create_inventory(
        db_session, product_id=prod_alpha_2.id, warehouse_id=wh_alpha.id
    )

    response = client.get("/api/v1/admin/inventory", headers=headers)

    assert response.status_code == 200
    items = response.json()["items"]
    assert len(items) == 4

    tied_ids_sorted = sorted([inv_alpha1_alpha.id, inv_alpha2_alpha.id])
    expected_ids = [
        tied_ids_sorted[0],
        tied_ids_sorted[1],
        inv_alpha1_beta.id,
        inv_beta_alpha.id,
    ]
    assert [item["id"] for item in items] == expected_ids
    assert [(item["product"]["name"], item["warehouse"]["name"]) for item in items] == [
        ("Alpha Light", "Alpha Hub"),
        ("Alpha Light", "Alpha Hub"),
        ("Alpha Light", "Beta Hub"),
        ("Beta Light", "Alpha Hub"),
    ]


def test_filter_by_product_id(client: TestClient, db_session: Session) -> None:
    headers = _auth_headers_for_role(
        client,
        db_session,
        email="filter.product@leasyt.example",
        role_names=["super_admin"],
    )
    category = _create_category(db_session)
    product_1 = _create_product(
        db_session,
        category_id=category.id,
        name="Canon R5",
        slug="canon-r5",
        sku="CAM-CAN-R5",
    )
    product_2 = _create_product(
        db_session,
        category_id=category.id,
        name="Nikon Z8",
        slug="nikon-z8",
        sku="CAM-NIK-Z8",
    )
    wh_1 = _create_warehouse(db_session, name="Hub One", code="HUB-1")
    wh_2 = _create_warehouse(db_session, name="Hub Two", code="HUB-2")

    inv_p1_w1 = _create_inventory(db_session, product_id=product_1.id, warehouse_id=wh_1.id)
    inv_p1_w2 = _create_inventory(db_session, product_id=product_1.id, warehouse_id=wh_2.id)
    _create_inventory(db_session, product_id=product_2.id, warehouse_id=wh_1.id)

    response = client.get(
        "/api/v1/admin/inventory",
        params={"product_id": f"  {product_1.id}  "},
        headers=headers,
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 2
    assert [item["id"] for item in payload["items"]] == [inv_p1_w1.id, inv_p1_w2.id]


def test_filter_by_warehouse_id(client: TestClient, db_session: Session) -> None:
    headers = _auth_headers_for_role(
        client,
        db_session,
        email="filter.warehouse@leasyt.example",
        role_names=["warehouse_ops"],
    )
    category = _create_category(db_session)
    product_1 = _create_product(
        db_session,
        category_id=category.id,
        name="Aputure 300d",
        slug="aputure-300d",
        sku="LGT-APU-300D",
    )
    product_2 = _create_product(
        db_session,
        category_id=category.id,
        name="Godox SL60",
        slug="godox-sl60",
        sku="LGT-GDX-SL60",
    )
    wh_1 = _create_warehouse(db_session, name="Chennai Hub", code="MAA-01")
    wh_2 = _create_warehouse(db_session, name="Pune Hub", code="PNQ-01")

    _create_inventory(db_session, product_id=product_1.id, warehouse_id=wh_1.id)
    inv_p2_w2 = _create_inventory(db_session, product_id=product_2.id, warehouse_id=wh_2.id)

    response = client.get(
        "/api/v1/admin/inventory",
        params={"warehouse_id": wh_2.id},
        headers=headers,
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 1
    assert [item["id"] for item in payload["items"]] == [inv_p2_w2.id]


def test_combined_product_id_and_warehouse_id_filters(
    client: TestClient, db_session: Session
) -> None:
    headers = _auth_headers_for_role(
        client,
        db_session,
        email="filter.combined@leasyt.example",
        role_names=["super_admin"],
    )
    category = _create_category(db_session)
    product_1 = _create_product(
        db_session,
        category_id=category.id,
        name="Zoom H6",
        slug="zoom-h6",
        sku="AUD-ZOM-H6",
    )
    product_2 = _create_product(
        db_session,
        category_id=category.id,
        name="Zoom F3",
        slug="zoom-f3",
        sku="AUD-ZOM-F3",
    )
    wh_1 = _create_warehouse(db_session, name="Hyderabad Hub", code="HYD-01")
    wh_2 = _create_warehouse(db_session, name="Kochi Hub", code="COK-01")

    _create_inventory(db_session, product_id=product_1.id, warehouse_id=wh_1.id)
    target_inv = _create_inventory(db_session, product_id=product_1.id, warehouse_id=wh_2.id)
    _create_inventory(db_session, product_id=product_2.id, warehouse_id=wh_2.id)

    response = client.get(
        "/api/v1/admin/inventory",
        params={"product_id": product_1.id, "warehouse_id": wh_2.id},
        headers=headers,
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 1
    assert len(payload["items"]) == 1
    assert payload["items"][0]["id"] == target_inv.id


def test_pagination_returns_correct_items_and_total(
    client: TestClient, db_session: Session
) -> None:
    headers = _auth_headers_for_role(
        client,
        db_session,
        email="pagination.admin@leasyt.example",
        role_names=["warehouse_ops"],
    )
    category = _create_category(db_session)
    warehouse = _create_warehouse(db_session, name="Central Warehouse", code="CEN-01")

    created_ids: list[str] = []
    for idx in range(5):
        product = _create_product(
            db_session,
            category_id=category.id,
            name=f"Item {idx:02d}",
            slug=f"item-{idx:02d}",
            sku=f"SKU-{idx:02d}",
        )
        inv = _create_inventory(db_session, product_id=product.id, warehouse_id=warehouse.id)
        created_ids.append(inv.id)

    response = client.get(
        "/api/v1/admin/inventory",
        params={"skip": 1, "limit": 2},
        headers=headers,
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 5
    assert payload["skip"] == 1
    assert payload["limit"] == 2
    assert [item["id"] for item in payload["items"]] == created_ids[1:3]


def test_inactive_products_and_warehouses_are_included(
    client: TestClient, db_session: Session
) -> None:
    headers = _auth_headers_for_role(
        client,
        db_session,
        email="inactive.admin@leasyt.example",
        role_names=["super_admin"],
    )
    category = _create_category(db_session)
    inactive_product = _create_product(
        db_session,
        category_id=category.id,
        name="Archived Drone",
        slug="archived-drone",
        sku="DRN-ARC-01",
        is_active=False,
    )
    inactive_warehouse = _create_warehouse(
        db_session,
        name="Decommissioned Depot",
        code="DEP-OLD",
        is_active=False,
    )
    inv = _create_inventory(
        db_session,
        product_id=inactive_product.id,
        warehouse_id=inactive_warehouse.id,
        total_quantity=4,
        reserved_quantity=1,
    )

    response = client.get("/api/v1/admin/inventory", headers=headers)

    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 1
    item = payload["items"][0]
    assert item["id"] == inv.id
    assert item["product"]["is_active"] is False
    assert item["warehouse"]["is_active"] is False


def test_empty_result_returns_empty_items_and_zero_total(
    client: TestClient, db_session: Session
) -> None:
    headers = _auth_headers_for_role(
        client,
        db_session,
        email="empty.admin@leasyt.example",
        role_names=["super_admin"],
    )

    response = client.get(
        "/api/v1/admin/inventory",
        params={"product_id": "nonexistent-product-id"},
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json() == {
        "items": [],
        "total": 0,
        "skip": 0,
        "limit": 20,
    }


@pytest.mark.parametrize(
    "params",
    [
        {"skip": -1},
        {"limit": 0},
        {"limit": -5},
        {"limit": 101},
    ],
)
def test_invalid_pagination_returns_422(
    client: TestClient,
    db_session: Session,
    params: dict[str, int],
) -> None:
    headers = _auth_headers_for_role(
        client,
        db_session,
        email=f"invalid.{next(iter(params))}.{next(iter(params.values()))}@leasyt.example",
        role_names=["super_admin"],
    )

    response = client.get("/api/v1/admin/inventory", params=params, headers=headers)

    assert response.status_code == 422


def test_available_quantity_calculation(client: TestClient, db_session: Session) -> None:
    headers = _auth_headers_for_role(
        client,
        db_session,
        email="quantity.admin@leasyt.example",
        role_names=["warehouse_ops"],
    )
    category = _create_category(db_session)
    product_partial = _create_product(
        db_session,
        category_id=category.id,
        name="Alpha Lens",
        slug="alpha-lens",
        sku="LNS-ALP-01",
    )
    product_full_reserved = _create_product(
        db_session,
        category_id=category.id,
        name="Beta Lens",
        slug="beta-lens",
        sku="LNS-BET-01",
    )
    warehouse = _create_warehouse(db_session, name="Main Depot", code="MAIN-01")

    _create_inventory(
        db_session,
        product_id=product_partial.id,
        warehouse_id=warehouse.id,
        total_quantity=15,
        reserved_quantity=4,
    )
    _create_inventory(
        db_session,
        product_id=product_full_reserved.id,
        warehouse_id=warehouse.id,
        total_quantity=5,
        reserved_quantity=5,
    )

    response = client.get("/api/v1/admin/inventory", headers=headers)

    assert response.status_code == 200
    items = response.json()["items"]
    assert len(items) == 2

    assert items[0]["total_quantity"] == 15
    assert items[0]["reserved_quantity"] == 4
    assert items[0]["available_quantity"] == 11

    assert items[1]["total_quantity"] == 5
    assert items[1]["reserved_quantity"] == 5
    assert items[1]["available_quantity"] == 0