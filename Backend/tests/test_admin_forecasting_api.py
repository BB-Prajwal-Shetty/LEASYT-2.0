from __future__ import annotations

from collections.abc import Generator
from datetime import date, timedelta
from decimal import Decimal
import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.core import security
from app.database.base import Base
from app.database.connection import get_db
from app.main import app
from app.models import (
    Category,
    Inventory,
    InventoryReservation,
    Order,
    OrderItem,
    OrderStatus,
    Payment,
    PaymentMethod,
    PaymentStatus,
    Product,
    ReservationStatus,
    User,
    Warehouse,
)
from app.models.admin import AdminRole, AdminUser

ADMIN_FORECASTING_PREFIX = "/api/v1/admin/forecasting"
ADMIN_PRICING_PREFIX = "/api/v1/admin/pricing-insights"
PUBLIC_PRODUCTS_PREFIX = "/api/v1/products"

TEST_JWT_SECRET = "test-only-jwt-secret-key-for-leasyt-forecast-api-32bytes"
TEST_JWT_ALGORITHM = "HS256"
TEST_ACCESS_TOKEN_EXPIRE_MINUTES = 30
DEFAULT_ADMIN_PASSWORD = "AdminStrongPassword123!"
DEFAULT_CUSTOMER_PASSWORD = "CustomerStrongPassword123!"
DEFAULT_PAYMENT_METHOD = next(iter(PaymentMethod))

AS_OF_DATE = date(2026, 6, 30)
MISSING_UUID = "00000000-0000-4000-8000-000000000999"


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
def test_engine() -> Generator[Engine, None, None]:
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
    return sessionmaker(bind=test_engine, autocommit=False, autoflush=False)


@pytest.fixture()
def db_session(db_session_factory: sessionmaker[Session]) -> Generator[Session, None, None]:
    session = db_session_factory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(db_session_factory: sessionmaker[Session]) -> Generator[TestClient, None, None]:
    def _override_get_db() -> Generator[Session, None, None]:
        db = db_session_factory()
        try:
            yield db
        finally:
            db.close()

    previous = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = _override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        if previous is None:
            app.dependency_overrides.pop(get_db, None)
        else:
            app.dependency_overrides[get_db] = previous


def _create_role(db_session: Session, name: str) -> AdminRole:
    role = db_session.scalar(select(AdminRole).where(AdminRole.name == name))
    if role is not None:
        return role
    role = AdminRole(name=name)
    db_session.add(role)
    db_session.commit()
    db_session.refresh(role)
    return role


def _auth_headers_for_admin(
    client: TestClient,
    db_session: Session,
    *,
    email: str,
    role_names: list[str],
) -> dict[str, str]:
    roles = [_create_role(db_session, name) for name in role_names]
    admin = AdminUser(
        full_name="Priya Nair",
        email=email,
        password_hash=security.hash_password(DEFAULT_ADMIN_PASSWORD),
        is_active=True,
        roles=roles,
    )
    db_session.add(admin)
    db_session.commit()
    login = client.post(
        "/api/v1/admin/auth/login",
        json={"email": email, "password": DEFAULT_ADMIN_PASSWORD},
    )
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def _register_customer_headers(
    client: TestClient,
    db_session: Session,
    *,
    email: str = "cust.forecast.api@leasyt.example",
) -> tuple[dict[str, str], User]:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Aarav Sharma",
            "email": email,
            "password": DEFAULT_CUSTOMER_PASSWORD,
        },
    )
    assert reg.status_code in (200, 201)
    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": DEFAULT_CUSTOMER_PASSWORD},
    )
    assert login.status_code == 200
    user = db_session.scalar(select(User).where(User.email == email))
    assert user is not None
    return {"Authorization": f"Bearer {login.json()['access_token']}"}, user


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


