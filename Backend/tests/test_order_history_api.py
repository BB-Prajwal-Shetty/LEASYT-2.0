from collections.abc import Generator
from datetime import date, datetime, timedelta, timezone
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
    Order,
    OrderAddress,
    OrderItem,
    OrderStatus,
    OrderStatusHistory,
    Payment,
    PaymentMethod,
    PaymentStatus,
    Product,
    User,
)

TEST_JWT_SECRET = "test-only-jwt-secret-key-for-leasyt-auth-tests-32bytes"
TEST_JWT_ALGORITHM = "HS256"
TEST_ACCESS_TOKEN_EXPIRE_MINUTES = 30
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
        json={
            "email": email,
            "password": password,
        },
    )
    assert login_response.status_code == 200
    token = login_response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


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


def _create_product(
    db_session: Session,
    *,
    category_id: str,
    name: str = "Sony A7 IV",
    slug: str = "sony-a7-iv",
    sku: str = "CAM-SONY-A7IV",
    daily_rental_price: Decimal = Decimal("250.00"),
    security_deposit: Decimal = Decimal("1000.00"),
) -> Product:
    product = Product(
        category_id=category_id,
        name=name,
        slug=slug,
        sku=sku,
        daily_rental_price=daily_rental_price,
        security_deposit=security_deposit,
        is_active=True,
    )
    db_session.add(product)
    db_session.commit()
    db_session.refresh(product)
    return product


def _create_order_record(
    db_session: Session,
    *,
    user_id: str,
    order_reference: str,
    created_at: datetime,
    status_value: OrderStatus = OrderStatus.PENDING,
    rental_subtotal: Decimal = Decimal("500.00"),
    discount_amount: Decimal = Decimal("0.00"),
    delivery_fee: Decimal = Decimal("50.00"),
    security_deposit: Decimal = Decimal("1000.00"),
    coupon_code_snapshot: str | None = None,
    items_spec: list[dict[str, object]] | None = None,
) -> Order:
    estimated_total = rental_subtotal - discount_amount + delivery_fee + security_deposit
    order = Order(
        order_reference=order_reference,
        user_id=user_id,
        status=status_value,
        payment_method=DEFAULT_PAYMENT_METHOD,
        rental_subtotal=rental_subtotal,
        discount_amount=discount_amount,
        delivery_fee=delivery_fee,
        security_deposit=security_deposit,
        estimated_total=estimated_total,
        coupon_code_snapshot=coupon_code_snapshot,
        created_at=created_at,
        updated_at=created_at,
    )
    db_session.add(order)
    db_session.flush()

    for spec in items_spec or [
        {
            "product_id": None,
            "product_name_snapshot": "Sony A7 IV",
            "product_sku_snapshot": "CAM-SONY-A7IV",
            "category_name_snapshot": "Cameras",
            "daily_rental_price_snapshot": Decimal("250.00"),
            "security_deposit_snapshot": Decimal("1000.00"),
            "rental_start_date": date.today() + timedelta(days=2),
            "rental_duration_days": 2,
            "rental_end_date": date.today() + timedelta(days=3),
            "quantity": 1,
        }
    ]:
        db_session.add(OrderItem(order_id=order.id, **spec))

    db_session.add(
        OrderAddress(
            order_id=order.id,
            recipient_name="Aarav Sharma",
            phone="9876543210",
            address_line_1="42 Residency Road",
            address_line_2="Apt 3B",
            locality="Ashok Nagar",
            landmark="Near Metro",
            postal_code="560025",
            city="Bengaluru",
            state="Karnataka",
        )
    )
    db_session.add(
        OrderStatusHistory(
            order_id=order.id,
            previous_status=None,
            new_status=status_value,
            note="Order placed by customer.",
            changed_by_admin_id=None,
            created_at=created_at,
        )
    )

    db_session.commit()
    db_session.refresh(order)
    return order


def test_list_orders_requires_authentication(client: TestClient) -> None:
    assert client.get("/api/v1/orders").status_code == 401
    assert (
        client.get(
            "/api/v1/orders",
            headers={"Authorization": "Bearer invalid-token"},
        ).status_code
        == 401
    )


def test_list_orders_empty_returns_zero_total(client: TestClient) -> None:
    headers = _register_and_login_customer(client, email="empty.history@leasyt.example")

    response = client.get("/api/v1/orders", headers=headers)

    assert response.status_code == 200
    assert response.json() == {
        "items": [],
        "total": 0,
        "offset": 0,
        "limit": 10,
    }


