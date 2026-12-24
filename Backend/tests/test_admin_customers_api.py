from collections.abc import Generator
from datetime import datetime, timedelta, timezone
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
    Order,
    OrderItem,
    OrderStatus,
    PaymentMethod,
    User,
    UserAddress,
)
from app.models.admin import AdminRole, AdminUser

ADMIN_CUSTOMERS_PREFIX = "/api/v1/admin/customers"
TEST_JWT_SECRET = "test-only-jwt-secret-key-for-leasyt-admin-customers-32bytes"
TEST_JWT_ALGORITHM = "HS256"
TEST_ACCESS_TOKEN_EXPIRE_MINUTES = 30
ADMIN_PASSWORD = "AdminStrongPassword123!"
CUSTOMER_PASSWORD = "CustomerStrongPassword123!"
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
    factory = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    try:
        yield factory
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

    previous = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        if previous is not None:
            app.dependency_overrides[get_db] = previous
        else:
            app.dependency_overrides.pop(get_db, None)


def _create_role(db_session: Session, name: str) -> AdminRole:
    role = db_session.scalar(select(AdminRole).where(AdminRole.name == name))
    if role is not None:
        return role
    role = AdminRole(name=name)
    db_session.add(role)
    db_session.commit()
    db_session.refresh(role)
    return role