def _create_product(
    db_session: Session,
    *,
    category: Category,
    name: str,
    slug: str,
    sku: str,
    description: str | None = None,
    daily_rental_price: Decimal = Decimal("500.00"),
    is_active: bool = True,
) -> Product:
    product = Product(
        category_id=category.id,
        name=name,
        slug=slug,
        sku=sku,
        description=description,
        daily_rental_price=daily_rental_price,
        security_deposit=Decimal("2000.00"),
        is_active=is_active,
    )
    db_session.add(product)
    db_session.commit()
    db_session.refresh(product)
    return product


def _create_warehouse_inventory(
    db_session: Session,
    *,
    product: Product,
    total_quantity: int,
    reserved_quantity: int = 0,
    code: str = "BLR-HUB-1",
) -> Inventory:
    warehouse = Warehouse(
        name=f"Hub {code}",
        code=code,
        address="100 Feet Road",
        locality="Indiranagar",
        city="Bengaluru",
        state="Karnataka",
        postal_code="560038",
        is_active=True,
    )
    db_session.add(warehouse)
    db_session.flush()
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


def _seed_orders(
    db_session: Session,
    *,
    user: User,
    product: Product,
    days_ago_and_qty: list[tuple[int, int]],
    prefix: str,
    status: OrderStatus = OrderStatus.DELIVERED,
) -> tuple[Order, OrderItem]:
    last_order: Order | None = None
    last_item: OrderItem | None = None
    for idx, (days_ago, qty) in enumerate(days_ago_and_qty, start=1):
        start_day = AS_OF_DATE - timedelta(days=days_ago)
        order = Order(
            order_reference=f"{prefix}-{idx:03d}",
            user_id=user.id,
            status=status,
            payment_method=DEFAULT_PAYMENT_METHOD,
            rental_subtotal=product.daily_rental_price * qty,
            estimated_total=product.daily_rental_price * qty,
        )
        db_session.add(order)
        db_session.flush()
        item = OrderItem(
            order_id=order.id,
            product_id=product.id,
            product_name_snapshot=product.name,
            product_sku_snapshot=product.sku,
            category_name_snapshot=product.category.name,
            daily_rental_price_snapshot=product.daily_rental_price,
            security_deposit_snapshot=product.security_deposit,
            rental_start_date=start_day,
            rental_duration_days=2,
            rental_end_date=start_day + timedelta(days=1),
            quantity=qty,
        )
        db_session.add(item)
        last_order = order
        last_item = item
    db_session.commit()
    assert last_order is not None and last_item is not None
    return last_order, last_item


# --- Authentication & RBAC Tests ---


def test_forecasting_endpoints_reject_unauthenticated_and_non_super_admin(
    client: TestClient,
    db_session: Session,
) -> None:
    endpoints = (
        f"{ADMIN_FORECASTING_PREFIX}/products",
        f"{ADMIN_FORECASTING_PREFIX}/products/{MISSING_UUID}",
        f"{ADMIN_FORECASTING_PREFIX}/categories",
        f"{ADMIN_FORECASTING_PREFIX}/categories/{MISSING_UUID}",
    )

    for url in endpoints:
        assert client.get(url).status_code == 401

    customer_headers, _ = _register_customer_headers(client, db_session)
    for url in endpoints:
        assert client.get(url, headers=customer_headers).status_code == 401

    for forbidden_role in ("warehouse_ops", "support"):
        role_headers = _auth_headers_for_admin(
            client,
            db_session,
            email=f"{forbidden_role}.forecast@leasyt.example",
            role_names=[forbidden_role],
        )
        for url in endpoints:
            assert client.get(url, headers=role_headers).status_code == 403


# --- Product & Category Forecasting API Tests ---