def test_list_orders_returns_only_own_orders_sorted_newest_first_with_item_count(
    client: TestClient, db_session: Session
) -> None:
    email_a = "history.a@leasyt.example"
    email_b = "history.b@leasyt.example"
    headers_a = _register_and_login_customer(client, email=email_a)
    _register_and_login_customer(client, email=email_b)

    user_a = db_session.scalar(select(User).where(User.email == email_a))
    user_b = db_session.scalar(select(User).where(User.email == email_b))
    assert user_a is not None and user_b is not None

    base_time = datetime(2026, 12, 1, 10, 0, 0, tzinfo=timezone.utc)

    order_oldest = _create_order_record(
        db_session,
        user_id=user_a.id,
        order_reference="ORD-A-1",
        created_at=base_time,
        items_spec=[
            {
                "product_id": None,
                "product_name_snapshot": "Item 1",
                "product_sku_snapshot": "SKU-1",
                "category_name_snapshot": "Cat",
                "daily_rental_price_snapshot": Decimal("100.00"),
                "security_deposit_snapshot": Decimal("200.00"),
                "rental_start_date": date.today() + timedelta(days=2),
                "rental_duration_days": 2,
                "rental_end_date": date.today() + timedelta(days=3),
                "quantity": 2,
            },
            {
                "product_id": None,
                "product_name_snapshot": "Item 2",
                "product_sku_snapshot": "SKU-2",
                "category_name_snapshot": "Cat",
                "daily_rental_price_snapshot": Decimal("150.00"),
                "security_deposit_snapshot": Decimal("300.00"),
                "rental_start_date": date.today() + timedelta(days=2),
                "rental_duration_days": 2,
                "rental_end_date": date.today() + timedelta(days=3),
                "quantity": 3,
            },
        ],
    )
    order_newest = _create_order_record(
        db_session,
        user_id=user_a.id,
        order_reference="ORD-A-2",
        created_at=base_time + timedelta(hours=2),
        coupon_code_snapshot="SAVE10",
        discount_amount=Decimal("50.00"),
    )
    _create_order_record(
        db_session,
        user_id=user_b.id,
        order_reference="ORD-B-1",
        created_at=base_time + timedelta(hours=3),
    )

    response = client.get("/api/v1/orders", headers=headers_a)

    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 2
    assert payload["offset"] == 0
    assert payload["limit"] == 10
    assert [item["id"] for item in payload["items"]] == [order_newest.id, order_oldest.id]
    assert payload["items"][0]["order_reference"] == "ORD-A-2"
    assert payload["items"][0]["item_count"] == 1
    assert payload["items"][0]["coupon_code_snapshot"] == "SAVE10"
    assert payload["items"][1]["order_reference"] == "ORD-A-1"
    assert payload["items"][1]["item_count"] == 5


