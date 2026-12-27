from datetime import date, timedelta

from app.models import Order, OrderItem
from app.models.inventory_reservation import (
    InventoryReservation,
    ReservationStatus,
)

from datetime import date, timedelta

from app.models.order import Order, PaymentMethod
from app.models.order_item import OrderItem
from app.models.user import User
from app.models.inventory_reservation import (
    InventoryReservation,
    ReservationStatus,
)

from collections.abc import Generator
from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.exc import IntegrityError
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


def test_super_admin_can_create_inventory(client: TestClient, db_session: Session) -> None:
    headers = _auth_headers_for_role(
        client,
        db_session,
        email="create.super@leasyt.example",
        role_names=["super_admin"],
    )
    category = _create_category(db_session)
    product = _create_product(
        db_session,
        category_id=category.id,
        name="Sony FX3",
        slug="sony-fx3",
        sku="CAM-SONY-FX3",
    )
    warehouse = _create_warehouse(db_session, name="Bengaluru South", code="BLR-STH")

    response = client.post(
        "/api/v1/admin/inventory",
        json={
            "product_id": product.id,
            "warehouse_id": warehouse.id,
            "total_quantity": 6,
        },
        headers=headers,
    )

    assert response.status_code == 201
    payload = response.json()
    assert set(payload.keys()) == {
        "id",
        "product",
        "warehouse",
        "total_quantity",
        "reserved_quantity",
        "available_quantity",
    }
    assert payload["product"] == {
        "id": product.id,
        "name": "Sony FX3",
        "sku": "CAM-SONY-FX3",
        "is_active": True,
    }
    assert payload["warehouse"] == {
        "id": warehouse.id,
        "name": "Bengaluru South",
        "code": "BLR-STH",
        "is_active": True,
    }
    assert payload["total_quantity"] == 6
    assert payload["reserved_quantity"] == 0
    assert payload["available_quantity"] == 6

    persisted = db_session.scalar(select(Inventory).where(Inventory.id == payload["id"]))
    assert persisted is not None
    assert persisted.total_quantity == 6
    assert persisted.reserved_quantity == 0


def test_warehouse_ops_can_create_zero_quantity_inventory(
    client: TestClient, db_session: Session
) -> None:
    headers = _auth_headers_for_role(
        client,
        db_session,
        email="create.ops@leasyt.example",
        role_names=["warehouse_ops"],
    )
    category = _create_category(db_session)
    product = _create_product(
        db_session,
        category_id=category.id,
        name="Tripod Pro",
        slug="tripod-pro",
        sku="ACC-TRI-PRO",
    )
    warehouse = _create_warehouse(db_session, name="Mumbai East", code="BOM-EST")

    response = client.post(
        "/api/v1/admin/inventory",
        json={
            "product_id": product.id,
            "warehouse_id": warehouse.id,
            "total_quantity": 0,
        },
        headers=headers,
    )

    assert response.status_code == 201
    payload = response.json()
    assert payload["total_quantity"] == 0
    assert payload["reserved_quantity"] == 0
    assert payload["available_quantity"] == 0


def test_create_inventory_rejects_client_supplied_reserved_quantity(
    client: TestClient, db_session: Session
) -> None:
    headers = _auth_headers_for_role(
        client,
        db_session,
        email="create.reserved.reject@leasyt.example",
        role_names=["super_admin"],
    )
    category = _create_category(db_session)
    product = _create_product(
        db_session,
        category_id=category.id,
        name="Sennheiser MKH 416",
        slug="sennheiser-mkh-416",
        sku="AUD-SEN-416",
    )
    warehouse = _create_warehouse(db_session, name="Delhi West", code="DEL-WST")

    response = client.post(
        "/api/v1/admin/inventory",
        json={
            "product_id": product.id,
            "warehouse_id": warehouse.id,
            "total_quantity": 5,
            "reserved_quantity": 4,
        },
        headers=headers,
    )

    assert response.status_code == 422
    assert db_session.scalar(select(Inventory)) is None


