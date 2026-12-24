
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
from app.models.admin import AdminRole, AdminUser
from app.models.category import Category
from app.models.settings import (
    CategoryDepositSetting,
    DeliverySettings,
    NotificationPreference,
    RentalSettings,
    StoreSettings,
)
from app.services.admin_auth_service import create_admin_access_token

SETTINGS_PREFIX = "/api/v1/admin/settings"
TEST_JWT_SECRET = "test-only-jwt-secret-key-for-leasyt-admin-settings-32bytes"
TEST_JWT_ALGORITHM = "HS256"
TEST_ACCESS_TOKEN_EXPIRE_MINUTES = 30
ADMIN_PASSWORD = "AdminStrongPassword123!"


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


def _create_admin_with_headers(
    db_session: Session,
    *,
    email: str,
    role_names: list[str],
    is_active: bool = True,
) -> tuple[AdminUser, dict[str, str]]:
    roles = [_create_role(db_session, name) for name in role_names]

    admin = AdminUser(
        full_name="Priya Nair",
        email=email,
        password_hash=security.hash_password(ADMIN_PASSWORD),
        is_active=is_active,
        roles=roles,
    )
    db_session.add(admin)
    db_session.commit()
    db_session.refresh(admin)

    headers = {
        "Authorization": f"Bearer {create_admin_access_token(admin)}"
    }
    return admin, headers


def _create_category(
    db_session: Session,
    *,
    name: str = "Cameras",
    slug: str = "cameras",
) -> Category:
    category = Category(name=name, slug=slug, is_active=True)
    db_session.add(category)
    db_session.commit()
    db_session.refresh(category)
    return category


def test_settings_require_authentication(client: TestClient) -> None:
    assert client.get(f"{SETTINGS_PREFIX}/store").status_code == 401
    assert client.put(f"{SETTINGS_PREFIX}/store", json={}).status_code == 401

    assert client.get(f"{SETTINGS_PREFIX}/delivery").status_code == 401
    assert client.put(f"{SETTINGS_PREFIX}/delivery", json={}).status_code == 401

    assert client.get(f"{SETTINGS_PREFIX}/rental").status_code == 401
    assert client.put(f"{SETTINGS_PREFIX}/rental", json={}).status_code == 401

    assert client.get(f"{SETTINGS_PREFIX}/category-deposits").status_code == 401
    assert (
        client.put(
            f"{SETTINGS_PREFIX}/category-deposits/cat-1",
            json={"security_deposit": "100.00"},
        ).status_code
        == 401
    )

    assert client.get(f"{SETTINGS_PREFIX}/notifications").status_code == 401
    assert client.put(f"{SETTINGS_PREFIX}/notifications", json={}).status_code == 401

    invalid_headers = {"Authorization": "Bearer invalid-token"}
    assert (
        client.get(
            f"{SETTINGS_PREFIX}/store",
            headers=invalid_headers,
        ).status_code
        == 401
    )


def test_settings_reject_non_super_admin_roles(
    client: TestClient,
    db_session: Session,
) -> None:
    _, ops_headers = _create_admin_with_headers(
        db_session,
        email="ops.settings@leasyt.example",
        role_names=["warehouse_ops"],
    )
    _, viewer_headers = _create_admin_with_headers(
        db_session,
        email="viewer.settings@leasyt.example",
        role_names=["warehouse_viewer"],
    )

    for admin_headers in (ops_headers, viewer_headers):
        assert client.get(
            f"{SETTINGS_PREFIX}/store",
            headers=admin_headers,
        ).status_code == 403

        assert client.put(
            f"{SETTINGS_PREFIX}/store",
            json={},
            headers=admin_headers,
        ).status_code == 403

        assert client.get(
            f"{SETTINGS_PREFIX}/delivery",
            headers=admin_headers,
        ).status_code == 403

        assert client.get(
            f"{SETTINGS_PREFIX}/rental",
            headers=admin_headers,
        ).status_code == 403

        assert client.get(
            f"{SETTINGS_PREFIX}/category-deposits",
            headers=admin_headers,
        ).status_code == 403

        assert client.put(
            f"{SETTINGS_PREFIX}/category-deposits/cat-1",
            json={"security_deposit": "100.00"},
            headers=admin_headers,
        ).status_code == 403

        assert client.get(
            f"{SETTINGS_PREFIX}/notifications",
            headers=admin_headers,
        ).status_code == 403

        assert client.put(
            f"{SETTINGS_PREFIX}/notifications",
            json={
                "notify_new_orders": True,
                "notify_customer_requests": True,
            },
            headers=admin_headers,
        ).status_code == 403