def test_forecasting_endpoints_success_daily_weekly_and_insufficient_data(
    client: TestClient,
    db_session: Session,
) -> None:
    admin_headers = _auth_headers_for_admin(
        client,
        db_session,
        email="super.forecast@leasyt.example",
        role_names=["super_admin"],
    )
    _, user = _register_customer_headers(client, db_session, email="hist.forecast@leasyt.example")

    gadgets = _create_category(db_session, name="Gadgets", slug="gadgets", is_active=True)
    inactive_cat = _create_category(db_session, name="Legacy", slug="legacy", is_active=False)

    drone = _create_product(
        db_session,
        category=gadgets,
        name="Alpha Drone",
        slug="alpha-drone",
        sku="GAD-DRN-1",
        daily_rental_price=Decimal("800.00"),
    )
    mic = _create_product(
        db_session,
        category=gadgets,
        name="Beta Mic",
        slug="beta-mic",
        sku="GAD-MIC-1",
        daily_rental_price=Decimal("200.00"),
    )
    inactive_prod = _create_product(
        db_session,
        category=gadgets,
        name="Archived Lens",
        slug="archived-lens",
        sku="GAD-LNS-0",
        is_active=False,
    )
    _create_warehouse_inventory(db_session, product=drone, total_quantity=2, code="BLR-1")
    _create_warehouse_inventory(db_session, product=mic, total_quantity=10, code="BLR-2")

    _seed_orders(
        db_session,
        user=user,
        product=drone,
        days_ago_and_qty=[(24, 2), (17, 2), (10, 2), (3, 2)],
        prefix="ORD-F-DRN",
    )
    # Cancelled and future orders must not leak into forecasts
    _seed_orders(
        db_session,
        user=user,
        product=drone,
        days_ago_and_qty=[(2, 9)],
        prefix="ORD-F-CANC",
        status=OrderStatus.CANCELLED,
    )
    _seed_orders(
        db_session,
        user=user,
        product=drone,
        days_ago_and_qty=[(-3, 9)],
        prefix="ORD-F-FUT",
        status=OrderStatus.CONFIRMED,
    )

    # Single product daily forecast
    prod_res = client.get(
        f"{ADMIN_FORECASTING_PREFIX}/products/{drone.id}",
        params={"as_of_date": AS_OF_DATE.isoformat(), "interval": "daily", "horizon_periods": 7},
        headers=admin_headers,
    )
    assert prod_res.status_code == 200
    prod_data = prod_res.json()
    assert prod_data["product_id"] == drone.id
    assert prod_data["status"] == "ok"
    assert prod_data["method"] == "seasonal_naive_weekly"
    assert prod_data["data_source"] == "database_history"
    assert prod_data["is_simulated"] is False
    assert prod_data["total_units_demanded"] == 8
    assert prod_data["total_orders"] == 4
    assert prod_data["current_available_stock"] == 2
    assert len(prod_data["forecast_periods"]) == 7

    # Deterministic repeat call
    prod_res_2 = client.get(
        f"{ADMIN_FORECASTING_PREFIX}/products/{drone.id}",
        params={"as_of_date": AS_OF_DATE.isoformat(), "interval": "daily", "horizon_periods": 7},
        headers=admin_headers,
    )
    assert prod_res_2.status_code == 200
    assert prod_data == prod_res_2.json()

    # No customer PII exposed
    serialized = json.dumps(prod_data)
    for pii in ("hist.forecast@leasyt.example", "Aarav Sharma", user.id, "ORD-F-DRN"):
        assert pii not in serialized

    # Insufficient historical data for mic
    mic_res = client.get(
        f"{ADMIN_FORECASTING_PREFIX}/products/{mic.id}",
        params={"as_of_date": AS_OF_DATE.isoformat()},
        headers=admin_headers,
    )
    assert mic_res.status_code == 200
    mic_data = mic_res.json()
    assert mic_data["status"] == "insufficient_data"
    assert mic_data["is_sufficient_data"] is False
    assert mic_data["total_predicted_demand"] is None
    assert mic_data["forecast_periods"] == []
    assert mic_data["planning_signal"] == "insufficient_data"

    # List active products (excludes inactive_prod) vs active_only=false
    list_active = client.get(
        f"{ADMIN_FORECASTING_PREFIX}/products",
        params={"as_of_date": AS_OF_DATE.isoformat()},
        headers=admin_headers,
    )
    assert list_active.status_code == 200
    assert list_active.json()["total"] == 2
    assert [i["product_id"] for i in list_active.json()["items"]] == [drone.id, mic.id]

    list_all = client.get(
        f"{ADMIN_FORECASTING_PREFIX}/products",
        params={"active_only": "false", "as_of_date": AS_OF_DATE.isoformat()},
        headers=admin_headers,
    )
    assert list_all.status_code == 200
    assert list_all.json()["total"] == 3
    assert inactive_prod.id in [i["product_id"] for i in list_all.json()["items"]]

    # Category weekly forecast & category list filtering
    cat_res = client.get(
        f"{ADMIN_FORECASTING_PREFIX}/categories/{gadgets.id}",
        params={
            "as_of_date": AS_OF_DATE.isoformat(),
            "interval": "weekly",
            "horizon_periods": 4,
            "lookback_periods": 28,
        },
        headers=admin_headers,
    )
    assert cat_res.status_code == 200
    cat_data = cat_res.json()
    assert cat_data["category_id"] == gadgets.id
    assert cat_data["status"] == "ok"
    assert cat_data["method"] == "trailing_moving_average"
    assert cat_data["total_units_demanded"] == 8
    assert len(cat_data["forecast_periods"]) == 4

    cat_list_active = client.get(
        f"{ADMIN_FORECASTING_PREFIX}/categories",
        params={"as_of_date": AS_OF_DATE.isoformat()},
        headers=admin_headers,
    )
    assert cat_list_active.status_code == 200
    assert [c["category_id"] for c in cat_list_active.json()["items"]] == [gadgets.id]

    cat_list_all = client.get(
        f"{ADMIN_FORECASTING_PREFIX}/categories",
        params={"active_only": "false", "as_of_date": AS_OF_DATE.isoformat()},
        headers=admin_headers,
    )
    assert cat_list_all.status_code == 200
    assert {c["category_id"] for c in cat_list_all.json()["items"]} == {
        gadgets.id,
        inactive_cat.id,
    }


