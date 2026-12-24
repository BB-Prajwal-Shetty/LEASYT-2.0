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
    Inventory,
    Order,
    OrderAddress,
    OrderItem,
    OrderStatus,
    OrderStatusHistory,
    Payment,
    PaymentMethod,
    PaymentStatus,
    Product,
    Refund,
    RefundStatus,
    User,
    Warehouse,
)
from app.models.admin import AdminRole, AdminUser

ADMIN_ORDERS_PREFIX = "/api/v1/admin/orders"
TEST_JWT_SECRET = "test-only-jwt-secret-key-for-leasyt-admin-orders-32bytes"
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
) -> tuple[AdminUser, dict[str, str]]:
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
    db_session.refresh(admin)

    res = client.post(
        "/api/v1/admin/auth/login",
        json={"email": email, "password": ADMIN_PASSWORD},
    )
    assert res.status_code == 200
    return admin, {"Authorization": f"Bearer {res.json()['access_token']}"}


def _register_and_login_customer(
    client: TestClient,
    db_session: Session,
    *,
    full_name: str = "Aarav Sharma",
    email: str = "aarav.sharma@leasyt.example",
) -> tuple[User, dict[str, str]]:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": full_name,
            "email": email,
            "password": CUSTOMER_PASSWORD,
        },
    )
    assert reg.status_code in (200, 201)
    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": CUSTOMER_PASSWORD},
    )
    assert login.status_code == 200
    user = db_session.scalar(select(User).where(User.email == email))
    assert user is not None
    return user, {"Authorization": f"Bearer {login.json()['access_token']}"}