def test_list_orders_pagination_and_total_independent_of_page(
    client: TestClient, db_session: Session
) -> None:
    email = "paginate.history@leasyt.example"
    headers = _register_and_login_customer(client, email=email)
    user = db_session.scalar(select(User).where(User.email == email))
    assert user is not None

    base_time = datetime(2026, 12, 1, 10, 0, 0, tzinfo=timezone.utc)
    created_orders = [
        _create_order_record(
            db_session,
            user_id=user.id,
            order_reference=f"ORD-PG-{i}",
            created_at=base_time + timedelta(minutes=i),
        )
        for i in range(5)
    ]
    newest_first_ids = [o.id for o in reversed(created_orders)]

    response = client.get(
        "/api/v1/orders",
        params={"offset": 1, "limit": 2},
        headers=headers,
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 5
    assert payload["offset"] == 1
    assert payload["limit"] == 2
    assert [item["id"] for item in payload["items"]] == newest_first_ids[1:3]


@pytest.mark.parametrize(
    "params",
    [
        {"offset": -1},
        {"limit": 0},
        {"limit": 51},
    ],
)
def test_list_orders_invalid_pagination_returns_422(
    client: TestClient,
    params: dict[str, int],
) -> None:
    headers = _register_and_login_customer(
        client,
        email=f"invalid.page.{next(iter(params))}.{next(iter(params.values()))}@leasyt.example",
    )

    response = client.get("/api/v1/orders", params=params, headers=headers)
    assert response.status_code == 422


def test_get_order_detail_requires_authentication(client: TestClient) -> None:
    assert client.get("/api/v1/orders/order-1").status_code == 401
    assert (
        client.get(
            "/api/v1/orders/order-1",
            headers={"Authorization": "Bearer invalid-token"},
        ).status_code
        == 401
    )


def test_get_order_detail_nonexistent_and_other_customer_return_404(
    client: TestClient, db_session: Session
) -> None:
    email_a = "detail.owner@leasyt.example"
    email_b = "detail.other@leasyt.example"
    headers_a = _register_and_login_customer(client, email=email_a)
    headers_b = _register_and_login_customer(client, email=email_b)

    user_a = db_session.scalar(select(User).where(User.email == email_a))
    assert user_a is not None

    order_a = _create_order_record(
        db_session,
        user_id=user_a.id,
        order_reference="ORD-OWN-1",
        created_at=datetime.now(timezone.utc),
    )

    assert client.get("/api/v1/orders/nonexistent-id", headers=headers_a).status_code == 404
    assert client.get(f"/api/v1/orders/{order_a.id}", headers=headers_b).status_code == 404


def test_get_order_detail_returns_snapshots_chronological_history_and_payments_without_sensitive_fields(
    client: TestClient, db_session: Session
) -> None:
    email = "detail.full@leasyt.example"
    headers = _register_and_login_customer(client, email=email)
    user = db_session.scalar(select(User).where(User.email == email))
    assert user is not None

    t0 = datetime(2026, 12, 10, 9, 0, 0, tzinfo=timezone.utc)
    t1 = t0 + timedelta(minutes=15)
    t2 = t0 + timedelta(minutes=30)

    order = Order(
        order_reference="ORD-FULL-1",
        user_id=user.id,
        status=OrderStatus.CONFIRMED,
        payment_method=DEFAULT_PAYMENT_METHOD,
        rental_subtotal=Decimal("600.00"),
        discount_amount=Decimal("100.00"),
        delivery_fee=Decimal("50.00"),
        security_deposit=Decimal("1000.00"),
        estimated_total=Decimal("1550.00"),
        coupon_code_snapshot="SAVE100",
        created_at=t0,
        updated_at=t2,
    )
    db_session.add(order)
    db_session.flush()

    start_d = date.today() + timedelta(days=2)
    end_d = start_d + timedelta(days=2)
    db_session.add(
        OrderItem(
            order_id=order.id,
            product_id=None,
            product_name_snapshot="Historical Camera",
            product_sku_snapshot="HIST-CAM-1",
            category_name_snapshot="Cameras",
            daily_rental_price_snapshot=Decimal("100.00"),
            security_deposit_snapshot=Decimal("500.00"),
            rental_start_date=start_d,
            rental_duration_days=3,
            rental_end_date=end_d,
            quantity=2,
        )
    )
    db_session.add(
        OrderAddress(
            order_id=order.id,
            recipient_name="Aarav Sharma",
            phone="9876543210",
            address_line_1="42 Residency Road",
            address_line_2="Apt 3B",
            locality="Ashok Nagar",
            landmark="Near Metro",
            postal_code="560025",
            city="Bengaluru",
            state="Karnataka",
        )
    )
    # Insert history out of order to verify chronological sorting
    db_session.add(
        OrderStatusHistory(
            order_id=order.id,
            previous_status=OrderStatus.PENDING,
            new_status=OrderStatus.CONFIRMED,
            note="Order confirmed.",
            changed_by_admin_id=None,
            created_at=t2,
        )
    )
    db_session.add(
        OrderStatusHistory(
            order_id=order.id,
            previous_status=None,
            new_status=OrderStatus.PENDING,
            note="Order placed by customer.",
            changed_by_admin_id=None,
            created_at=t0,
        )
    )
    db_session.add(
        Payment(
            order_id=order.id,
            payment_method=DEFAULT_PAYMENT_METHOD,
            status=PaymentStatus.FAILED,
            amount=Decimal("1550.00"),
            currency="INR",
            provider="razorpay",
            transaction_reference="pay_secret_1",
            created_at=t0,
            updated_at=t1,
        )
    )
    db_session.add(
        Payment(
            order_id=order.id,
            payment_method=DEFAULT_PAYMENT_METHOD,
            status=PaymentStatus.INITIATED,
            amount=Decimal("1550.00"),
            currency="INR",
            provider="razorpay",
            transaction_reference="pay_secret_2",
            created_at=t2,
            updated_at=t2,
        )
    )
    db_session.commit()

    response = client.get(f"/api/v1/orders/{order.id}", headers=headers)

    assert response.status_code == 200
    payload = response.json()
    assert payload["id"] == order.id
    assert payload["order_reference"] == "ORD-FULL-1"
    assert payload["status"] == OrderStatus.CONFIRMED.value
    assert payload["coupon_code_snapshot"] == "SAVE100"
    assert Decimal(payload["rental_subtotal"]) == Decimal("600.00")
    assert Decimal(payload["discount_amount"]) == Decimal("100.00")
    assert Decimal(payload["delivery_fee"]) == Decimal("50.00")
    assert Decimal(payload["security_deposit"]) == Decimal("1000.00")
    assert Decimal(payload["estimated_total"]) == Decimal("1550.00")

    assert len(payload["items"]) == 1
    item = payload["items"][0]
    assert item["product_id"] is None
    assert item["product_name"] == "Historical Camera"
    assert item["product_sku"] == "HIST-CAM-1"
    assert item["category_name"] == "Cameras"
    assert Decimal(item["rental_subtotal"]) == Decimal("600.00")
    assert Decimal(item["security_deposit_total"]) == Decimal("1000.00")
    assert Decimal(item["estimated_total"]) == Decimal("1600.00")

    assert payload["address"]["recipient_name"] == "Aarav Sharma"
    assert payload["address"]["postal_code"] == "560025"

    assert [h["new_status"] for h in payload["status_history"]] == [
        OrderStatus.PENDING.value,
        OrderStatus.CONFIRMED.value,
    ]

    assert len(payload["payments"]) == 2
    for payment_item in payload["payments"]:
        assert "provider" not in payment_item
        assert "transaction_reference" not in payment_item
        assert set(payment_item.keys()) == {
            "id",
            "payment_method",
            "status",
            "amount",
            "currency",
            "created_at",
            "updated_at",
        }
        assert Decimal(payment_item["amount"]) == Decimal("1550.00")
        assert payment_item["currency"] == "INR"


def test_get_order_detail_without_payment_returns_empty_list(
    client: TestClient, db_session: Session
) -> None:
    email = "detail.nopay@leasyt.example"
    headers = _register_and_login_customer(client, email=email)
    user = db_session.scalar(select(User).where(User.email == email))
    assert user is not None

    order = _create_order_record(
        db_session,
        user_id=user.id,
        order_reference="ORD-NOPAY-1",
        created_at=datetime.now(timezone.utc),
    )

    response = client.get(f"/api/v1/orders/{order.id}", headers=headers)

    assert response.status_code == 200
    assert response.json()["payments"] == []


def test_get_order_detail_succeeds_after_product_deleted(
    client: TestClient, db_session: Session
) -> None:
    email = "detail.deleted.prod@leasyt.example"
    headers = _register_and_login_customer(client, email=email)
    user = db_session.scalar(select(User).where(User.email == email))
    assert user is not None

    category = _create_category(db_session, name="Audio", slug="audio")
    product = _create_product(
        db_session,
        category_id=category.id,
        name="Deleted Mic",
        slug="deleted-mic",
        sku="AUD-DEL-1",
    )

    order = _create_order_record(
        db_session,
        user_id=user.id,
        order_reference="ORD-DELPROD-1",
        created_at=datetime.now(timezone.utc),
        items_spec=[
            {
                "product_id": product.id,
                "product_name_snapshot": product.name,
                "product_sku_snapshot": product.sku,
                "category_name_snapshot": category.name,
                "daily_rental_price_snapshot": product.daily_rental_price,
                "security_deposit_snapshot": product.security_deposit,
                "rental_start_date": date.today() + timedelta(days=2),
                "rental_duration_days": 2,
                "rental_end_date": date.today() + timedelta(days=3),
                "quantity": 1,
            }
        ],
    )

    order_item = db_session.scalar(select(OrderItem).where(OrderItem.order_id == order.id))
    assert order_item is not None
    order_item.product_id = None
    db_session.delete(product)
    db_session.commit()

    response = client.get(f"/api/v1/orders/{order.id}", headers=headers)

    assert response.status_code == 200
    payload = response.json()
    assert payload["items"][0]["product_id"] is None
    assert payload["items"][0]["product_name"] == "Deleted Mic"
    assert payload["items"][0]["product_sku"] == "AUD-DEL-1"
    assert payload["items"][0]["category_name"] == "Audio"