def test_forecasting_endpoints_missing_targets_and_invalid_inputs(
    client: TestClient,
    db_session: Session,
) -> None:
    admin_headers = _auth_headers_for_admin(
        client,
        db_session,
        email="val.forecast@leasyt.example",
        role_names=["super_admin"],
    )
    category = _create_category(db_session, name="Books", slug="books")
    product = _create_product(
        db_session,
        category=category,
        name="Python Book",
        slug="python-book",
        sku="BK-PY-1",
    )

    assert (
        client.get(f"{ADMIN_FORECASTING_PREFIX}/products/{MISSING_UUID}", headers=admin_headers).status_code
        == 404
    )
    assert (
        client.get(f"{ADMIN_FORECASTING_PREFIX}/categories/{MISSING_UUID}", headers=admin_headers).status_code
        == 404
    )

    for bad_uuid in ("not-a-uuid", "00000000-0000-4000-8000-00000000000A"):
        assert (
            client.get(f"{ADMIN_FORECASTING_PREFIX}/products/{bad_uuid}", headers=admin_headers).status_code
            == 422
        )
        assert (
            client.get(f"{ADMIN_FORECASTING_PREFIX}/categories/{bad_uuid}", headers=admin_headers).status_code
            == 422
        )

    future_day = (date.today() + timedelta(days=2)).isoformat()
    invalid_queries = (
        {"as_of_date": future_day},
        {"interval": "monthly"},
        {"horizon_periods": 0},
        {"horizon_periods": 91},
        {"lookback_periods": 0},
        {"lookback_periods": 366},
        {"interval": "weekly", "horizon_periods": 27},
        {"interval": "weekly", "lookback_periods": 53},
    )
    for params in invalid_queries:
        assert (
            client.get(
                f"{ADMIN_FORECASTING_PREFIX}/products/{product.id}",
                params=params,
                headers=admin_headers,
            ).status_code
            == 422
        )
        assert (
            client.get(
                f"{ADMIN_FORECASTING_PREFIX}/categories/{category.id}",
                params=params,
                headers=admin_headers,
            ).status_code
            == 422
        )


# --- Cross-Feature Phase 7 Integration & Read-Only Safety Verification ---


