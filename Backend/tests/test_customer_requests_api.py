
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
    Order,
    OrderAddress,
    OrderItem,
    OrderStatus,
    OrderStatusHistory,
    PaymentMethod,
    Category,
    Product,
    Warehouse,
    Inventory,
    User,
)
from app.models.inventory_reservation import (
    InventoryReservation,
    ReservationStatus,
)
from app.models.admin import AdminRole, AdminUser
from app.models.customer_request import (
    CustomerRequest,
    CustomerRequestStatus,
    CustomerRequestType,
)

TEST_JWT_SECRET = "test-only-jwt-secret-key-for-customer-requests-32bytes"
TEST_JWT_ALGORITHM = "HS256"
TEST_ACCESS_TOKEN_EXPIRE_MINUTES = 30

CUSTOMER_PASSWORD = "CustomerStrongPassword123!"
ADMIN_PASSWORD = "AdminStrongPassword123!"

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
    factory = sessionmaker(
        bind=engine,
        autocommit=False,
        autoflush=False,
    )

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


def _register_customer(
    client: TestClient,
    *,
    email: str,
) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Aarav Sharma",
            "email": email,
            "password": CUSTOMER_PASSWORD,
        },
    )
    assert response.status_code in (200, 201)

    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": email,
            "password": CUSTOMER_PASSWORD,
        },
    )
    assert response.status_code == 200

    return {
        "Authorization": f"Bearer {response.json()['access_token']}"
    }


def _create_admin_role(
    db: Session,
    name: str,
) -> AdminRole:
    role = db.scalar(
        select(AdminRole).where(AdminRole.name == name)
    )

    if role is None:
        role = AdminRole(name=name)
        db.add(role)
        db.commit()
        db.refresh(role)

    return role


def _login_admin(
    client: TestClient,
    db: Session,
    *,
    email: str = "admin.requests@leasyt.example",
    role_names: list[str] | None = None,
) -> dict[str, str]:
    roles = [
        _create_admin_role(db, name)
        for name in (role_names or ["super_admin"])
    ]

    admin = AdminUser(
        full_name="Priya Nair",
        email=email,
        password_hash=security.hash_password(ADMIN_PASSWORD),
        is_active=True,
        roles=roles,
    )

    db.add(admin)
    db.commit()

    response = client.post(
        "/api/v1/admin/auth/login",
        json={
            "email": email,
            "password": ADMIN_PASSWORD,
        },
    )

    assert response.status_code == 200

    return {
        "Authorization": f"Bearer {response.json()['access_token']}"
    }