def test_create_inventory_missing_token_returns_401(client: TestClient) -> None:
    response = client.post(
        "/api/v1/admin/inventory",
        json={
            "product_id": "prod-1",
            "warehouse_id": "wh-1",
            "total_quantity": 5,
        },
    )

    assert response.status_code == 401


def test_create_inventory_unrelated_role_returns_403(
    client: TestClient, db_session: Session
) -> None:
    headers = _auth_headers_for_role(
        client,
        db_session,
        email="create.support@leasyt.example",
        role_names=["support"],
    )

    response = client.post(
        "/api/v1/admin/inventory",
        json={
            "product_id": "prod-1",
            "warehouse_id": "wh-1",
            "total_quantity": 5,
        },
        headers=headers,
    )

    assert response.status_code == 403


@pytest.mark.parametrize(
    "payload",
    [
        {"product_id": "prod-1", "warehouse_id": "wh-1", "total_quantity": -1},
        {"product_id": "   ", "warehouse_id": "wh-1", "total_quantity": 1},
        {"product_id": "prod-1", "warehouse_id": "   ", "total_quantity": 1},
    ],
)
def test_create_inventory_invalid_payload_returns_422(
    client: TestClient,
    db_session: Session,
    payload: dict[str, object],
) -> None:
    headers = _auth_headers_for_role(
        client,
        db_session,
        email=f"create.invalid.{abs(hash(str(payload)))}@leasyt.example",
        role_names=["super_admin"],
    )

    response = client.post("/api/v1/admin/inventory", json=payload, headers=headers)

    assert response.status_code == 422


def test_create_inventory_missing_product_returns_404(
    client: TestClient, db_session: Session
) -> None:
    headers = _auth_headers_for_role(
        client,
        db_session,
        email="create.missing.prod@leasyt.example",
        role_names=["super_admin"],
    )
    warehouse = _create_warehouse(db_session, name="Chennai South", code="MAA-STH")

    response = client.post(
        "/api/v1/admin/inventory",
        json={
            "product_id": "nonexistent-product-id",
            "warehouse_id": warehouse.id,
            "total_quantity": 5,
        },
        headers=headers,
    )

    assert response.status_code == 404


def test_create_inventory_missing_warehouse_returns_404(
    client: TestClient, db_session: Session
) -> None:
    headers = _auth_headers_for_role(
        client,
        db_session,
        email="create.missing.wh@leasyt.example",
        role_names=["super_admin"],
    )
    category = _create_category(db_session)
    product = _create_product(
        db_session,
        category_id=category.id,
        name="Sigma 24-70",
        slug="sigma-24-70",
        sku="LNS-SIG-2470",
    )

    response = client.post(
        "/api/v1/admin/inventory",
        json={
            "product_id": product.id,
            "warehouse_id": "nonexistent-warehouse-id",
            "total_quantity": 5,
        },
        headers=headers,
    )

    assert response.status_code == 404


def test_create_inventory_inactive_product_returns_404(
    client: TestClient, db_session: Session
) -> None:
    headers = _auth_headers_for_role(
        client,
        db_session,
        email="create.inactive.prod@leasyt.example",
        role_names=["warehouse_ops"],
    )
    category = _create_category(db_session)
    product = _create_product(
        db_session,
        category_id=category.id,
        name="Inactive Camera",
        slug="inactive-camera",
        sku="CAM-INA-01",
        is_active=False,
    )
    warehouse = _create_warehouse(db_session, name="Active Hub", code="ACT-01")

    response = client.post(
        "/api/v1/admin/inventory",
        json={
            "product_id": product.id,
            "warehouse_id": warehouse.id,
            "total_quantity": 3,
        },
        headers=headers,
    )

    assert response.status_code == 404


def test_create_inventory_inactive_warehouse_returns_404(
    client: TestClient, db_session: Session
) -> None:
    headers = _auth_headers_for_role(
        client,
        db_session,
        email="create.inactive.wh@leasyt.example",
        role_names=["warehouse_ops"],
    )
    category = _create_category(db_session)
    product = _create_product(
        db_session,
        category_id=category.id,
        name="Active Camera",
        slug="active-camera",
        sku="CAM-ACT-01",
        is_active=True,
    )
    warehouse = _create_warehouse(
        db_session,
        name="Inactive Hub",
        code="INA-01",
        is_active=False,
    )

    response = client.post(
        "/api/v1/admin/inventory",
        json={
            "product_id": product.id,
            "warehouse_id": warehouse.id,
            "total_quantity": 3,
        },
        headers=headers,
    )

    assert response.status_code == 404