def test_phase7_all_three_ml_apis_coherent_and_read_only(
    client: TestClient,
    db_session: Session,
) -> None:
    admin_headers = _auth_headers_for_admin(
        client,
        db_session,
        email="phase7.verify@leasyt.example",
        role_names=["super_admin"],
    )
    _, user = _register_customer_headers(client, db_session, email="phase7.cust@leasyt.example")

    gadgets = _create_category(db_session, name="Gadgets", slug="gadgets")
    src = _create_product(
        db_session,
        category=gadgets,
        name="Sony 4K Mirrorless Camera",
        slug="sony-4k-mirrorless-camera",
        sku="GAD-CAM-1",
        description="Full frame 4K mirrorless camera for Bengaluru shoots.",
        daily_rental_price=Decimal("800.00"),
    )
    peer = _create_product(
        db_session,
        category=gadgets,
        name="Canon 4K Mirrorless Camera",
        slug="canon-4k-mirrorless-camera",
        sku="GAD-CAM-2",
        description="Full frame 4K mirrorless camera body for events.",
        daily_rental_price=Decimal("780.00"),
    )
    inv_src = _create_warehouse_inventory(db_session, product=src, total_quantity=2, code="BLR-P1")
    _create_warehouse_inventory(db_session, product=peer, total_quantity=5, code="BLR-P2")

    order, order_item = _seed_orders(
        db_session,
        user=user,
        product=src,
        days_ago_and_qty=[(12, 3), (8, 3), (4, 3)],
        prefix="ORD-P7",
    )
    reservation = InventoryReservation(
        inventory_id=inv_src.id,
        order_item_id=order_item.id,
        quantity=1,
        rental_start_date=AS_OF_DATE + timedelta(days=3),
        rental_end_date=AS_OF_DATE + timedelta(days=4),
        status=ReservationStatus.ACTIVE,
    )
    payment = Payment(
        order_id=order.id,
        payment_method=DEFAULT_PAYMENT_METHOD,
        status=PaymentStatus.INITIATED,
        amount=order.estimated_total,
        currency="INR",
    )
    db_session.add_all([reservation, payment])
    db_session.commit()

    # 1. Public product recommendations
    rec_res = client.get(f"{PUBLIC_PRODUCTS_PREFIX}/{src.id}/recommendations")
    assert rec_res.status_code == 200
    assert [item["product"]["id"] for item in rec_res.json()["items"]] == [peer.id]

    # 2. Admin demand forecast
    fc_res = client.get(
        f"{ADMIN_FORECASTING_PREFIX}/products/{src.id}",
        params={"as_of_date": AS_OF_DATE.isoformat(), "lookback_periods": 14, "horizon_periods": 7},
        headers=admin_headers,
    )
    assert fc_res.status_code == 200
    assert fc_res.json()["status"] == "ok"
    assert fc_res.json()["planning_signal"] == "plan_additional_stock"

    # 3. Admin pricing insight
    pr_res = client.get(
        f"{ADMIN_PRICING_PREFIX}/products/{src.id}",
        params={"as_of_date": AS_OF_DATE.isoformat(), "lookback_periods": 14, "horizon_periods": 7},
        headers=admin_headers,
    )
    assert pr_res.status_code == 200
    assert pr_res.json()["insight"] == "PRICE_REVIEW_UPWARD"
    assert pr_res.json()["suggested_daily_price"] == "880.00"
    assert pr_res.json()["price_modified"] is False

    # Verify zero mutations across products, inventory, reservations, orders, and payments
    db_session.expire_all()
    assert db_session.scalar(select(Product.daily_rental_price).where(Product.id == src.id)) == Decimal("800.00")
    assert db_session.scalar(select(Inventory.total_quantity).where(Inventory.id == inv_src.id)) == 2
    assert db_session.scalar(select(InventoryReservation.status).where(InventoryReservation.id == reservation.id)) == ReservationStatus.ACTIVE
    assert db_session.scalar(select(Payment.status).where(Payment.id == payment.id)) == PaymentStatus.INITIATED