def test_store_settings_defaults_update_and_validation(
    client: TestClient,
    db_session: Session,
) -> None:
    _, headers = _create_admin_with_headers(
        db_session,
        email="store.super@leasyt.example",
        role_names=["super_admin"],
    )

    default_res = client.get(f"{SETTINGS_PREFIX}/store", headers=headers)
    assert default_res.status_code == 200

    default_data = default_res.json()
    assert set(default_data.keys()) == {
        "id",
        "store_name",
        "support_email",
        "support_phone",
        "location",
    }
    assert "singleton_key" not in default_res.text

    second_get = client.get(f"{SETTINGS_PREFIX}/store", headers=headers)
    assert second_get.status_code == 200
    assert second_get.json()["id"] == default_data["id"]
    assert len(db_session.scalars(select(StoreSettings)).all()) == 1

    update_res = client.put(
        f"{SETTINGS_PREFIX}/store",
        json={
            "store_name": "  LEASYT Bengaluru  ",
            "support_email": "  CARE@LEASYT.IN  ",
            "support_phone": "  +918012345678  ",
            "location": "  Indiranagar, Bengaluru  ",
        },
        headers=headers,
    )
    assert update_res.status_code == 200

    updated = update_res.json()
    assert updated["id"] == default_data["id"]
    assert updated["store_name"] == "LEASYT Bengaluru"
    assert updated["support_email"] == "care@leasyt.in"
    assert updated["support_phone"] == "+918012345678"
    assert updated["location"] == "Indiranagar, Bengaluru"

    reread_res = client.get(f"{SETTINGS_PREFIX}/store", headers=headers)
    assert reread_res.status_code == 200
    assert reread_res.json() == updated

    db_session.expire_all()
    persisted = db_session.scalar(select(StoreSettings))
    assert persisted is not None
    assert persisted.store_name == "LEASYT Bengaluru"
    assert persisted.support_email == "care@leasyt.in"

    invalid_payloads = (
        {
            "store_name": "   ",
            "support_email": "care@leasyt.in",
            "support_phone": "+918012345678",
            "location": "Bengaluru",
        },
        {
            "store_name": "LEASYT",
            "support_email": "not-an-email",
            "support_phone": "+918012345678",
            "location": "Bengaluru",
        },
        {
            "store_name": "LEASYT",
            "support_email": "care@leasyt.in",
            "support_phone": "   ",
            "location": "Bengaluru",
        },
        {
            "store_name": "LEASYT",
            "support_email": "care@leasyt.in",
            "support_phone": "+918012345678",
            "location": "   ",
        },
        {
            "store_name": "LEASYT",
            "support_email": "care@leasyt.in",
            "support_phone": "+918012345678",
            "location": "Bengaluru",
            "singleton_key": 2,
        },
        {"store_name": "Only Partial"},
    )

    for invalid_payload in invalid_payloads:
        assert client.put(
            f"{SETTINGS_PREFIX}/store",
            json=invalid_payload,
            headers=headers,
        ).status_code == 422


def test_delivery_settings_defaults_update_and_validation(
    client: TestClient,
    db_session: Session,
) -> None:
    _, headers = _create_admin_with_headers(
        db_session,
        email="delivery.super@leasyt.example",
        role_names=["super_admin"],
    )

    default_res = client.get(f"{SETTINGS_PREFIX}/delivery", headers=headers)
    assert default_res.status_code == 200

    default_data = default_res.json()
    assert set(default_data.keys()) == {
        "id",
        "service_area",
        "estimated_delivery_days",
        "delivery_fee",
        "free_delivery_threshold",
    }
    assert "singleton_key" not in default_res.text
    assert len(db_session.scalars(select(DeliverySettings)).all()) == 1

    update_res = client.put(
        f"{SETTINGS_PREFIX}/delivery",
        json={
            "service_area": "  Bengaluru Metro  ",
            "estimated_delivery_days": 3,
            "delivery_fee": "149.5",
            "free_delivery_threshold": "1999",
        },
        headers=headers,
    )
    assert update_res.status_code == 200

    updated = update_res.json()
    assert updated["id"] == default_data["id"]
    assert updated["service_area"] == "Bengaluru Metro"
    assert updated["estimated_delivery_days"] == 3
    assert updated["delivery_fee"] == "149.50"
    assert updated["free_delivery_threshold"] == "1999.00"

    reread_res = client.get(f"{SETTINGS_PREFIX}/delivery", headers=headers)
    assert reread_res.status_code == 200
    assert reread_res.json() == updated

    db_session.expire_all()
    persisted = db_session.scalar(select(DeliverySettings))
    assert persisted is not None
    assert persisted.service_area == "Bengaluru Metro"
    assert persisted.delivery_fee == Decimal("149.50")

    invalid_payloads = (
        {
            "service_area": "   ",
            "estimated_delivery_days": 2,
            "delivery_fee": "99.00",
            "free_delivery_threshold": "1000.00",
        },
        {
            "service_area": "Bengaluru",
            "estimated_delivery_days": 0,
            "delivery_fee": "99.00",
            "free_delivery_threshold": "1000.00",
        },
        {
            "service_area": "Bengaluru",
            "estimated_delivery_days": 31,
            "delivery_fee": "99.00",
            "free_delivery_threshold": "1000.00",
        },
        {
            "service_area": "Bengaluru",
            "estimated_delivery_days": True,
            "delivery_fee": "99.00",
            "free_delivery_threshold": "1000.00",
        },
        {
            "service_area": "Bengaluru",
            "estimated_delivery_days": 2,
            "delivery_fee": "-1.00",
            "free_delivery_threshold": "1000.00",
        },
        {
            "service_area": "Bengaluru",
            "estimated_delivery_days": 2,
            "delivery_fee": "99.00",
            "free_delivery_threshold": "-10.00",
        },
        {
            "service_area": "Bengaluru",
            "estimated_delivery_days": 2,
            "delivery_fee": "99.123",
            "free_delivery_threshold": "1000.00",
        },
        {
            "service_area": "Bengaluru",
            "estimated_delivery_days": 2,
            "delivery_fee": True,
            "free_delivery_threshold": "1000.00",
        },
        {
            "service_area": "Bengaluru",
            "estimated_delivery_days": 2,
            "delivery_fee": "99.00",
            "free_delivery_threshold": "1000.00",
            "singleton_key": 1,
        },
    )

    for invalid_payload in invalid_payloads:
        assert client.put(
            f"{SETTINGS_PREFIX}/delivery",
            json=invalid_payload,
            headers=headers,
        ).status_code == 422