def _create_order(
    db_session: Session,
    *,
    user_id: str,
    order_reference: str,
    status_value: OrderStatus = OrderStatus.PENDING,
    created_at: datetime | None = None,
    quantity: int = 2,
    product_id: str | None = None,
) -> Order:
    ts = created_at or datetime.now(timezone.utc)
    order = Order(
        order_reference=order_reference,
        user_id=user_id,
        status=status_value,
        payment_method=DEFAULT_PAYMENT_METHOD,
        rental_subtotal=Decimal("500.00"),
        discount_amount=Decimal("0.00"),
        delivery_fee=Decimal("50.00"),
        security_deposit=Decimal("1000.00"),
        estimated_total=Decimal("1550.00"),
        created_at=ts,
        updated_at=ts,
    )
    db_session.add(order)
    db_session.flush()

    start_d = date.today() + timedelta(days=2)
    db_session.add(
        OrderItem(
            order_id=order.id,
            product_id=product_id,
            product_name_snapshot="Sony A7 IV",
            product_sku_snapshot="CAM-SONY-A7IV",
            category_name_snapshot="Cameras",
            daily_rental_price_snapshot=Decimal("125.00"),
            security_deposit_snapshot=Decimal("500.00"),
            rental_start_date=start_d,
            rental_duration_days=2,
            rental_end_date=start_d + timedelta(days=1),
            quantity=quantity,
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
    db_session.add(
        OrderStatusHistory(
            order_id=order.id,
            previous_status=None,
            new_status=status_value,
            note="Order placed by customer.",
            changed_by_admin_id=None,
            created_at=ts - timedelta(seconds=1),
        )
    )
    db_session.commit()
    db_session.refresh(order)
    return order


# --- Authentication & RBAC ---


def test_admin_orders_require_authentication(client: TestClient) -> None:
    assert client.get(ADMIN_ORDERS_PREFIX).status_code == 401
    assert client.get(f"{ADMIN_ORDERS_PREFIX}/ord-1").status_code == 401
    assert (
        client.patch(
            f"{ADMIN_ORDERS_PREFIX}/ord-1/status",
            json={"status": "confirmed"},
        ).status_code
        == 401
    )


def test_admin_orders_reject_customer_token_and_unrelated_admin_role(
    client: TestClient,
    db_session: Session,
) -> None:
    _, customer_headers = _register_and_login_customer(
        client, db_session, email="cust.unauth@leasyt.example"
    )
    _, support_headers = _login_admin(
        client,
        db_session,
        email="support@leasyt.example",
        role_names=["support"],
    )

    for headers in (customer_headers, support_headers):
        assert client.get(ADMIN_ORDERS_PREFIX, headers=headers).status_code in (401, 403)
        assert (
            client.get(f"{ADMIN_ORDERS_PREFIX}/ord-1", headers=headers).status_code
            in (401, 403)
        )
        assert (
            client.patch(
                f"{ADMIN_ORDERS_PREFIX}/ord-1/status",
                json={"status": "confirmed"},
                headers=headers,
            ).status_code
            in (401, 403)
        )


# --- Listing, Filtering & Pagination ---


def test_list_admin_orders_filters_and_pagination(
    client: TestClient,
    db_session: Session,
) -> None:
    _, headers = _login_admin(
        client,
        db_session,
        email="ops.list@leasyt.example",
        role_names=["warehouse_ops"],
    )
    user_a, _ = _register_and_login_customer(
        client, db_session, full_name="Aarav", email="a@leasyt.example"
    )
    user_b, _ = _register_and_login_customer(
        client, db_session, full_name="Diya", email="b@leasyt.example"
    )

    t0 = datetime(2026, 12, 1, 10, 0, 0, tzinfo=timezone.utc)
    ord_1 = _create_order(
        db_session,
        user_id=user_a.id,
        order_reference="ORD-001",
        status_value=OrderStatus.PENDING,
        created_at=t0,
        quantity=2,
    )
    ord_2 = _create_order(
        db_session,
        user_id=user_a.id,
        order_reference="ORD-002",
        status_value=OrderStatus.CONFIRMED,
        created_at=t0 + timedelta(hours=1),
        quantity=3,
    )
    ord_3 = _create_order(
        db_session,
        user_id=user_b.id,
        order_reference="ORD-003",
        status_value=OrderStatus.CONFIRMED,
        created_at=t0 + timedelta(hours=2),
        quantity=1,
    )

    all_res = client.get(ADMIN_ORDERS_PREFIX, headers=headers)
    assert all_res.status_code == 200
    all_data = all_res.json()
    assert all_data["total"] == 3
    assert [i["id"] for i in all_data["items"]] == [ord_3.id, ord_2.id, ord_1.id]
    assert all_data["items"][0]["item_count"] == 1
    assert all_data["items"][1]["item_count"] == 3
    assert "password_hash" not in all_res.text

    status_res = client.get(
        ADMIN_ORDERS_PREFIX,
        params={"status": "confirmed"},
        headers=headers,
    )
    assert status_res.status_code == 200
    assert [i["id"] for i in status_res.json()["items"]] == [ord_3.id, ord_2.id]

    cust_res = client.get(
        ADMIN_ORDERS_PREFIX,
        params={"customer_id": user_a.id, "offset": 1, "limit": 1},
        headers=headers,
    )
    assert cust_res.status_code == 200
    cust_data = cust_res.json()
    assert cust_data["total"] == 2
    assert cust_data["offset"] == 1
    assert cust_data["limit"] == 1
    assert [i["id"] for i in cust_data["items"]] == [ord_1.id]

    for bad_params in ({"offset": -1}, {"limit": 0}, {"limit": 51}):
        assert (
            client.get(
                ADMIN_ORDERS_PREFIX,
                params=bad_params,
                headers=headers,
            ).status_code
            == 422
        )


# --- Detail Retrieval & Payment Secrecy ---


def test_get_admin_order_detail_includes_payments_refunds_without_sensitive_fields(
    client: TestClient,
    db_session: Session,
) -> None:
    _, headers = _login_admin(
        client,
        db_session,
        email="detail.super@leasyt.example",
        role_names=["super_admin"],
    )
    user, _ = _register_and_login_customer(
        client, db_session, email="detail.cust@leasyt.example"
    )
    order = _create_order(
        db_session,
        user_id=user.id,
        order_reference="ORD-DET-1",
        status_value=OrderStatus.CANCELLED,
    )
    payment = Payment(
        order_id=order.id,
        payment_method=DEFAULT_PAYMENT_METHOD,
        status=PaymentStatus.SUCCEEDED,
        amount=Decimal("1550.00"),
        currency="INR",
        provider="razorpay",
        transaction_reference="pay_secret_ref_123",
    )
    db_session.add(payment)
    db_session.flush()
    refund = Refund(
        order_id=order.id,
        payment_id=payment.id,
        amount=Decimal("1550.00"),
        status=RefundStatus.COMPLETED,
        reason="Order cancelled via customer request.",
        external_reference="rfnd_secret_ref_456",
    )
    db_session.add(refund)
    db_session.commit()

    res = client.get(f"{ADMIN_ORDERS_PREFIX}/{order.id}", headers=headers)
    assert res.status_code == 200
    data = res.json()
    assert data["id"] == order.id
    assert data["customer"]["id"] == user.id
    assert data["customer"]["email"] == "detail.cust@leasyt.example"
    assert len(data["items"]) == 1
    assert data["address"]["postal_code"] == "560025"
    assert len(data["status_history"]) == 1

    assert len(data["payments"]) == 1
    assert set(data["payments"][0].keys()) == {
        "id",
        "payment_method",
        "status",
        "amount",
        "currency",
        "created_at",
        "updated_at",
    }
    assert len(data["refunds"]) == 1
    assert set(data["refunds"][0].keys()) == {
        "id",
        "payment_id",
        "amount",
        "status",
        "reason",
        "created_at",
        "updated_at",
    }
    assert "razorpay" not in res.text
    assert "pay_secret_ref_123" not in res.text
    assert "rfnd_secret_ref_456" not in res.text
    assert "password_hash" not in res.text

    assert (
        client.get(f"{ADMIN_ORDERS_PREFIX}/nonexistent-id", headers=headers).status_code
        == 404
    )


# --- Status Transitions & History ---


def test_valid_order_status_lifecycle_transitions_and_history_recording(
    client: TestClient,
    db_session: Session,
) -> None:
    admin, headers = _login_admin(
        client,
        db_session,
        email="ops.flow@leasyt.example",
        role_names=["warehouse_ops"],
    )
    user, customer_headers = _register_and_login_customer(
        client, db_session, email="flow.cust@leasyt.example"
    )
    order = _create_order(
        db_session,
        user_id=user.id,
        order_reference="ORD-FLOW-1",
        status_value=OrderStatus.PENDING,
    )

    transitions = [
        ("confirmed", "Confirmed by ops."),
        ("processing", "Packed at hub."),
        ("ready_for_delivery", "Ready for rider."),
        ("out_for_delivery", "Rider dispatched."),
        ("delivered", "Delivered to customer."),
        ("completed", "Rental completed."),
    ]

    for next_status, note in transitions:
        res = client.patch(
            f"{ADMIN_ORDERS_PREFIX}/{order.id}/status",
            json={"status": next_status, "note": note},
            headers=headers,
        )
        assert res.status_code == 200
        assert res.json()["status"] == next_status

    detail_res = client.get(f"{ADMIN_ORDERS_PREFIX}/{order.id}", headers=headers)
    assert detail_res.status_code == 200
    history = detail_res.json()["status_history"]
    assert [h["new_status"] for h in history] == [
        "pending",
        "confirmed",
        "processing",
        "ready_for_delivery",
        "out_for_delivery",
        "delivered",
        "completed",
    ]
    assert all(h["changed_by_admin_id"] == admin.id for h in history[1:])

    # Customer-facing order detail remains compatible and reflects updated status/history
    cust_detail = client.get(f"/api/v1/orders/{order.id}", headers=customer_headers)
    assert cust_detail.status_code == 200
    assert cust_detail.json()["status"] == "completed"
    assert len(cust_detail.json()["status_history"]) == 7


def test_returned_order_can_transition_to_completed(
    client: TestClient,
    db_session: Session,
) -> None:
    admin, headers = _login_admin(
        client,
        db_session,
        email="ops.returned@leasyt.example",
        role_names=["warehouse_ops"],
    )
    user, _ = _register_and_login_customer(
        client, db_session, email="returned.cust@leasyt.example"
    )
    order = _create_order(
        db_session,
        user_id=user.id,
        order_reference="ORD-RET-1",
        status_value=OrderStatus.RETURNED,
    )

    res = client.patch(
        f"{ADMIN_ORDERS_PREFIX}/{order.id}/status",
        json={"status": "completed", "note": "Return inspection passed."},
        headers=headers,
    )
    assert res.status_code == 200
    assert res.json()["status"] == "completed"
    assert res.json()["status_history"][-1]["previous_status"] == "returned"
    assert res.json()["status_history"][-1]["changed_by_admin_id"] == admin.id


def test_direct_cancellation_is_rejected_and_preserves_inventory_and_payments(
    client: TestClient,
    db_session: Session,
) -> None:
    _, super_headers = _login_admin(
        client,
        db_session,
        email="super.cancel@leasyt.example",
        role_names=["super_admin"],
    )
    user, _ = _register_and_login_customer(
        client, db_session, email="cancel.cust@leasyt.example"
    )
    category = Category(name="Cameras", slug="cameras")
    product = Product(
        category=category,
        name="Sony FX3",
        slug="sony-fx3",
        sku="CAM-FX3",
        daily_rental_price=Decimal("300.00"),
    )
    warehouse = Warehouse(
        name="BLR Hub",
        code="BLR-01",
        address="10 MG Road",
        locality="MG Road",
        city="Bengaluru",
        state="Karnataka",
        postal_code="560001",
    )
    db_session.add_all([category, product, warehouse])
    db_session.flush()
    inventory = Inventory(
        product_id=product.id,
        warehouse_id=warehouse.id,
        total_quantity=5,
        reserved_quantity=2,
    )
    db_session.add(inventory)
    db_session.commit()

    order = _create_order(
        db_session,
        user_id=user.id,
        order_reference="ORD-CANCEL-1",
        status_value=OrderStatus.CONFIRMED,
        product_id=product.id,
    )
    payment = Payment(
        order_id=order.id,
        payment_method=DEFAULT_PAYMENT_METHOD,
        status=PaymentStatus.INITIATED,
        amount=Decimal("1550.00"),
        currency="INR",
    )
    db_session.add(payment)
    db_session.commit()

    res = client.patch(
        f"{ADMIN_ORDERS_PREFIX}/{order.id}/status",
        json={"status": "cancelled", "note": "Attempting direct cancel"},
        headers=super_headers,
    )
    assert res.status_code == 409

    db_session.expire_all()
    persisted_order = db_session.get(Order, order.id)
    assert persisted_order is not None
    assert persisted_order.status == OrderStatus.CONFIRMED
    assert len(persisted_order.status_history) == 1
    assert persisted_order.items[0].product_id == product.id

    persisted_inv = db_session.scalar(select(Inventory).where(Inventory.id == inventory.id))
    assert persisted_inv is not None
    assert persisted_inv.total_quantity == 5
    assert persisted_inv.reserved_quantity == 2

    persisted_payment = db_session.get(Payment, payment.id)
    assert persisted_payment is not None
    assert persisted_payment.status == PaymentStatus.INITIATED
    assert db_session.scalars(select(Refund).where(Refund.order_id == order.id)).all() == []


@pytest.mark.parametrize(
    ("initial_status", "target_status"),
    [
        (OrderStatus.PENDING, OrderStatus.PENDING),
        (OrderStatus.PENDING, OrderStatus.DELIVERED),
        (OrderStatus.PENDING, OrderStatus.CANCELLED),
        (OrderStatus.CONFIRMED, OrderStatus.CANCELLED),
        (OrderStatus.DELIVERED, OrderStatus.RETURNED),
        (OrderStatus.DELIVERED, OrderStatus.CANCELLED),
        (OrderStatus.CANCELLED, OrderStatus.CONFIRMED),
        (OrderStatus.COMPLETED, OrderStatus.RETURNED),
        (OrderStatus.CANCELLATION_REQUESTED, OrderStatus.CANCELLED),
        (OrderStatus.CANCELLATION_REQUESTED, OrderStatus.CONFIRMED),
        (OrderStatus.RETURN_REQUESTED, OrderStatus.RETURNED),
        (OrderStatus.RETURN_REQUESTED, OrderStatus.DELIVERED),
        (OrderStatus.PENDING, OrderStatus.CANCELLATION_REQUESTED),
        (OrderStatus.DELIVERED, OrderStatus.RETURN_REQUESTED),
    ],
)
def test_invalid_and_request_managed_status_transitions_return_409(
    client: TestClient,
    db_session: Session,
    initial_status: OrderStatus,
    target_status: OrderStatus,
) -> None:
    _, headers = _login_admin(
        client,
        db_session,
        email=f"invalid.{initial_status.value}.{target_status.value}@leasyt.example",
        role_names=["super_admin"],
    )
    user, _ = _register_and_login_customer(
        client,
        db_session,
        email=f"cust.{initial_status.value}.{target_status.value}@leasyt.example",
    )
    order = _create_order(
        db_session,
        user_id=user.id,
        order_reference=f"ORD-{initial_status.value[:4]}-{target_status.value[:4]}",
        status_value=initial_status,
    )

    res = client.patch(
        f"{ADMIN_ORDERS_PREFIX}/{order.id}/status",
        json={"status": target_status.value},
        headers=headers,
    )
    assert res.status_code == 409

    db_session.expire_all()
    unchanged = db_session.get(Order, order.id)
    assert unchanged is not None
    assert unchanged.status == initial_status
    assert len(unchanged.status_history) == 1