def _create_order(
    db: Session,
    *,
    user_id: str,
    status_value: OrderStatus = OrderStatus.PENDING,
    duration_days: int = 10,
    rental_start: date | None = None,
    rental_end: date | None = None,
    order_reference: str = "ORD-REQUEST-001",
) -> Order:
    today = date.today()
    start = rental_start or today - timedelta(days=2)
    end = rental_end or start + timedelta(days=duration_days - 1)

    now = datetime.now(timezone.utc)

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
        created_at=now,
        updated_at=now,
    )

    db.add(order)
    db.flush()

    item = OrderItem(
        order_id=order.id,
        product_id=None,
        product_name_snapshot="Sony A7 IV",
        product_sku_snapshot="CAM-SONY-A7IV",
        category_name_snapshot="Cameras",
        daily_rental_price_snapshot=Decimal("50.00"),
        security_deposit_snapshot=Decimal("1000.00"),
        rental_start_date=start,
        rental_duration_days=duration_days,
        rental_end_date=end,
        quantity=1,
    )

    db.add(item)

    db.add(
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

    db.add(
        OrderStatusHistory(
            order_id=order.id,
            previous_status=None,
            new_status=status_value,
            note="Order placed by customer.",
            changed_by_admin_id=None,
            created_at=now,
        )
    )

    db.commit()
    db.refresh(order)

    return order

def _attach_active_reservation(
    db: Session,
    order: Order,
) -> InventoryReservation:
    item = db.scalar(
        select(OrderItem).where(OrderItem.order_id == order.id)
    )
    assert item is not None

    category = Category(name="Reservation Cameras", slug="reservation-cameras")
    db.add(category)
    db.flush()

    product = Product(
        category_id=category.id,
        name="Reservation Camera",
        slug="reservation-camera",
        sku="CAM-RESERVATION-001",
        daily_rental_price=Decimal("50.00"),
    )
    db.add(product)
    db.flush()

    warehouse = Warehouse(
        name="Reservation Warehouse",
        code="RES-BLR-001",
        address="12 Industrial Layout",
        locality="Koramangala",
        city="Bengaluru",
        state="Karnataka",
        postal_code="560034",
    )
    db.add(warehouse)
    db.flush()

    inventory = Inventory(
        product_id=product.id,
        warehouse_id=warehouse.id,
        total_quantity=10,
        reserved_quantity=0,
    )
    db.add(inventory)
    db.flush()

    item.product_id = product.id

    reservation = InventoryReservation(
        inventory_id=inventory.id,
        order_item_id=item.id,
        quantity=item.quantity,
        rental_start_date=item.rental_start_date,
        rental_end_date=item.rental_end_date,
        status=ReservationStatus.ACTIVE,
    )
    db.add(reservation)
    db.commit()
    db.refresh(reservation)

    return reservation

def _get_customer(
    db: Session,
    email: str,
) -> User:
    customer = db.scalar(
        select(User).where(User.email == email)
    )
    assert customer is not None
    return customer


def test_submit_request_requires_authentication(
    client: TestClient,
) -> None:
    response = client.post(
        "/api/v1/orders/some-order-id/requests",
        json={
            "request_type": "cancellation",
            "reason": "I no longer need this order.",
        },
    )

    assert response.status_code == 401


def test_submit_cancellation_request_updates_order_status(
    client: TestClient,
    db_session: Session,
) -> None:
    email = "cancel.customer@leasyt.example"
    headers = _register_customer(client, email=email)
    customer = _get_customer(db_session, email)

    order = _create_order(
        db_session,
        user_id=customer.id,
        status_value=OrderStatus.PENDING,
    )
    reservation = _attach_active_reservation(db_session, order)

    response = client.post(
        f"/api/v1/orders/{order.id}/requests",
        headers=headers,
        json={
            "request_type": "cancellation",
            "reason": "I no longer need this order.",
        },
    )

    assert response.status_code == 201
    payload = response.json()

    assert payload["request_type"] == "cancellation"
    assert payload["status"] == "pending"
    assert payload["order_id"] == order.id

    db_session.expire_all()

    updated_reservation = db_session.get(InventoryReservation, reservation.id)
    assert updated_reservation is not None
    assert updated_reservation.status == ReservationStatus.ACTIVE

    updated_order = db_session.get(Order, order.id)
    assert updated_order is not None
    assert updated_order.status == OrderStatus.CANCELLATION_REQUESTED

    history = db_session.scalars(
        select(OrderStatusHistory).where(
            OrderStatusHistory.order_id == order.id,
            OrderStatusHistory.new_status
            == OrderStatus.CANCELLATION_REQUESTED,
        )
    ).all()

    assert len(history) == 1
    assert payload["id"] in history[0].note


def test_duplicate_pending_request_returns_conflict(
    client: TestClient,
    db_session: Session,
) -> None:
    email = "duplicate.customer@leasyt.example"
    headers = _register_customer(client, email=email)
    customer = _get_customer(db_session, email)

    order = _create_order(
        db_session,
        user_id=customer.id,
    )

    payload = {
        "request_type": "cancellation",
        "reason": "Please cancel my order.",
    }

    first = client.post(
        f"/api/v1/orders/{order.id}/requests",
        headers=headers,
        json=payload,
    )

    second = client.post(
        f"/api/v1/orders/{order.id}/requests",
        headers=headers,
        json=payload,
    )

    assert first.status_code == 201
    assert second.status_code == 409


def test_customer_cannot_submit_request_for_another_customer_order(
    client: TestClient,
    db_session: Session,
) -> None:
    owner_email = "order.owner@leasyt.example"
    other_email = "other.customer@leasyt.example"

    _register_customer(client, email=owner_email)
    other_headers = _register_customer(client, email=other_email)

    owner = _get_customer(db_session, owner_email)

    order = _create_order(
        db_session,
        user_id=owner.id,
    )

    response = client.post(
        f"/api/v1/orders/{order.id}/requests",
        headers=other_headers,
        json={
            "request_type": "cancellation",
            "reason": "Please cancel this order.",
        },
    )

    assert response.status_code == 404


def test_cancellation_rejected_for_delivered_order(
    client: TestClient,
    db_session: Session,
) -> None:
    email = "delivered.cancel@leasyt.example"
    headers = _register_customer(client, email=email)
    customer = _get_customer(db_session, email)

    order = _create_order(
        db_session,
        user_id=customer.id,
        status_value=OrderStatus.DELIVERED,
    )

    response = client.post(
        f"/api/v1/orders/{order.id}/requests",
        headers=headers,
        json={
            "request_type": "cancellation",
            "reason": "Cancel this order.",
        },
    )

    assert response.status_code == 409


def test_submit_return_request_updates_order_status(
    client: TestClient,
    db_session: Session,
) -> None:
    email = "return.customer@leasyt.example"
    headers = _register_customer(client, email=email)
    customer = _get_customer(db_session, email)

    order = _create_order(
        db_session,
        user_id=customer.id,
        status_value=OrderStatus.DELIVERED,
    )
    reservation = _attach_active_reservation(db_session, order)

    response = client.post(
        f"/api/v1/orders/{order.id}/requests",
        headers=headers,
        json={
            "request_type": "return",
            "reason": "The rental period is complete.",
        },
    )

    assert response.status_code == 201
    assert response.json()["status"] == "pending"

    db_session.expire_all()
    updated_reservation = db_session.get(InventoryReservation, reservation.id)
    assert updated_reservation is not None
    assert updated_reservation.status == ReservationStatus.ACTIVE
    updated_order = db_session.get(Order, order.id)

    assert updated_order is not None
    assert updated_order.status == OrderStatus.RETURN_REQUESTED


def test_return_request_rejected_before_delivery(
    client: TestClient,
    db_session: Session,
) -> None:
    email = "early.return@leasyt.example"
    headers = _register_customer(client, email=email)
    customer = _get_customer(db_session, email)

    order = _create_order(
        db_session,
        user_id=customer.id,
        status_value=OrderStatus.PROCESSING,
    )

    response = client.post(
        f"/api/v1/orders/{order.id}/requests",
        headers=headers,
        json={
            "request_type": "return",
            "reason": "I want to return it.",
        },
    )

    assert response.status_code == 409


def test_extension_request_requires_delivered_order(
    client: TestClient,
    db_session: Session,
) -> None:
    email = "early.extension@leasyt.example"
    headers = _register_customer(client, email=email)
    customer = _get_customer(db_session, email)

    order = _create_order(
        db_session,
        user_id=customer.id,
        status_value=OrderStatus.PROCESSING,
    )

    response = client.post(
        f"/api/v1/orders/{order.id}/requests",
        headers=headers,
        json={
            "request_type": "extension",
            "reason": "I need additional rental days.",
            "requested_extension_days": 2,
        },
    )

    assert response.status_code == 409


def test_extension_rejected_when_rental_period_has_expired(
    client: TestClient,
    db_session: Session,
) -> None:
    email = "expired.extension@leasyt.example"
    headers = _register_customer(client, email=email)
    customer = _get_customer(db_session, email)

    today = date.today()

    order = _create_order(
        db_session,
        user_id=customer.id,
        status_value=OrderStatus.DELIVERED,
        duration_days=5,
        rental_start=today - timedelta(days=10),
        rental_end=today - timedelta(days=6),
    )

    response = client.post(
        f"/api/v1/orders/{order.id}/requests",
        headers=headers,
        json={
            "request_type": "extension",
            "reason": "I need additional days.",
            "requested_extension_days": 2,
        },
    )

    assert response.status_code == 409


def test_extension_rejected_when_duration_would_exceed_30_days(
    client: TestClient,
    db_session: Session,
) -> None:
    email = "maximum.extension@leasyt.example"
    headers = _register_customer(client, email=email)
    customer = _get_customer(db_session, email)

    today = date.today()
    start = today - timedelta(days=4)

    order = _create_order(
        db_session,
        user_id=customer.id,
        status_value=OrderStatus.DELIVERED,
        duration_days=29,
        rental_start=start,
        rental_end=start + timedelta(days=28),
    )

    response = client.post(
        f"/api/v1/orders/{order.id}/requests",
        headers=headers,
        json={
            "request_type": "extension",
            "reason": "I need three additional days.",
            "requested_extension_days": 3,
        },
    )

    assert response.status_code == 422


def test_extension_requires_valid_days(
    client: TestClient,
    db_session: Session,
) -> None:
    email = "invalid.extension@leasyt.example"
    headers = _register_customer(client, email=email)
    customer = _get_customer(db_session, email)

    order = _create_order(
        db_session,
        user_id=customer.id,
        status_value=OrderStatus.DELIVERED,
    )

    for days in (0, 31):
        response = client.post(
            f"/api/v1/orders/{order.id}/requests",
            headers=headers,
            json={
                "request_type": "extension",
                "reason": "I need more days.",
                "requested_extension_days": days,
            },
        )
        assert response.status_code == 422


def test_non_extension_request_rejects_extension_days(
    client: TestClient,
    db_session: Session,
) -> None:
    email = "wrong.days@leasyt.example"
    headers = _register_customer(client, email=email)
    customer = _get_customer(db_session, email)

    order = _create_order(
        db_session,
        user_id=customer.id,
    )

    response = client.post(
        f"/api/v1/orders/{order.id}/requests",
        headers=headers,
        json={
            "request_type": "cancellation",
            "reason": "Cancel my order.",
            "requested_extension_days": 2,
        },
    )

    assert response.status_code == 422


def test_customer_can_list_only_own_requests(
    client: TestClient,
    db_session: Session,
) -> None:
    email_a = "list.customer.a@leasyt.example"
    email_b = "list.customer.b@leasyt.example"

    headers_a = _register_customer(client, email=email_a)
    _register_customer(client, email=email_b)

    customer_a = _get_customer(db_session, email_a)
    customer_b = _get_customer(db_session, email_b)

    order_a = _create_order(
        db_session,
        user_id=customer_a.id,
        order_reference="ORD-LIST-A",
    )

    order_b = _create_order(
        db_session,
        user_id=customer_b.id,
        order_reference="ORD-LIST-B",
    )

    for order in (order_a, order_b):
        db_session.add(
            CustomerRequest(
                user_id=order.user_id,
                order_id=order.id,
                request_type=CustomerRequestType.CANCELLATION,
                status=CustomerRequestStatus.PENDING,
                reason="Test request.",
            )
        )

    db_session.commit()

    response = client.get(
        "/api/v1/requests",
        headers=headers_a,
    )

    assert response.status_code == 200
    payload = response.json()

    assert payload["total"] == 1
    assert len(payload["items"]) == 1
    assert payload["items"][0]["order_id"] == order_a.id


def test_customer_cannot_view_another_customers_request(
    client: TestClient,
    db_session: Session,
) -> None:
    owner_email = "request.owner@leasyt.example"
    other_email = "request.other@leasyt.example"

    _register_customer(client, email=owner_email)
    other_headers = _register_customer(client, email=other_email)

    owner = _get_customer(db_session, owner_email)

    order = _create_order(
        db_session,
        user_id=owner.id,
    )

    customer_request = CustomerRequest(
        user_id=owner.id,
        order_id=order.id,
        request_type=CustomerRequestType.CANCELLATION,
        status=CustomerRequestStatus.PENDING,
        reason="Private request.",
    )

    db_session.add(customer_request)
    db_session.commit()
    db_session.refresh(customer_request)

    response = client.get(
        f"/api/v1/requests/{customer_request.id}",
        headers=other_headers,
    )

    assert response.status_code == 404


def test_admin_can_list_customer_requests(
    client: TestClient,
    db_session: Session,
) -> None:
    email = "admin.list.customer@leasyt.example"
    _register_customer(client, email=email)
    customer = _get_customer(db_session, email)

    order = _create_order(
        db_session,
        user_id=customer.id,
    )

    db_session.add(
        CustomerRequest(
            user_id=customer.id,
            order_id=order.id,
            request_type=CustomerRequestType.CANCELLATION,
            status=CustomerRequestStatus.PENDING,
            reason="Please cancel.",
        )
    )
    db_session.commit()

    admin_headers = _login_admin(client, db_session)

    response = client.get(
        "/api/v1/admin/requests",
        headers=admin_headers,
    )

    assert response.status_code == 200
    assert response.json()["total"] == 1


def test_admin_can_filter_requests_by_status_and_type(
    client: TestClient,
    db_session: Session,
) -> None:
    email = "admin.filter.customer@leasyt.example"
    _register_customer(client, email=email)
    customer = _get_customer(db_session, email)

    order = _create_order(
        db_session,
        user_id=customer.id,
    )

    db_session.add(
        CustomerRequest(
            user_id=customer.id,
            order_id=order.id,
            request_type=CustomerRequestType.CANCELLATION,
            status=CustomerRequestStatus.PENDING,
            reason="Please cancel.",
        )
    )
    db_session.commit()

    admin_headers = _login_admin(client, db_session)

    response = client.get(
        "/api/v1/admin/requests",
        params={
            "status": "pending",
            "type": "cancellation",
        },
        headers=admin_headers,
    )

    assert response.status_code == 200
    assert response.json()["total"] == 1

    response = client.get(
        "/api/v1/admin/requests",
        params={"status": "approved"},
        headers=admin_headers,
    )

    assert response.status_code == 200
    assert response.json()["total"] == 0


def test_admin_can_approve_cancellation(
    client: TestClient,
    db_session: Session,
) -> None:
    email = "approve.cancel.customer@leasyt.example"
    customer_headers = _register_customer(client, email=email)
    customer = _get_customer(db_session, email)

    order = _create_order(
        db_session,
        user_id=customer.id,
    )
    reservation = _attach_active_reservation(db_session, order)

    submission = client.post(
        f"/api/v1/orders/{order.id}/requests",
        headers=customer_headers,
        json={
            "request_type": "cancellation",
            "reason": "Please cancel.",
        },
    )

    assert submission.status_code == 201
    request_id = submission.json()["id"]

    admin_headers = _login_admin(client, db_session)

    response = client.patch(
        f"/api/v1/admin/requests/{request_id}/review",
        headers=admin_headers,
        json={
            "decision": "approved",
            "admin_response": "Cancellation approved.",
        },
    )

    assert response.status_code == 200
    assert response.json()["status"] == "approved"

    db_session.expire_all()
    updated_reservation = db_session.get(
        InventoryReservation,
        reservation.id,
    )
    assert updated_reservation is not None
    assert updated_reservation.status == ReservationStatus.RELEASED

    updated_order = db_session.get(Order, order.id)
    assert updated_order is not None
    assert updated_order.status == OrderStatus.CANCELLED
    history = db_session.scalars(
        select(OrderStatusHistory)
        .where(OrderStatusHistory.order_id == order.id)
        .order_by(OrderStatusHistory.created_at.asc(), OrderStatusHistory.id.asc())
    ).all()

    assert len(history) == 3

    admin_history = [
        item for item in history
        if item.new_status == OrderStatus.CANCELLED
    ]

    assert len(admin_history) == 1
    assert admin_history[0].previous_status == OrderStatus.CANCELLATION_REQUESTED
    assert admin_history[0].changed_by_admin_id is not None
    assert "approved" in admin_history[0].note.lower()


def test_admin_rejection_restores_original_order_status(
    client: TestClient,
    db_session: Session,
) -> None:
    email = "reject.cancel.customer@leasyt.example"
    customer_headers = _register_customer(client, email=email)
    customer = _get_customer(db_session, email)

    order = _create_order(
        db_session,
        user_id=customer.id,
        status_value=OrderStatus.CONFIRMED,
    )
    reservation = _attach_active_reservation(db_session, order)

    submission = client.post(
        f"/api/v1/orders/{order.id}/requests",
        headers=customer_headers,
        json={
            "request_type": "cancellation",
            "reason": "Please cancel.",
        },
    )

    assert submission.status_code == 201
    request_id = submission.json()["id"]

    admin_headers = _login_admin(client, db_session)

    response = client.patch(
        f"/api/v1/admin/requests/{request_id}/review",
        headers=admin_headers,
        json={
            "decision": "rejected",
            "admin_response": "The order is already being prepared.",
        },
    )

    assert response.status_code == 200
    assert response.json()["status"] == "rejected"

    db_session.expire_all()

    updated_order = db_session.get(Order, order.id)
    assert updated_order is not None
    assert updated_order.status == OrderStatus.CONFIRMED
    history = db_session.scalars(
        select(OrderStatusHistory).where(
            OrderStatusHistory.order_id == order.id
        )
    ).all()

    admin_history = [
        item for item in history
        if item.new_status == OrderStatus.CONFIRMED
        and item.changed_by_admin_id is not None
    ]

    assert len(admin_history) == 1
    assert admin_history[0].previous_status == OrderStatus.CANCELLATION_REQUESTED
    assert "rejected" in admin_history[0].note.lower()

    db_session.expire_all()
    updated_reservation = db_session.get(InventoryReservation, reservation.id)
    assert updated_reservation is not None
    assert updated_reservation.status == ReservationStatus.ACTIVE
    customer_request = db_session.get(CustomerRequest, request_id)

    assert customer_request is not None
    assert customer_request.admin_response == "The order is already being prepared."
    assert customer_request.reviewed_by_admin_id == admin_history[0].changed_by_admin_id


def test_admin_can_approve_return(
    client: TestClient,
    db_session: Session,
) -> None:
    email = "approve.return.customer@leasyt.example"
    customer_headers = _register_customer(client, email=email)
    customer = _get_customer(db_session, email)

    order = _create_order(
        db_session,
        user_id=customer.id,
        status_value=OrderStatus.DELIVERED,
    )
    reservation = _attach_active_reservation(db_session, order)

    submission = client.post(
        f"/api/v1/orders/{order.id}/requests",
        headers=customer_headers,
        json={
            "request_type": "return",
            "reason": "I have completed the rental.",
        },
    )

    assert submission.status_code == 201
    request_id = submission.json()["id"]

    admin_headers = _login_admin(client, db_session)

    response = client.patch(
        f"/api/v1/admin/requests/{request_id}/review",
        headers=admin_headers,
        json={
            "decision": "approved",
            "admin_response": "Return approved.",
        },
    )

    assert response.status_code == 200
    assert response.json()["status"] == "approved"

    db_session.expire_all()
    updated_reservation = db_session.get(InventoryReservation, reservation.id)
    assert updated_reservation is not None
    assert updated_reservation.status == ReservationStatus.ACTIVE

    updated_order = db_session.get(Order, order.id)
    assert updated_order is not None
    assert updated_order.status == OrderStatus.RETURNED
    history = db_session.scalars(
        select(OrderStatusHistory).where(
            OrderStatusHistory.order_id == order.id
        )
    ).all()

    admin_history = [
        item for item in history
        if item.new_status == OrderStatus.RETURNED
        and item.changed_by_admin_id is not None
    ]

    assert len(admin_history) == 1
    assert admin_history[0].previous_status == OrderStatus.RETURN_REQUESTED
    assert "approved" in admin_history[0].note.lower()


def test_admin_rejection_restores_delivered_status_after_return_request(
    client: TestClient,
    db_session: Session,
) -> None:
    email = "reject.return.customer@leasyt.example"
    customer_headers = _register_customer(client, email=email)
    customer = _get_customer(db_session, email)

    order = _create_order(
        db_session,
        user_id=customer.id,
        status_value=OrderStatus.DELIVERED,
    )

    submission = client.post(
        f"/api/v1/orders/{order.id}/requests",
        headers=customer_headers,
        json={
            "request_type": "return",
            "reason": "Please process my return.",
        },
    )

    assert submission.status_code == 201
    request_id = submission.json()["id"]

    admin_headers = _login_admin(client, db_session)

    response = client.patch(
        f"/api/v1/admin/requests/{request_id}/review",
        headers=admin_headers,
        json={
            "decision": "rejected",
            "admin_response": "Return request rejected.",
        },
    )

    assert response.status_code == 200

    db_session.expire_all()

    updated_order = db_session.get(Order, order.id)
    assert updated_order is not None
    assert updated_order.status == OrderStatus.DELIVERED
    history = db_session.scalars(
        select(OrderStatusHistory).where(
            OrderStatusHistory.order_id == order.id
        )
    ).all()

    admin_history = [
        item for item in history
        if item.new_status == OrderStatus.DELIVERED
        and item.changed_by_admin_id is not None
    ]

    assert len(admin_history) == 1
    assert admin_history[0].previous_status == OrderStatus.RETURN_REQUESTED
    assert "rejected" in admin_history[0].note.lower()

    db_session.expire_all()
    customer_request = db_session.get(CustomerRequest, request_id)

    assert customer_request is not None
    assert customer_request.reviewed_by_admin_id == admin_history[0].changed_by_admin_id


def test_admin_approval_extends_all_order_items_without_changing_price(
    client: TestClient,
    db_session: Session,
) -> None:
    email = "approve.extension.customer@leasyt.example"
    customer_headers = _register_customer(client, email=email)
    customer = _get_customer(db_session, email)

    today = date.today()
    start = today - timedelta(days=2)

    order = _create_order(
        db_session,
        user_id=customer.id,
        status_value=OrderStatus.DELIVERED,
        duration_days=10,
        rental_start=start,
        rental_end=start + timedelta(days=9),
    )
    reservation = _attach_active_reservation(db_session, order)

    original_subtotal = order.rental_subtotal

    submission = client.post(
        f"/api/v1/orders/{order.id}/requests",
        headers=customer_headers,
        json={
            "request_type": "extension",
            "reason": "I need two additional days.",
            "requested_extension_days": 2,
        },
    )

    assert submission.status_code == 201
    request_id = submission.json()["id"]

    admin_headers = _login_admin(client, db_session)

    response = client.patch(
        f"/api/v1/admin/requests/{request_id}/review",
        headers=admin_headers,
        json={
            "decision": "approved",
            "admin_response": "Extension approved.",
        },
    )

    assert response.status_code == 200
    assert response.json()["status"] == "approved"

    db_session.expire_all()

    updated_order = db_session.get(Order, order.id)
    assert updated_order is not None
    assert updated_order.status == OrderStatus.DELIVERED
    assert updated_order.rental_subtotal == original_subtotal

    items = db_session.scalars(
        select(OrderItem).where(OrderItem.order_id == order.id)
    ).all()

    assert len(items) == 1
    assert items[0].rental_duration_days == 12
    assert items[0].rental_end_date == start + timedelta(days=11)

    updated_reservation = db_session.get(InventoryReservation, reservation.id)
    assert updated_reservation is not None
    assert updated_reservation.status == ReservationStatus.ACTIVE
    assert updated_reservation.rental_end_date == start + timedelta(days=11)

    reservations = db_session.scalars(
        select(InventoryReservation).where(
            InventoryReservation.order_item_id == items[0].id
        )
    ).all()
    assert len(reservations) == 1

def test_admin_can_approve_extension_after_rental_period_expires_during_review(
    client: TestClient,
    db_session: Session,
) -> None:
    email = "delayed.extension.customer@leasyt.example"
    customer_headers = _register_customer(client, email=email)
    customer = _get_customer(db_session, email)

    today = date.today()
    start = today - timedelta(days=2)

    order = _create_order(
        db_session,
        user_id=customer.id,
        status_value=OrderStatus.DELIVERED,
        duration_days=10,
        rental_start=start,
        rental_end=start + timedelta(days=9),
    )
    reservation = _attach_active_reservation(db_session, order)

    submission = client.post(
        f"/api/v1/orders/{order.id}/requests",
        headers=customer_headers,
        json={
            "request_type": "extension",
            "reason": "I need two additional days.",
            "requested_extension_days": 2,
        },
    )

    assert submission.status_code == 201
    request_id = submission.json()["id"]

    item = db_session.scalar(
        select(OrderItem).where(OrderItem.order_id == order.id)
    )
    assert item is not None

    expired_end_date = today - timedelta(days=1)
    item.rental_end_date = expired_end_date
    db_session.commit()

    admin_headers = _login_admin(client, db_session)

    response = client.patch(
        f"/api/v1/admin/requests/{request_id}/review",
        headers=admin_headers,
        json={
            "decision": "approved",
            "admin_response": "Extension approved after review.",
        },
    )

    assert response.status_code == 200
    assert response.json()["status"] == "approved"

    db_session.expire_all()

    updated_item = db_session.scalar(
        select(OrderItem).where(OrderItem.order_id == order.id)
    )
    assert updated_item is not None
    assert updated_item.rental_duration_days == 12
    assert updated_item.rental_end_date == expired_end_date + timedelta(days=2)

    updated_reservation = db_session.get(InventoryReservation, reservation.id)
    assert updated_reservation is not None
    assert updated_reservation.status == ReservationStatus.ACTIVE
    assert updated_reservation.rental_end_date == updated_item.rental_end_date

    db_session.expire_all()
    customer_request = db_session.get(CustomerRequest, request_id)

    assert customer_request is not None
    assert customer_request.status == CustomerRequestStatus.APPROVED
    assert customer_request.admin_response == "Extension approved after review."
    assert customer_request.reviewed_by_admin_id is not None
    assert customer_request.reviewed_at is not None

def test_admin_cannot_review_same_request_twice(
    client: TestClient,
    db_session: Session,
) -> None:
    email = "double.review.customer@leasyt.example"
    customer_headers = _register_customer(client, email=email)
    customer = _get_customer(db_session, email)

    order = _create_order(
        db_session,
        user_id=customer.id,
    )

    submission = client.post(
        f"/api/v1/orders/{order.id}/requests",
        headers=customer_headers,
        json={
            "request_type": "cancellation",
            "reason": "Please cancel.",
        },
    )

    assert submission.status_code == 201
    request_id = submission.json()["id"]

    admin_headers = _login_admin(client, db_session)

    payload = {
        "decision": "approved",
        "admin_response": "Approved.",
    }

    first = client.patch(
        f"/api/v1/admin/requests/{request_id}/review",
        headers=admin_headers,
        json=payload,
    )

    second = client.patch(
        f"/api/v1/admin/requests/{request_id}/review",
        headers=admin_headers,
        json=payload,
    )

    assert first.status_code == 200
    assert second.status_code == 409


def test_admin_review_requires_authorized_role(
    client: TestClient,
    db_session: Session,
) -> None:
    email = "unauthorized.admin.customer@leasyt.example"
    customer_headers = _register_customer(client, email=email)
    customer = _get_customer(db_session, email)

    order = _create_order(
        db_session,
        user_id=customer.id,
    )

    submission = client.post(
        f"/api/v1/orders/{order.id}/requests",
        headers=customer_headers,
        json={
            "request_type": "cancellation",
            "reason": "Please cancel.",
        },
    )

    assert submission.status_code == 201
    request_id = submission.json()["id"]

    admin_headers = _login_admin(
        client,
        db_session,
        email="unauthorized.admin@leasyt.example",
        role_names=["warehouse_viewer"],
    )

    response = client.patch(
        f"/api/v1/admin/requests/{request_id}/review",
        headers=admin_headers,
        json={
            "decision": "approved",
            "admin_response": "Approved.",
        },
    )

    assert response.status_code == 403


def test_admin_request_list_requires_authentication(
    client: TestClient,
) -> None:
    response = client.get("/api/v1/admin/requests")
    assert response.status_code == 401


def test_rejection_requires_admin_explanation(
    client: TestClient,
    db_session: Session,
) -> None:
    email = "missing.explanation.customer@leasyt.example"
    customer_headers = _register_customer(client, email=email)
    customer = _get_customer(db_session, email)

    order = _create_order(
        db_session,
        user_id=customer.id,
    )

    submission = client.post(
        f"/api/v1/orders/{order.id}/requests",
        headers=customer_headers,
        json={
            "request_type": "cancellation",
            "reason": "Please cancel.",
        },
    )

    assert submission.status_code == 201
    request_id = submission.json()["id"]

    admin_headers = _login_admin(client, db_session)

    response = client.patch(
        f"/api/v1/admin/requests/{request_id}/review",
        headers=admin_headers,
        json={
            "decision": "rejected",
        },
    )

    assert response.status_code == 422