def test_rental_settings_defaults_update_and_validation(
    client: TestClient,
    db_session: Session,
) -> None:
    _, headers = _create_admin_with_headers(
        db_session,
        email="rental.super@leasyt.example",
        role_names=["super_admin"],
    )

    default_res = client.get(f"{SETTINGS_PREFIX}/rental", headers=headers)
    assert default_res.status_code == 200

    default_data = default_res.json()
    assert set(default_data.keys()) == {
        "id",
        "min_rental_days",
        "max_rental_days",
    }
    assert "singleton_key" not in default_res.text
    assert len(db_session.scalars(select(RentalSettings)).all()) == 1

    update_res = client.put(
        f"{SETTINGS_PREFIX}/rental",
        json={"min_rental_days": 2, "max_rental_days": 21},
        headers=headers,
    )
    assert update_res.status_code == 200

    expected = {
        "id": default_data["id"],
        "min_rental_days": 2,
        "max_rental_days": 21,
    }
    assert update_res.json() == expected

    reread_res = client.get(f"{SETTINGS_PREFIX}/rental", headers=headers)
    assert reread_res.status_code == 200
    assert reread_res.json() == expected

    db_session.expire_all()
    persisted = db_session.scalar(select(RentalSettings))
    assert persisted is not None
    assert persisted.min_rental_days == 2
    assert persisted.max_rental_days == 21

    invalid_payloads = (
        {"min_rental_days": 0, "max_rental_days": 14},
        {"min_rental_days": 1, "max_rental_days": 31},
        {"min_rental_days": 10, "max_rental_days": 5},
        {"min_rental_days": True, "max_rental_days": 14},
        {"min_rental_days": 2, "max_rental_days": 14, "singleton_key": 1},
    )

    for invalid_payload in invalid_payloads:
        assert client.put(
            f"{SETTINGS_PREFIX}/rental",
            json=invalid_payload,
            headers=headers,
        ).status_code == 422