def test_create_inventory_duplicate_returns_409(
    client: TestClient, db_session: Session
) -> None:
    headers = _auth_headers_for_role(
        client,
        db_session,
        email="create.duplicate@leasyt.example",
        role_names=["super_admin"],
    )
    category = _create_category(db_session)
    product = _create_product(
        db_session,
        category_id=category.id,
        name="GoPro Hero 12",
        slug="gopro-hero-12",
        sku="CAM-GOP-12",
    )
    warehouse = _create_warehouse(db_session, name="Pune Central", code="PNQ-CEN")
    _create_inventory(
        db_session,
        product_id=product.id,
        warehouse_id=warehouse.id,
        total_quantity=4,
        reserved_quantity=0,
    )

    response = client.post(
        "/api/v1/admin/inventory",
        json={
            "product_id": product.id,
            "warehouse_id": warehouse.id,
            "total_quantity": 10,
        },
        headers=headers,
    )

    assert response.status_code == 409


def test_create_inventory_integrity_error_race_returns_409_and_rolls_back(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    headers = _auth_headers_for_role(
        client,
        db_session,
        email="create.race@leasyt.example",
        role_names=["super_admin"],
    )
    category = _create_category(db_session)
    product = _create_product(
        db_session,
        category_id=category.id,
        name="Insta360 X4",
        slug="insta360-x4",
        sku="CAM-INS-X4",
    )
    warehouse = _create_warehouse(db_session, name="Kochi Central", code="COK-CEN")

    original_commit = Session.commit

    def _commit_with_race(self: Session) -> None:
        if any(isinstance(obj, Inventory) for obj in self.new):
            raise IntegrityError(
                "INSERT INTO inventory ...",
                {},
                Exception("UNIQUE constraint failed: inventory.product_id, inventory.warehouse_id"),
            )
        original_commit(self)

    monkeypatch.setattr(Session, "commit", _commit_with_race)

    response = client.post(
        "/api/v1/admin/inventory",
        json={
            "product_id": product.id,
            "warehouse_id": warehouse.id,
            "total_quantity": 7,
        },
        headers=headers,
    )

    assert response.status_code == 409
    detail = response.json()["detail"]
    assert "INSERT INTO" not in detail
    assert "UNIQUE constraint" not in detail
    assert db_session.scalar(select(Inventory)) is None


def test_create_inventory_unrelated_integrity_error_returns_500_and_rolls_back(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    headers = _auth_headers_for_role(
        client,
        db_session,
        email="create.unrelated.integrity@leasyt.example",
        role_names=["super_admin"],
    )
    category = _create_category(db_session)
    product = _create_product(
        db_session,
        category_id=category.id,
        name="DJI Osmo Pocket 3",
        slug="dji-osmo-pocket-3",
        sku="CAM-DJI-OP3",
    )
    warehouse = _create_warehouse(db_session, name="Nagpur Central", code="NAG-CEN")

    original_commit = Session.commit

    def _commit_with_unrelated_integrity_error(self: Session) -> None:
        if any(isinstance(obj, Inventory) for obj in self.new):
            raise IntegrityError(
                "INSERT INTO inventory ...",
                {},
                Exception("FOREIGN KEY constraint failed"),
            )
        original_commit(self)

    monkeypatch.setattr(Session, "commit", _commit_with_unrelated_integrity_error)

    response = client.post(
        "/api/v1/admin/inventory",
        json={
            "product_id": product.id,
            "warehouse_id": warehouse.id,
            "total_quantity": 7,
        },
        headers=headers,
    )

    assert response.status_code == 500
    detail = response.json()["detail"]
    assert detail == "Database error while creating inventory record."
    assert "INSERT INTO" not in detail
    assert "FOREIGN KEY" not in detail
    assert db_session.scalar(select(Inventory)) is None


def test_super_admin_can_update_inventory_total_quantity(
    client: TestClient, db_session: Session
) -> None:
    headers = _auth_headers_for_role(
        client,
        db_session,
        email="patch.super@leasyt.example",
        role_names=["super_admin"],
    )
    category = _create_category(db_session)
    product = _create_product(
        db_session,
        category_id=category.id,
        name="Canon C70",
        slug="canon-c70",
        sku="CAM-CAN-C70",
    )
    warehouse = _create_warehouse(db_session, name="Bengaluru North", code="BLR-NTH")
    inventory = _create_inventory(
        db_session,
        product_id=product.id,
        warehouse_id=warehouse.id,
        total_quantity=10,
        reserved_quantity=3,
    )

    response = client.patch(
        f"/api/v1/admin/inventory/{inventory.id}",
        json={"total_quantity": 18},
        headers=headers,
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload == {
        "id": inventory.id,
        "product": {
            "id": product.id,
            "name": "Canon C70",
            "sku": "CAM-CAN-C70",
            "is_active": True,
        },
        "warehouse": {
            "id": warehouse.id,
            "name": "Bengaluru North",
            "code": "BLR-NTH",
            "is_active": True,
        },
        "total_quantity": 18,
        "reserved_quantity": 3,
        "available_quantity": 15,
    }

    db_session.expire_all()
    refreshed = db_session.scalar(select(Inventory).where(Inventory.id == inventory.id))
    assert refreshed is not None
    assert refreshed.total_quantity == 18
    assert refreshed.reserved_quantity == 3


def test_warehouse_ops_can_reduce_total_quantity_to_reserved_quantity(
    client: TestClient, db_session: Session
) -> None:
    headers = _auth_headers_for_role(
        client,
        db_session,
        email="patch.ops@leasyt.example",
        role_names=["warehouse_ops"],
    )
    category = _create_category(db_session)
    product = _create_product(
        db_session,
        category_id=category.id,
        name="Atomos Ninja V",
        slug="atomos-ninja-v",
        sku="MON-ATM-NV",
    )
    warehouse = _create_warehouse(db_session, name="Jaipur Hub", code="JAI-01")
    inventory = _create_inventory(
        db_session,
        product_id=product.id,
        warehouse_id=warehouse.id,
        total_quantity=10,
        reserved_quantity=4,
    )

    response = client.patch(
        f"/api/v1/admin/inventory/{inventory.id}",
        json={"total_quantity": 4},
        headers=headers,
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["total_quantity"] == 4
    assert payload["reserved_quantity"] == 4
    assert payload["available_quantity"] == 0

def test_warehouse_ops_can_update_inventory_to_zero_total_quantity(
    client: TestClient, db_session: Session
) -> None:
    headers = _auth_headers_for_role(
        client,
        db_session,
        email="patch.zero.ops@leasyt.example",
        role_names=["warehouse_ops"],
    )
    category = _create_category(db_session)
    product = _create_product(
        db_session,
        category_id=category.id,
        name="SmallRig Cage",
        slug="smallrig-cage",
        sku="ACC-SMR-CAGE",
    )
    warehouse = _create_warehouse(db_session, name="Chandigarh Hub", code="IXC-01")
    inventory = _create_inventory(
        db_session,
        product_id=product.id,
        warehouse_id=warehouse.id,
        total_quantity=5,
        reserved_quantity=0,
    )

    response = client.patch(
        f"/api/v1/admin/inventory/{inventory.id}",
        json={"total_quantity": 0},
        headers=headers,
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["id"] == inventory.id
    assert payload["total_quantity"] == 0
    assert payload["reserved_quantity"] == 0
    assert payload["available_quantity"] == 0

    db_session.expire_all()
    persisted = db_session.scalar(select(Inventory).where(Inventory.id == inventory.id))
    assert persisted is not None
    assert persisted.id == inventory.id
    assert persisted.product_id == product.id
    assert persisted.warehouse_id == warehouse.id
    assert persisted.total_quantity == 0
    assert persisted.reserved_quantity == 0


def test_update_inventory_missing_token_returns_401(client: TestClient) -> None:
    response = client.patch(
        "/api/v1/admin/inventory/some-inventory-id",
        json={"total_quantity": 5},
    )

    assert response.status_code == 401


def test_update_inventory_unrelated_role_returns_403(
    client: TestClient, db_session: Session
) -> None:
    headers = _auth_headers_for_role(
        client,
        db_session,
        email="patch.support@leasyt.example",
        role_names=["support"],
    )

    response = client.patch(
        "/api/v1/admin/inventory/some-inventory-id",
        json={"total_quantity": 5},
        headers=headers,
    )

    assert response.status_code == 403


def test_update_inventory_not_found_returns_404(
    client: TestClient, db_session: Session
) -> None:
    headers = _auth_headers_for_role(
        client,
        db_session,
        email="patch.notfound@leasyt.example",
        role_names=["super_admin"],
    )

    response = client.patch(
        "/api/v1/admin/inventory/nonexistent-inventory-id",
        json={"total_quantity": 5},
        headers=headers,
    )

    assert response.status_code == 404


def test_update_inventory_negative_quantity_returns_422(
    client: TestClient, db_session: Session
) -> None:
    headers = _auth_headers_for_role(
        client,
        db_session,
        email="patch.negative@leasyt.example",
        role_names=["super_admin"],
    )
    category = _create_category(db_session)
    product = _create_product(
        db_session,
        category_id=category.id,
        name="Zhiyun Crane 4",
        slug="zhiyun-crane-4",
        sku="GIM-ZHI-C4",
    )
    warehouse = _create_warehouse(db_session, name="Surat Hub", code="STV-01")
    inventory = _create_inventory(
        db_session,
        product_id=product.id,
        warehouse_id=warehouse.id,
        total_quantity=6,
        reserved_quantity=1,
    )

    response = client.patch(
        f"/api/v1/admin/inventory/{inventory.id}",
        json={"total_quantity": -1},
        headers=headers,
    )

    assert response.status_code == 422


def test_update_inventory_below_reserved_quantity_returns_409(
    client: TestClient, db_session: Session
) -> None:
    headers = _auth_headers_for_role(
        client,
        db_session,
        email="patch.below.reserved@leasyt.example",
        role_names=["warehouse_ops"],
    )
    category = _create_category(db_session)
    product = _create_product(
        db_session,
        category_id=category.id,
        name="Blackmagic 6K",
        slug="blackmagic-6k",
        sku="CAM-BMD-6K",
    )
    warehouse = _create_warehouse(db_session, name="Ahmedabad Hub", code="AMD-01")
    inventory = _create_inventory(
        db_session,
        product_id=product.id,
        warehouse_id=warehouse.id,
        total_quantity=8,
        reserved_quantity=5,
    )

    response = client.patch(
        f"/api/v1/admin/inventory/{inventory.id}",
        json={"total_quantity": 4},
        headers=headers,
    )

    assert response.status_code == 409

    db_session.expire_all()
    unchanged = db_session.scalar(select(Inventory).where(Inventory.id == inventory.id))
    assert unchanged is not None
    assert unchanged.total_quantity == 8
    assert unchanged.reserved_quantity == 5

def test_update_inventory_below_legacy_and_future_reservations_returns_409(
    client: TestClient, db_session: Session
) -> None:
    headers = _auth_headers_for_role(
        client,
        db_session,
        email="patch.future.reservation@leasyt.example",
        role_names=["warehouse_ops"],
    )
    category = _create_category(db_session)
    product = _create_product(
        db_session,
        category_id=category.id,
        name="Sony FX3",
        slug="sony-fx3",
        sku="CAM-SONY-FX3",
    )
    warehouse = _create_warehouse(
        db_session, name="Surat Hub", code="SUR-01"
    )
    inventory = _create_inventory(
        db_session,
        product_id=product.id,
        warehouse_id=warehouse.id,
        total_quantity=10,
        reserved_quantity=2,
    )

    user = User(
        full_name="Reservation Test User",
        email="reservation.test@leasyt.example",
        password_hash="test-only-password-hash",
    )
    db_session.add(user)
    db_session.flush()

    rental_start = date.today() + timedelta(days=5)
    rental_end = rental_start + timedelta(days=2)

    order = Order(
        order_reference="TEST-RESERVATION-001",
        user_id=user.id,
        payment_method=PaymentMethod.UPI,
    )
    db_session.add(order)
    db_session.flush()

    order_item = OrderItem(
        order_id=order.id,
        product_id=product.id,
        product_name_snapshot="Sony FX3",
        product_sku_snapshot="CAM-SONY-FX3",
        category_name_snapshot=category.name,
        daily_rental_price_snapshot=Decimal("100.00"),
        rental_start_date=rental_start,
        rental_duration_days=3,
        rental_end_date=rental_end,
        quantity=3,
    )
    db_session.add(order_item)
    db_session.flush()

    reservation = InventoryReservation(
        inventory_id=inventory.id,
        order_item_id=order_item.id,
        quantity=3,
        rental_start_date=rental_start,
        rental_end_date=rental_end,
        status=ReservationStatus.ACTIVE,
    )
    db_session.add(reservation)
    db_session.commit()

    response = client.patch(
        f"/api/v1/admin/inventory/{inventory.id}",
        json={"total_quantity": 4},
        headers=headers,
    )

    assert response.status_code == 409

    db_session.expire_all()
    unchanged = db_session.get(Inventory, inventory.id)

    assert unchanged is not None
    assert unchanged.total_quantity == 10
    assert unchanged.reserved_quantity == 2


def test_update_inventory_allows_exact_legacy_and_future_reservation_minimum(
    client: TestClient, db_session: Session
) -> None:
    headers = _auth_headers_for_role(
        client,
        db_session,
        email="patch.exact.minimum@leasyt.example",
        role_names=["warehouse_ops"],
    )
    category = _create_category(db_session)
    product = _create_product(
        db_session,
        category_id=category.id,
        name="Sony FX3 Boundary",
        slug="sony-fx3-boundary",
        sku="CAM-SONY-FX3-B",
    )
    warehouse = _create_warehouse(
        db_session, name="Surat Boundary Hub", code="SUR-02"
    )
    inventory = _create_inventory(
        db_session,
        product_id=product.id,
        warehouse_id=warehouse.id,
        total_quantity=10,
        reserved_quantity=2,
    )

    user = User(
        full_name="Boundary Test User",
        email="boundary.test@leasyt.example",
        password_hash="test-only-password-hash",
    )
    db_session.add(user)
    db_session.flush()

    rental_start = date.today() + timedelta(days=5)
    rental_end = rental_start + timedelta(days=2)

    order = Order(
        order_reference="TEST-RESERVATION-002",
        user_id=user.id,
        payment_method=PaymentMethod.UPI,
    )
    db_session.add(order)
    db_session.flush()

    order_item = OrderItem(
        order_id=order.id,
        product_id=product.id,
        product_name_snapshot="Sony FX3 Boundary",
        product_sku_snapshot="CAM-SONY-FX3-B",
        category_name_snapshot=category.name,
        daily_rental_price_snapshot=Decimal("100.00"),
        rental_start_date=rental_start,
        rental_duration_days=3,
        rental_end_date=rental_end,
        quantity=3,
    )
    db_session.add(order_item)
    db_session.flush()

    db_session.add(
        InventoryReservation(
            inventory_id=inventory.id,
            order_item_id=order_item.id,
            quantity=3,
            rental_start_date=rental_start,
            rental_end_date=rental_end,
            status=ReservationStatus.ACTIVE,
        )
    )
    db_session.commit()

    response = client.patch(
        f"/api/v1/admin/inventory/{inventory.id}",
        json={"total_quantity": 5},
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["total_quantity"] == 5
    assert response.json()["reserved_quantity"] == 2
    assert response.json()["available_quantity"] == 3

    db_session.expire_all()
    updated = db_session.get(Inventory, inventory.id)
    assert updated is not None
    assert updated.total_quantity == 5
    assert updated.reserved_quantity == 2

def test_update_inventory_allows_exact_legacy_and_future_reservation_minimum(
    client: TestClient, db_session: Session
) -> None:
    headers = _auth_headers_for_role(
        client,
        db_session,
        email="patch.exact.minimum@leasyt.example",
        role_names=["warehouse_ops"],
    )
    category = _create_category(db_session)
    product = _create_product(
        db_session,
        category_id=category.id,
        name="Sony FX3 Boundary",
        slug="sony-fx3-boundary",
        sku="CAM-SONY-FX3-B",
    )
    warehouse = _create_warehouse(
        db_session, name="Surat Boundary Hub", code="SUR-02"
    )
    inventory = _create_inventory(
        db_session,
        product_id=product.id,
        warehouse_id=warehouse.id,
        total_quantity=10,
        reserved_quantity=2,
    )

    user = User(
        full_name="Boundary Test User",
        email="boundary.test@leasyt.example",
        password_hash="test-only-password-hash",
    )
    db_session.add(user)
    db_session.flush()

    rental_start = date.today() + timedelta(days=5)
    rental_end = rental_start + timedelta(days=2)

    order = Order(
        order_reference="TEST-RESERVATION-002",
        user_id=user.id,
        payment_method=PaymentMethod.UPI,
    )
    db_session.add(order)
    db_session.flush()

    order_item = OrderItem(
        order_id=order.id,
        product_id=product.id,
        product_name_snapshot="Sony FX3 Boundary",
        product_sku_snapshot="CAM-SONY-FX3-B",
        category_name_snapshot=category.name,
        daily_rental_price_snapshot=Decimal("100.00"),
        rental_start_date=rental_start,
        rental_duration_days=3,
        rental_end_date=rental_end,
        quantity=3,
    )
    db_session.add(order_item)
    db_session.flush()

    db_session.add(
        InventoryReservation(
            inventory_id=inventory.id,
            order_item_id=order_item.id,
            quantity=3,
            rental_start_date=rental_start,
            rental_end_date=rental_end,
            status=ReservationStatus.ACTIVE,
        )
    )
    db_session.commit()

    response = client.patch(
        f"/api/v1/admin/inventory/{inventory.id}",
        json={"total_quantity": 5},
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["total_quantity"] == 5
    assert response.json()["reserved_quantity"] == 2
    assert response.json()["available_quantity"] == 3

    db_session.expire_all()
    updated = db_session.get(Inventory, inventory.id)
    assert updated is not None
    assert updated.total_quantity == 5
    assert updated.reserved_quantity == 2

def test_update_inventory_reserved_lte_total_integrity_error_returns_409_and_rolls_back(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    headers = _auth_headers_for_role(
        client,
        db_session,
        email="patch.constraint.409@leasyt.example",
        role_names=["super_admin"],
    )
    category = _create_category(db_session)
    product = _create_product(
        db_session,
        category_id=category.id,
        name="RED Komodo",
        slug="red-komodo",
        sku="CAM-RED-KMD",
    )
    warehouse = _create_warehouse(db_session, name="Indore Hub", code="IDR-01")
    inventory = _create_inventory(
        db_session,
        product_id=product.id,
        warehouse_id=warehouse.id,
        total_quantity=10,
        reserved_quantity=3,
    )

    original_commit = Session.commit

    def _commit_with_reserved_lte_total_error(self: Session) -> None:
        if any(isinstance(obj, Inventory) for obj in self.dirty):
            raise IntegrityError(
                "UPDATE inventory SET total_quantity=? ...",
                {},
                Exception("CHECK constraint failed: ck_inventory_reserved_lte_total"),
            )
        original_commit(self)

    monkeypatch.setattr(Session, "commit", _commit_with_reserved_lte_total_error)

    response = client.patch(
        f"/api/v1/admin/inventory/{inventory.id}",
        json={"total_quantity": 5},
        headers=headers,
    )

    assert response.status_code == 409
    detail = response.json()["detail"]
    assert detail == "Total quantity cannot be less than reserved quantity."
    assert "UPDATE inventory" not in detail
    assert "ck_inventory_reserved_lte_total" not in detail

    db_session.expire_all()
    unchanged = db_session.scalar(select(Inventory).where(Inventory.id == inventory.id))
    assert unchanged is not None
    assert unchanged.total_quantity == 10
    assert unchanged.reserved_quantity == 3


def test_update_inventory_unrelated_integrity_error_returns_500_and_rolls_back(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    headers = _auth_headers_for_role(
        client,
        db_session,
        email="patch.unrelated.500@leasyt.example",
        role_names=["warehouse_ops"],
    )
    category = _create_category(db_session)
    product = _create_product(
        db_session,
        category_id=category.id,
        name="ARRI Alexa Mini",
        slug="arri-alexa-mini",
        sku="CAM-ARR-AM",
    )
    warehouse = _create_warehouse(db_session, name="Lucknow Hub", code="LKO-01")
    inventory = _create_inventory(
        db_session,
        product_id=product.id,
        warehouse_id=warehouse.id,
        total_quantity=10,
        reserved_quantity=3,
    )

    original_commit = Session.commit

    def _commit_with_unrelated_error(self: Session) -> None:
        if any(isinstance(obj, Inventory) for obj in self.dirty):
            raise IntegrityError(
                "UPDATE inventory SET total_quantity=? ...",
                {},
                Exception("FOREIGN KEY constraint failed"),
            )
        original_commit(self)

    monkeypatch.setattr(Session, "commit", _commit_with_unrelated_error)

    response = client.patch(
        f"/api/v1/admin/inventory/{inventory.id}",
        json={"total_quantity": 12},
        headers=headers,
    )

    assert response.status_code == 500
    detail = response.json()["detail"]
    assert detail == "Database error while updating inventory record."
    assert "UPDATE inventory" not in detail
    assert "FOREIGN KEY" not in detail

    db_session.expire_all()
    unchanged = db_session.scalar(select(Inventory).where(Inventory.id == inventory.id))
    assert unchanged is not None
    assert unchanged.total_quantity == 10
    assert unchanged.reserved_quantity == 3


def test_update_inventory_cannot_modify_reserved_product_or_warehouse(
    client: TestClient, db_session: Session
) -> None:
    headers = _auth_headers_for_role(
        client,
        db_session,
        email="patch.immutable@leasyt.example",
        role_names=["super_admin"],
    )
    category = _create_category(db_session)
    product_1 = _create_product(
        db_session,
        category_id=category.id,
        name="Sony FX6",
        slug="sony-fx6",
        sku="CAM-SONY-FX6",
    )
    product_2 = _create_product(
        db_session,
        category_id=category.id,
        name="Sony FX9",
        slug="sony-fx9",
        sku="CAM-SONY-FX9",
    )
    warehouse_1 = _create_warehouse(db_session, name="Primary Hub", code="PRI-01")
    warehouse_2 = _create_warehouse(db_session, name="Secondary Hub", code="SEC-01")
    inventory = _create_inventory(
        db_session,
        product_id=product_1.id,
        warehouse_id=warehouse_1.id,
        total_quantity=10,
        reserved_quantity=3,
    )

    rejected_payloads = [
        {
            "reserved_quantity": 0,
            "product_id": product_2.id,
            "warehouse_id": warehouse_2.id,
        },
        {"total_quantity": 12, "reserved_quantity": 0},
        {"total_quantity": 12, "product_id": product_2.id},
        {"total_quantity": 12, "warehouse_id": warehouse_2.id},
        {
            "total_quantity": 12,
            "reserved_quantity": 0,
            "product_id": product_2.id,
            "warehouse_id": warehouse_2.id,
        },
    ]

    for payload in rejected_payloads:
        response = client.patch(
            f"/api/v1/admin/inventory/{inventory.id}",
            json=payload,
            headers=headers,
        )
        assert response.status_code == 422

    db_session.expire_all()
    persisted = db_session.scalar(select(Inventory).where(Inventory.id == inventory.id))
    assert persisted is not None
    assert persisted.product_id == product_1.id
    assert persisted.warehouse_id == warehouse_1.id
    assert persisted.reserved_quantity == 3
    assert persisted.total_quantity == 10