def _login_admin(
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
        password_hash=security.hash_password(ADMIN_PASSWORD),
        is_active=True,
        roles=roles,
    )
    db_session.add(admin)
    db_session.commit()

    res = client.post(
        "/api/v1/admin/auth/login",
        json={"email": email, "password": ADMIN_PASSWORD},
    )
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def _create_customer(
    db_session: Session,
    *,
    full_name: str,
    email: str,
    phone: str | None = None,
    is_active: bool = True,
    created_at: datetime | None = None,
) -> User:
    ts = created_at or datetime.now(timezone.utc)
    user = User(
        full_name=full_name,
        email=email,
        phone=phone,
        password_hash=security.hash_password(CUSTOMER_PASSWORD),
        is_active=is_active,
        email_verified=False,
        created_at=ts,
        updated_at=ts,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


# --- Authentication & RBAC ---


def test_admin_customers_require_authentication(client: TestClient) -> None:
    assert client.get(ADMIN_CUSTOMERS_PREFIX).status_code == 401
    assert client.get(f"{ADMIN_CUSTOMERS_PREFIX}/cust-1").status_code == 401


def test_admin_customers_reject_unrelated_role_and_allow_super_admin_and_warehouse_ops(
    client: TestClient,
    db_session: Session,
) -> None:
    support_headers = _login_admin(
        client,
        db_session,
        email="support@leasyt.example",
        role_names=["support"],
    )
    ops_headers = _login_admin(
        client,
        db_session,
        email="ops@leasyt.example",
        role_names=["warehouse_ops"],
    )
    super_headers = _login_admin(
        client,
        db_session,
        email="super@leasyt.example",
        role_names=["super_admin"],
    )
    customer = _create_customer(
        db_session,
        full_name="Aarav Sharma",
        email="aarav@leasyt.example",
    )

    assert client.get(ADMIN_CUSTOMERS_PREFIX, headers=support_headers).status_code == 403
    assert (
        client.get(
            f"{ADMIN_CUSTOMERS_PREFIX}/{customer.id}",
            headers=support_headers,
        ).status_code
        == 403
    )

    for headers in (ops_headers, super_headers):
        assert client.get(ADMIN_CUSTOMERS_PREFIX, headers=headers).status_code == 200
        assert (
            client.get(
                f"{ADMIN_CUSTOMERS_PREFIX}/{customer.id}",
                headers=headers,
            ).status_code
            == 200
        )


# --- Listing, Search, Filtering & Pagination ---


def test_list_admin_customers_search_filter_pagination_and_no_secrets(
    client: TestClient,
    db_session: Session,
) -> None:
    headers = _login_admin(
        client,
        db_session,
        email="list.super@leasyt.example",
        role_names=["super_admin"],
    )
    t0 = datetime(2026, 12, 1, 10, 0, 0, tzinfo=timezone.utc)
    c1 = _create_customer(
        db_session,
        full_name="Aarav Sharma",
        email="aarav@leasyt.example",
        phone="9876543210",
        is_active=True,
        created_at=t0,
    )
    c2 = _create_customer(
        db_session,
        full_name="Diya Rao",
        email="diya.rao@leasyt.example",
        phone="9123456789",
        is_active=False,
        created_at=t0 + timedelta(hours=1),
    )
    c3 = _create_customer(
        db_session,
        full_name="Kabir Menon",
        email="kabir@leasyt.example",
        phone="9988776655",
        is_active=True,
        created_at=t0 + timedelta(hours=2),
    )

    db_session.add(
        Order(
            order_reference="ORD-CUST-1",
            user_id=c1.id,
            status=OrderStatus.PENDING,
            payment_method=DEFAULT_PAYMENT_METHOD,
            rental_subtotal=Decimal("500.00"),
            discount_amount=Decimal("0.00"),
            delivery_fee=Decimal("0.00"),
            security_deposit=Decimal("0.00"),
            estimated_total=Decimal("500.00"),
        )
    )
    db_session.commit()

    list_res = client.get(ADMIN_CUSTOMERS_PREFIX, headers=headers)
    assert list_res.status_code == 200
    data = list_res.json()
    assert data["total"] == 3
    assert [i["id"] for i in data["items"]] == [c3.id, c2.id, c1.id]
    assert data["items"][2]["order_count"] == 1
    assert "password" not in list_res.text
    assert "password_hash" not in list_res.text
    assert c1.password_hash not in list_res.text

    assert [
        i["id"]
        for i in client.get(
            ADMIN_CUSTOMERS_PREFIX,
            params={"search": "diya"},
            headers=headers,
        ).json()["items"]
    ] == [c2.id]
    assert [
        i["id"]
        for i in client.get(
            ADMIN_CUSTOMERS_PREFIX,
            params={"search": "kabir@leasyt"},
            headers=headers,
        ).json()["items"]
    ] == [c3.id]
    assert [
        i["id"]
        for i in client.get(
            ADMIN_CUSTOMERS_PREFIX,
            params={"search": "987654"},
            headers=headers,
        ).json()["items"]
    ] == [c1.id]

    active_res = client.get(
        ADMIN_CUSTOMERS_PREFIX,
        params={"is_active": "false"},
        headers=headers,
    )
    assert active_res.status_code == 200
    assert [i["id"] for i in active_res.json()["items"]] == [c2.id]

    page_res = client.get(
        ADMIN_CUSTOMERS_PREFIX,
        params={"offset": 1, "limit": 1},
        headers=headers,
    )
    assert page_res.status_code == 200
    assert page_res.json()["total"] == 3
    assert [i["id"] for i in page_res.json()["items"]] == [c2.id]

    for bad_params in ({"offset": -1}, {"limit": 0}, {"limit": 51}):
        assert (
            client.get(
                ADMIN_CUSTOMERS_PREFIX,
                params=bad_params,
                headers=headers,
            ).status_code
            == 422
        )


# --- Detail Retrieval, Bounded Orders & Regression Protection ---


def test_get_admin_customer_detail_bounds_orders_and_protects_secrets(
    client: TestClient,
    db_session: Session,
) -> None:
    headers = _login_admin(
        client,
        db_session,
        email="detail.super@leasyt.example",
        role_names=["super_admin"],
    )
    customer = _create_customer(
        db_session,
        full_name="Ananya Rao",
        email="ananya@leasyt.example",
        phone="9876543210",
    )
    addr_secondary = UserAddress(
        user_id=customer.id,
        full_name="Ananya Rao",
        phone="9876543210",
        address_line_1="100 Feet Road",
        locality="Indiranagar",
        city="Bengaluru",
        state="Karnataka",
        postal_code="560038",
        is_default=False,
    )
    addr_default = UserAddress(
        user_id=customer.id,
        full_name="Ananya Rao",
        phone="9876543210",
        address_line_1="24th Main, Sector 1",
        locality="HSR Layout",
        city="Bengaluru",
        state="Karnataka",
        postal_code="560102",
        is_default=True,
    )
    db_session.add_all([addr_secondary, addr_default])

    base_time = datetime(2026, 12, 1, 10, 0, 0, tzinfo=timezone.utc)
    rental_start = base_time.date()
    rental_duration_days = 2
    rental_end = rental_start + timedelta(days=rental_duration_days - 1)

    for idx in range(12):
        order = Order(
            order_reference=f"ORD-ANANYA-{idx:02d}",
            user_id=customer.id,
            status=OrderStatus.DELIVERED,
            payment_method=DEFAULT_PAYMENT_METHOD,
            rental_subtotal=Decimal("400.00"),
            discount_amount=Decimal("0.00"),
            delivery_fee=Decimal("50.00"),
            security_deposit=Decimal("1000.00"),
            estimated_total=Decimal("1450.00"),
            created_at=base_time + timedelta(minutes=idx),
            updated_at=base_time + timedelta(minutes=idx),
        )
        db_session.add(order)
        db_session.flush()
        db_session.add(
            OrderItem(
                order_id=order.id,
                product_id=None,
                product_name_snapshot="Sony A7 IV",
                product_sku_snapshot="CAM-SONY-A7IV",
                category_name_snapshot="Cameras",
                daily_rental_price_snapshot=Decimal("100.00"),
                security_deposit_snapshot=Decimal("500.00"),
                rental_start_date=rental_start,
                rental_duration_days=rental_duration_days,
                rental_end_date=rental_end,
                quantity=2,
            )
        )
    db_session.commit()

    res = client.get(f"{ADMIN_CUSTOMERS_PREFIX}/{customer.id}", headers=headers)
    assert res.status_code == 200
    data = res.json()
    assert data["id"] == customer.id
    assert data["email"] == "ananya@leasyt.example"
    assert data["order_count"] == 12
    assert [a["id"] for a in data["addresses"]] == [addr_default.id, addr_secondary.id]
    assert len(data["orders"]) == 10
    assert data["orders"][0]["order_reference"] == "ORD-ANANYA-11"
    assert data["orders"][0]["item_count"] == 2
    assert "password" not in res.text
    assert "password_hash" not in res.text
    assert customer.password_hash not in res.text

    assert (
        client.get(
            f"{ADMIN_CUSTOMERS_PREFIX}/nonexistent-id",
            headers=headers,
        ).status_code
        == 404
    )


def test_customer_auth_and_addresses_remain_unaffected(
    client: TestClient,
    db_session: Session,
) -> None:
    _create_customer(
        db_session,
        full_name="Meera Krishnan",
        email="meera@leasyt.example",
    )
    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": "meera@leasyt.example", "password": CUSTOMER_PASSWORD},
    )
    assert login_res.status_code == 200
    cust_headers = {"Authorization": f"Bearer {login_res.json()['access_token']}"}

    assert client.get("/api/v1/auth/me", headers=cust_headers).status_code == 200
    assert client.get("/api/v1/addresses", headers=cust_headers).status_code == 200