def test_category_deposits_list_create_update_and_validation(
    client: TestClient,
    db_session: Session,
) -> None:
    _, headers = _create_admin_with_headers(
        db_session,
        email="deposits.super@leasyt.example",
        role_names=["super_admin"],
    )

    category_1 = _create_category(
        db_session,
        name="Cameras",
        slug="cameras",
    )
    category_2 = _create_category(
        db_session,
        name="Audio",
        slug="audio",
    )

    empty_res = client.get(
        f"{SETTINGS_PREFIX}/category-deposits",
        headers=headers,
    )
    assert empty_res.status_code == 200
    assert empty_res.json() == {"items": []}

    create_res = client.put(
        f"{SETTINGS_PREFIX}/category-deposits/{category_1.id}",
        json={"security_deposit": "2500.5"},
        headers=headers,
    )
    assert create_res.status_code == 200

    created_1 = create_res.json()
    assert created_1["category_id"] == category_1.id
    assert created_1["security_deposit"] == "2500.50"

    update_res = client.put(
        f"{SETTINGS_PREFIX}/category-deposits/{category_1.id}",
        json={"security_deposit": "3000.00"},
        headers=headers,
    )
    assert update_res.status_code == 200
    assert update_res.json()["id"] == created_1["id"]
    assert update_res.json()["security_deposit"] == "3000.00"

    create_res_2 = client.put(
        f"{SETTINGS_PREFIX}/category-deposits/{category_2.id}",
        json={"security_deposit": "1200.00"},
        headers=headers,
    )
    assert create_res_2.status_code == 200
    created_2 = create_res_2.json()

    list_res = client.get(
        f"{SETTINGS_PREFIX}/category-deposits",
        headers=headers,
    )
    assert list_res.status_code == 200

    items = list_res.json()["items"]
    assert len(items) == 2
    assert {
        item["category_id"]: item["security_deposit"]
        for item in items
    } == {
        category_1.id: "3000.00",
        category_2.id: "1200.00",
    }
    assert {item["id"] for item in items} == {
        created_1["id"],
        created_2["id"],
    }

    db_session.expire_all()
    persisted_settings = db_session.scalars(
        select(CategoryDepositSetting)
    ).all()
    assert len(persisted_settings) == 2

    assert client.put(
        f"{SETTINGS_PREFIX}/category-deposits/nonexistent-category",
        json={"security_deposit": "500.00"},
        headers=headers,
    ).status_code == 404

    invalid_payloads = (
        {"security_deposit": "-1.00"},
        {"security_deposit": "100.123"},
        {"security_deposit": True},
        {
            "security_deposit": "100.00",
            "category_id": category_1.id,
        },
    )

    for invalid_payload in invalid_payloads:
        assert client.put(
            f"{SETTINGS_PREFIX}/category-deposits/{category_1.id}",
            json=invalid_payload,
            headers=headers,
        ).status_code == 422


def test_notification_preferences_admin_scoped_and_strict_booleans(
    client: TestClient,
    db_session: Session,
) -> None:
    admin_a, headers_a = _create_admin_with_headers(
        db_session,
        email="notif.a@leasyt.example",
        role_names=["super_admin"],
    )
    admin_b, headers_b = _create_admin_with_headers(
        db_session,
        email="notif.b@leasyt.example",
        role_names=["super_admin"],
    )

    res_a = client.get(
        f"{SETTINGS_PREFIX}/notifications",
        headers=headers_a,
    )
    assert res_a.status_code == 200

    data_a = res_a.json()
    assert data_a["admin_user_id"] == admin_a.id
    assert isinstance(data_a["notify_new_orders"], bool)
    assert isinstance(data_a["notify_customer_requests"], bool)

    put_a = client.put(
        f"{SETTINGS_PREFIX}/notifications",
        json={
            "notify_new_orders": False,
            "notify_customer_requests": True,
        },
        headers=headers_a,
    )
    assert put_a.status_code == 200
    assert put_a.json()["id"] == data_a["id"]
    assert put_a.json()["admin_user_id"] == admin_a.id
    assert put_a.json()["notify_new_orders"] is False
    assert put_a.json()["notify_customer_requests"] is True

    res_b = client.get(
        f"{SETTINGS_PREFIX}/notifications",
        headers=headers_b,
    )
    assert res_b.status_code == 200
    assert res_b.json()["admin_user_id"] == admin_b.id
    assert res_b.json()["id"] != data_a["id"]

    put_b = client.put(
        f"{SETTINGS_PREFIX}/notifications",
        json={
            "notify_new_orders": True,
            "notify_customer_requests": False,
        },
        headers=headers_b,
    )
    assert put_b.status_code == 200
    assert put_b.json()["notify_new_orders"] is True
    assert put_b.json()["notify_customer_requests"] is False

    reread_a = client.get(
        f"{SETTINGS_PREFIX}/notifications",
        headers=headers_a,
    )
    assert reread_a.status_code == 200
    assert reread_a.json()["notify_new_orders"] is False
    assert reread_a.json()["notify_customer_requests"] is True

    assert len(
        db_session.scalars(select(NotificationPreference)).all()
    ) == 2

    invalid_payloads = (
        {"notify_new_orders": 1, "notify_customer_requests": True},
        {"notify_new_orders": "true", "notify_customer_requests": False},
        {"notify_new_orders": True, "notify_customer_requests": "false"},
        {
            "notify_new_orders": True,
            "notify_customer_requests": True,
            "admin_user_id": admin_b.id,
        },
    )

    for invalid_payload in invalid_payloads:
        assert client.put(
            f"{SETTINGS_PREFIX}/notifications",
            json=invalid_payload,
            headers=headers_a,
        ).status_code == 422
