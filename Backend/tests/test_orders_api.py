import pytest

from app.models import Inventory, WarehouseServiceArea
from app.services.serviceability_service import (
    get_product_available_quantity,
    resolve_warehouse_by_postal_code,
)

from collections.abc import Generator
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

from collections.abc import Iterator
from datetime import timedelta
from contextlib import contextmanager
from typing import Any

from app.api.v1.assistant import get_ai_settings_dep, get_rag_service
from app.core.assistant_rate_limit import InMemoryRateLimiter, get_rate_limiter
from app.services.ai.intent_classifier import AssistantIntent

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker
from app.services.reservation_service import create_reservation
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.core import security
from app.database.base import Base
from app.database.connection import get_db
from app.main import app
from app.models import (
    Cart,
    CartItem,
    CartStatus,
    Category,
    Coupon,
    DeliverySettings,
    DiscountType,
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
    RentalSettings,
    User,
    UserAddress,
    Warehouse,
    WarehouseServiceArea,
    InventoryReservation,
    ReservationStatus,
)
from app.models.customer_request import (
    CustomerRequest,
    CustomerRequestStatus,
    CustomerRequestType,
)
from app.models.payment import Refund, RefundStatus

TEST_JWT_SECRET = "test-only-jwt-secret-key-for-leasyt-auth-tests-32bytes"
TEST_JWT_ALGORITHM = "HS256"
TEST_ACCESS_TOKEN_EXPIRE_MINUTES = 30
DEFAULT_CUSTOMER_PASSWORD = "CustomerStrongPassword123!"

FIXED_DISCOUNT_TYPE = getattr(DiscountType, "FIXED", None) or getattr(
    DiscountType, "FIXED_AMOUNT"
)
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


def _future_date(days: int = 2) -> date:
    return date.today() + timedelta(days=days)


def _past_date(days: int = 1) -> date:
    return date.today() - timedelta(days=days)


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
    daily_rental_price: Decimal = Decimal("250.00"),
    security_deposit: Decimal = Decimal("1000.00"),
    is_active: bool = True,
) -> Product:
    product = Product(
        category_id=category_id,
        name=name,
        slug=slug,
        sku=sku,
        daily_rental_price=daily_rental_price,
        security_deposit=security_deposit,
        is_active=is_active,
    )
    db_session.add(product)
    db_session.commit()
    db_session.refresh(product)
    return product


def _create_user_address(
    db_session: Session,
    *,
    user_id: str,
    full_name: str = "Aarav Sharma",
    phone: str = "9876543210",
    address_line_1: str = "42 Residency Road",
    address_line_2: str | None = "Apt 3B",
    locality: str = "Ashok Nagar",
    landmark: str | None = "Near Metro Station",
    city: str = "Bengaluru",
    state: str = "Karnataka",
    postal_code: str = "560025",
    is_default: bool = True,
) -> UserAddress:
    address = UserAddress(
        user_id=user_id,
        full_name=full_name,
        phone=phone,
        address_line_1=address_line_1,
        address_line_2=address_line_2,
        locality=locality,
        landmark=landmark,
        city=city,
        state=state,
        postal_code=postal_code,
        is_default=is_default,
    )
    db_session.add(address)
    db_session.commit()
    db_session.refresh(address)
    return address

def _create_serviceable_inventory(
    db_session: Session,
    *,
    product_ids: list[str],
    postal_code: str = "560025",
    total_quantity: int = 10,
    reserved_quantity: int = 0,
) -> Warehouse:
    warehouse = Warehouse(
        name="Test Main Hub",
        code="TEST-HUB-01",
        address="10 Test Industrial Area",
        locality="Koramangala",
        city="Bengaluru",
        state="Karnataka",
        postal_code=postal_code,
        is_active=True,
    )
    db_session.add(warehouse)
    db_session.flush()

    service_area = WarehouseServiceArea(
        warehouse_id=warehouse.id,
        postal_code=postal_code,
        is_active=True,
    )
    db_session.add(service_area)

    for product_id in product_ids:
        db_session.add(
            Inventory(
                product_id=product_id,
                warehouse_id=warehouse.id,
                total_quantity=total_quantity,
                reserved_quantity=reserved_quantity,
            )
        )

    db_session.commit()
    db_session.refresh(warehouse)
    return warehouse

def _create_cart_with_item(
    db_session: Session,
    *,
    user_id: str,
    product_id: str,
    rental_start_date: date | None = None,
    rental_duration_days: int = 3,
    quantity: int = 1,
    cart_status: CartStatus = CartStatus.ACTIVE,
) -> Cart:
    cart = Cart(user_id=user_id, status=cart_status)
    db_session.add(cart)
    db_session.flush()

    item = CartItem(
        cart_id=cart.id,
        product_id=product_id,
        rental_start_date=rental_start_date or _future_date(2),
        rental_duration_days=rental_duration_days,
        quantity=quantity,
    )
    db_session.add(item)
    db_session.commit()
    db_session.refresh(cart)
    return cart


def _create_rental_settings(
    db_session: Session,
    *,
    min_rental_days: int = 1,
    max_rental_days: int = 14,
) -> RentalSettings:
    settings = RentalSettings(
        min_rental_days=min_rental_days,
        max_rental_days=max_rental_days,
    )
    db_session.add(settings)
    db_session.commit()
    db_session.refresh(settings)
    return settings


def _create_delivery_settings(
    db_session: Session,
    *,
    service_area: str = "Bengaluru",
    estimated_delivery_days: int = 2,
    delivery_fee: Decimal = Decimal("99.00"),
    free_delivery_threshold: Decimal = Decimal("1000.00"),
) -> DeliverySettings:
    settings = DeliverySettings(
        service_area=service_area,
        estimated_delivery_days=estimated_delivery_days,
        delivery_fee=delivery_fee,
        free_delivery_threshold=free_delivery_threshold,
    )
    db_session.add(settings)
    db_session.commit()
    db_session.refresh(settings)
    return settings


def _create_coupon(
    db_session: Session,
    *,
    code: str = "SAVE20",
    discount_type: DiscountType = DiscountType.PERCENTAGE,
    discount_value: Decimal = Decimal("20.00"),
    min_rental_subtotal: Decimal | None = None,
    max_discount_amount: Decimal | None = None,
    starts_at: datetime | None = None,
    expires_at: datetime | None = None,
    usage_limit: int | None = None,
    per_customer_limit: int | None = None,
    is_active: bool = True,
) -> Coupon:
    coupon = Coupon(
        code=code,
        discount_type=discount_type,
        discount_value=discount_value,
        min_rental_subtotal=min_rental_subtotal,
        max_discount_amount=max_discount_amount,
        starts_at=starts_at,
        expires_at=expires_at,
        usage_limit=usage_limit,
        per_customer_limit=per_customer_limit,
        is_active=is_active,
    )
    db_session.add(coupon)
    db_session.commit()
    db_session.refresh(coupon)
    return coupon


def test_create_order_requires_authentication(client: TestClient) -> None:
    payload = {
        "address_id": "addr-1",
        "payment_method": DEFAULT_PAYMENT_METHOD.value,
    }
    assert client.post("/api/v1/orders", json=payload).status_code == 401
    assert (
        client.post(
            "/api/v1/orders",
            json=payload,
            headers={"Authorization": "Bearer invalid-token"},
        ).status_code
        == 401
    )


def test_create_order_rejects_inactive_customer(
    client: TestClient, db_session: Session
) -> None:
    email = "inactive.order@leasyt.example"
    headers = _register_and_login_customer(client, email=email)
    user = db_session.scalar(select(User).where(User.email == email))
    assert user is not None
    user.is_active = False
    db_session.commit()

    response = client.post(
        "/api/v1/orders",
        json={
            "address_id": "addr-1",
            "payment_method": DEFAULT_PAYMENT_METHOD.value,
        },
        headers=headers,
    )
    assert response.status_code == 403


def test_create_order_rejects_omitted_address_id(
    client: TestClient, db_session: Session
) -> None:
    email = "omitted.addr@leasyt.example"
    headers = _register_and_login_customer(client, email=email)

    response = client.post(
        "/api/v1/orders",
        json={"payment_method": DEFAULT_PAYMENT_METHOD.value},
        headers=headers,
    )
    assert response.status_code == 422


def test_create_order_rejects_missing_or_other_customers_address(
    client: TestClient, db_session: Session
) -> None:
    email_a = "addr.a@leasyt.example"
    email_b = "addr.b@leasyt.example"
    headers_a = _register_and_login_customer(client, email=email_a)
    _register_and_login_customer(client, email=email_b)

    user_a = db_session.scalar(select(User).where(User.email == email_a))
    user_b = db_session.scalar(select(User).where(User.email == email_b))
    assert user_a is not None and user_b is not None

    _create_rental_settings(db_session)
    _create_delivery_settings(db_session)
    category = _create_category(db_session)
    product = _create_product(db_session, category_id=category.id)
    cart_a = _create_cart_with_item(db_session, user_id=user_a.id, product_id=product.id)
    address_b = _create_user_address(db_session, user_id=user_b.id)

    missing_resp = client.post(
        "/api/v1/orders",
        json={
            "address_id": "nonexistent-address-id",
            "payment_method": DEFAULT_PAYMENT_METHOD.value,
        },
        headers=headers_a,
    )
    assert missing_resp.status_code == 404

    blank_resp = client.post(
        "/api/v1/orders",
        json={
            "address_id": "   ",
            "payment_method": DEFAULT_PAYMENT_METHOD.value,
        },
        headers=headers_a,
    )
    assert blank_resp.status_code == 422

    other_resp = client.post(
        "/api/v1/orders",
        json={
            "address_id": address_b.id,
            "payment_method": DEFAULT_PAYMENT_METHOD.value,
        },
        headers=headers_a,
    )
    assert other_resp.status_code == 404

    db_session.expire_all()
    assert db_session.scalars(select(Order)).all() == []
    persisted_cart = db_session.scalar(select(Cart).where(Cart.id == cart_a.id))
    assert persisted_cart is not None
    assert persisted_cart.status == CartStatus.ACTIVE


def test_create_order_rejects_missing_or_empty_cart(
    client: TestClient, db_session: Session
) -> None:
    email = "empty.cart.order@leasyt.example"
    headers = _register_and_login_customer(client, email=email)
    user = db_session.scalar(select(User).where(User.email == email))
    assert user is not None

    _create_rental_settings(db_session)
    _create_delivery_settings(db_session)
    address = _create_user_address(db_session, user_id=user.id)

    resp_no_cart = client.post(
        "/api/v1/orders",
        json={
            "address_id": address.id,
            "payment_method": DEFAULT_PAYMENT_METHOD.value,
        },
        headers=headers,
    )
    assert resp_no_cart.status_code == 422

    cart = Cart(user_id=user.id, status=CartStatus.ACTIVE)
    db_session.add(cart)
    db_session.commit()

    resp_empty_cart = client.post(
        "/api/v1/orders",
        json={
            "address_id": address.id,
            "payment_method": DEFAULT_PAYMENT_METHOD.value,
        },
        headers=headers,
    )
    assert resp_empty_cart.status_code == 422


def test_create_order_rejects_inactive_product_and_inactive_category(
    client: TestClient, db_session: Session
) -> None:
    email_1 = "inactive.prod.order@leasyt.example"
    email_2 = "inactive.cat.order@leasyt.example"
    headers_1 = _register_and_login_customer(client, email=email_1)
    headers_2 = _register_and_login_customer(client, email=email_2)

    user_1 = db_session.scalar(select(User).where(User.email == email_1))
    user_2 = db_session.scalar(select(User).where(User.email == email_2))
    assert user_1 is not None and user_2 is not None

    _create_rental_settings(db_session)
    _create_delivery_settings(db_session)

    active_cat = _create_category(db_session, name="Active Cat", slug="active-cat", is_active=True)
    inactive_cat = _create_category(
        db_session, name="Inactive Cat", slug="inactive-cat", is_active=False
    )

    inactive_product = _create_product(
        db_session,
        category_id=active_cat.id,
        name="Inactive Product",
        slug="inactive-product",
        sku="SKU-INACT-P",
        is_active=False,
    )
    prod_in_inactive_cat = _create_product(
        db_session,
        category_id=inactive_cat.id,
        name="Product In Inactive Cat",
        slug="prod-inactive-cat",
        sku="SKU-INACT-C",
        is_active=True,
    )

    addr_1 = _create_user_address(db_session, user_id=user_1.id)
    addr_2 = _create_user_address(db_session, user_id=user_2.id)
    _create_cart_with_item(db_session, user_id=user_1.id, product_id=inactive_product.id)
    _create_cart_with_item(db_session, user_id=user_2.id, product_id=prod_in_inactive_cat.id)

    assert (
        client.post(
            "/api/v1/orders",
            json={"address_id": addr_1.id, "payment_method": DEFAULT_PAYMENT_METHOD.value},
            headers=headers_1,
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/orders",
            json={"address_id": addr_2.id, "payment_method": DEFAULT_PAYMENT_METHOD.value},
            headers=headers_2,
        ).status_code
        == 422
    )


def test_create_order_rejects_past_date_and_duration_bounds(
    client: TestClient, db_session: Session
) -> None:
    email = "bounds.order@leasyt.example"
    headers = _register_and_login_customer(client, email=email)
    user = db_session.scalar(select(User).where(User.email == email))
    assert user is not None

    _create_rental_settings(db_session, min_rental_days=3, max_rental_days=7)
    _create_delivery_settings(db_session)
    category = _create_category(db_session)
    product = _create_product(db_session, category_id=category.id)
    address = _create_user_address(db_session, user_id=user.id)
    _create_serviceable_inventory(
        db_session,
        product_ids=[product.id],
        postal_code=address.postal_code,
    )

    cart = _create_cart_with_item(
        db_session,
        user_id=user.id,
        product_id=product.id,
        rental_start_date=_past_date(1),
        rental_duration_days=4,
    )
    assert (
        client.post(
            "/api/v1/orders",
            json={"address_id": address.id, "payment_method": DEFAULT_PAYMENT_METHOD.value},
            headers=headers,
        ).status_code
        == 422
    )

    cart_item = db_session.scalar(select(CartItem).where(CartItem.cart_id == cart.id))
    assert cart_item is not None
    cart_item.rental_start_date = _future_date(2)
    cart_item.rental_duration_days = 2
    db_session.commit()

    assert (
        client.post(
            "/api/v1/orders",
            json={"address_id": address.id, "payment_method": DEFAULT_PAYMENT_METHOD.value},
            headers=headers,
        ).status_code
        == 422
    )

    cart_item.rental_duration_days = 8
    db_session.commit()

    assert (
        client.post(
            "/api/v1/orders",
            json={"address_id": address.id, "payment_method": DEFAULT_PAYMENT_METHOD.value},
            headers=headers,
        ).status_code
        == 422
    )


def test_create_order_returns_503_when_settings_missing(
    client: TestClient, db_session: Session
) -> None:
    email_1 = "missing.rental.settings@leasyt.example"
    email_2 = "missing.delivery.settings@leasyt.example"
    headers_1 = _register_and_login_customer(client, email=email_1)
    headers_2 = _register_and_login_customer(client, email=email_2)

    user_1 = db_session.scalar(select(User).where(User.email == email_1))
    user_2 = db_session.scalar(select(User).where(User.email == email_2))
    assert user_1 is not None and user_2 is not None

    category = _create_category(db_session)
    product = _create_product(db_session, category_id=category.id)
    addr_1 = _create_user_address(db_session, user_id=user_1.id)
    addr_2 = _create_user_address(db_session, user_id=user_2.id)
    _create_cart_with_item(db_session, user_id=user_1.id, product_id=product.id)
    _create_cart_with_item(db_session, user_id=user_2.id, product_id=product.id)

    # Configure DeliverySettings only -> missing RentalSettings returns 503
    delivery_settings = _create_delivery_settings(db_session)
    assert (
        client.post(
            "/api/v1/orders",
            json={"address_id": addr_1.id, "payment_method": DEFAULT_PAYMENT_METHOD.value},
            headers=headers_1,
        ).status_code
        == 503
    )

    # Remove DeliverySettings, configure RentalSettings only -> missing DeliverySettings returns 503
    db_session.delete(delivery_settings)
    db_session.commit()
    _create_rental_settings(db_session)
    assert (
        client.post(
            "/api/v1/orders",
            json={"address_id": addr_2.id, "payment_method": DEFAULT_PAYMENT_METHOD.value},
            headers=headers_2,
        ).status_code
        == 503
    )


def test_create_order_success_persists_snapshots_payment_history_and_converts_cart(
    client: TestClient, db_session: Session
) -> None:
    email = "success.order@leasyt.example"
    headers = _register_and_login_customer(client, email=email)
    user = db_session.scalar(select(User).where(User.email == email))
    assert user is not None

    _create_rental_settings(db_session, min_rental_days=1, max_rental_days=14)
    _create_delivery_settings(
        db_session,
        delivery_fee=Decimal("120.00"),
        free_delivery_threshold=Decimal("1000.00"),
    )
    category = _create_category(db_session, name="Cameras", slug="cameras")
    product = _create_product(
        db_session,
        category_id=category.id,
        name="Sony FX3",
        slug="sony-fx3",
        sku="CAM-SONY-FX3",
        daily_rental_price=Decimal("200.00"),
        security_deposit=Decimal("500.00"),
    )
    warehouse = _create_serviceable_inventory(
        db_session,
        product_ids=[product.id],
        postal_code="560038",
        total_quantity=10,
        reserved_quantity=2,
    )

    address = _create_user_address(
        db_session,
        user_id=user.id,
        full_name="Aarav Sharma",
        phone="9988776655",
        address_line_1="100 MG Road",
        address_line_2="Floor 2",
        locality="Indiranagar",
        landmark="Near Park",
        city="Bengaluru",
        state="Karnataka",
        postal_code="560038",
    )

    start_date = _future_date(3)
    cart = _create_cart_with_item(
        db_session,
        user_id=user.id,
        product_id=product.id,
        rental_start_date=start_date,
        rental_duration_days=2,
        quantity=2,
    )

    response = client.post(
        "/api/v1/orders",
        json={
            "address_id": address.id,
            "payment_method": DEFAULT_PAYMENT_METHOD.value,
        },
        headers=headers,
    )

    assert response.status_code == 201
    payload = response.json()
    assert payload["id"]
    assert payload["order_reference"]
    assert len(payload["order_reference"]) <= 32
    assert payload["status"] == OrderStatus.PENDING.value
    assert payload["payment_method"] == DEFAULT_PAYMENT_METHOD.value
    assert Decimal(payload["rental_subtotal"]) == Decimal("800.00")
    assert Decimal(payload["discount_amount"]) == Decimal("0.00")
    assert Decimal(payload["delivery_fee"]) == Decimal("120.00")
    assert Decimal(payload["security_deposit"]) == Decimal("1000.00")
    assert Decimal(payload["estimated_total"]) == Decimal("1920.00")
    assert payload["coupon_code_snapshot"] is None
    assert payload["payment_status"] == PaymentStatus.INITIATED.value

    expected_end_date = start_date + timedelta(days=1)
    assert len(payload["items"]) == 1
    item_resp = payload["items"][0]
    assert item_resp["product_id"] == product.id
    assert item_resp["product_name"] == "Sony FX3"
    assert item_resp["product_sku"] == "CAM-SONY-FX3"
    assert item_resp["category_name"] == "Cameras"
    assert Decimal(item_resp["daily_rental_price"]) == Decimal("200.00")
    assert Decimal(item_resp["security_deposit"]) == Decimal("500.00")
    assert item_resp["rental_start_date"] == start_date.isoformat()
    assert item_resp["rental_duration_days"] == 2
    assert item_resp["rental_end_date"] == expected_end_date.isoformat()
    assert item_resp["quantity"] == 2
    assert Decimal(item_resp["rental_subtotal"]) == Decimal("800.00")
    assert Decimal(item_resp["security_deposit_total"]) == Decimal("1000.00")
    assert Decimal(item_resp["estimated_total"]) == Decimal("1800.00")

    assert payload["address"] == {
        "recipient_name": "Aarav Sharma",
        "phone": "9988776655",
        "address_line_1": "100 MG Road",
        "address_line_2": "Floor 2",
        "locality": "Indiranagar",
        "landmark": "Near Park",
        "postal_code": "560038",
        "city": "Bengaluru",
        "state": "Karnataka",
    }

    db_session.expire_all()
    persisted_order = db_session.scalar(select(Order).where(Order.id == payload["id"]))
    assert persisted_order is not None
    assert persisted_order.status == OrderStatus.PENDING
    assert Decimal(persisted_order.estimated_total) == Decimal("1920.00")

    persisted_items = db_session.scalars(
        select(OrderItem).where(OrderItem.order_id == persisted_order.id)
    ).all()
    unchanged_inv = db_session.scalar(
        select(Inventory).where(
            Inventory.warehouse_id == warehouse.id,
            Inventory.product_id == product.id,
        )
    )
    assert unchanged_inv is not None
    reservations = db_session.scalars(
        select(InventoryReservation).where(
            InventoryReservation.order_item_id.in_(
                [item.id for item in persisted_items]
            )
        )
    ).all()

    assert len(reservations) == len(persisted_items)

    reservation = reservations[0]
    assert reservation.status == ReservationStatus.ACTIVE
    assert reservation.quantity == 2
    assert reservation.rental_start_date == start_date
    assert reservation.rental_end_date == expected_end_date
    assert reservation.inventory_id == unchanged_inv.id
    assert len(persisted_items) == 1
    assert persisted_items[0].product_name_snapshot == "Sony FX3"
    assert persisted_items[0].product_sku_snapshot == "CAM-SONY-FX3"
    assert persisted_items[0].category_name_snapshot == "Cameras"
    assert persisted_items[0].rental_end_date == expected_end_date

    persisted_addr = db_session.scalar(
        select(OrderAddress).where(OrderAddress.order_id == persisted_order.id)
    )
    assert persisted_addr is not None
    assert persisted_addr.recipient_name == "Aarav Sharma"
    assert persisted_addr.postal_code == "560038"

    history_rows = db_session.scalars(
        select(OrderStatusHistory).where(OrderStatusHistory.order_id == persisted_order.id)
    ).all()
    assert len(history_rows) == 1
    assert history_rows[0].previous_status is None
    assert history_rows[0].new_status == OrderStatus.PENDING
    assert history_rows[0].note == "Order placed by customer."
    assert history_rows[0].changed_by_admin_id is None

    payment = db_session.scalar(
        select(Payment).where(Payment.order_id == persisted_order.id)
    )
    assert payment is not None
    assert payment.status == PaymentStatus.INITIATED
    assert payment.payment_method == DEFAULT_PAYMENT_METHOD
    assert Decimal(payment.amount) == Decimal("1920.00")
    assert payment.currency == "INR"

    converted_cart = db_session.scalar(select(Cart).where(Cart.id == cart.id))
    assert converted_cart is not None
    assert converted_cart.status == CartStatus.CONVERTED
    assert (
        len(db_session.scalars(select(CartItem).where(CartItem.cart_id == cart.id)).all())
        == 1
    )

    assert unchanged_inv is not None
    assert unchanged_inv.total_quantity == 10
    assert unchanged_inv.reserved_quantity == 2

def test_create_order_rejects_unserviceable_postal_code(
    client: TestClient, db_session: Session
) -> None:
    email = "unserviceable.order@leasyt.example"
    headers = _register_and_login_customer(client, email=email)
    user = db_session.scalar(select(User).where(User.email == email))
    assert user is not None

    _create_rental_settings(db_session)
    _create_delivery_settings(db_session)

    category = _create_category(db_session)
    product = _create_product(db_session, category_id=category.id)
    address = _create_user_address(db_session, user_id=user.id)

    _create_cart_with_item(
        db_session,
        user_id=user.id,
        product_id=product.id,
    )

    response = client.post(
        "/api/v1/orders",
        json={
            "address_id": address.id,
            "payment_method": DEFAULT_PAYMENT_METHOD.value,
        },
        headers=headers,
    )

    assert response.status_code == 422
    assert response.json()["detail"] == (
        "Delivery is not currently available for this postal code."
    )
    assert db_session.scalars(select(Order)).all() == []

def test_create_order_rejects_insufficient_warehouse_stock(
    client: TestClient, db_session: Session
) -> None:
    email = "insufficient.stock@leasyt.example"
    headers = _register_and_login_customer(client, email=email)
    user = db_session.scalar(select(User).where(User.email == email))
    assert user is not None

    _create_rental_settings(db_session)
    _create_delivery_settings(db_session)

    category = _create_category(db_session)
    product = _create_product(
        db_session,
        category_id=category.id,
        name="Stock Test Camera",
    )
    address = _create_user_address(db_session, user_id=user.id)

    _create_serviceable_inventory(
        db_session,
        product_ids=[product.id],
        postal_code=address.postal_code,
        total_quantity=2,
        reserved_quantity=1,
    )

    _create_cart_with_item(
        db_session,
        user_id=user.id,
        product_id=product.id,
        quantity=2,
    )

    response = client.post(
        "/api/v1/orders",
        json={
            "address_id": address.id,
            "payment_method": DEFAULT_PAYMENT_METHOD.value,
        },
        headers=headers,
    )

    assert response.status_code == 422
    assert response.json()["detail"] == (
        f"Insufficient stock available for {product.name}."
    )
    assert db_session.scalars(select(Order)).all() == []

def test_create_order_reserves_cart_item_quantity(
    client: TestClient, db_session: Session
) -> None:
    email = "shared.inventory@leasyt.example"
    headers = _register_and_login_customer(client, email=email)
    user = db_session.scalar(select(User).where(User.email == email))
    assert user is not None

    _create_rental_settings(db_session)
    _create_delivery_settings(db_session)

    category = _create_category(db_session)
    product = _create_product(db_session, category_id=category.id)
    address = _create_user_address(db_session, user_id=user.id)

    warehouse = _create_serviceable_inventory(
        db_session,
        product_ids=[product.id],
        postal_code=address.postal_code,
        total_quantity=2,
    )

    start_date = _future_date(4)
    cart = _create_cart_with_item(
        db_session,
        user_id=user.id,
        product_id=product.id,
        rental_start_date=start_date,
        rental_duration_days=3,
        quantity=2,
    )

    response = client.post(
        "/api/v1/orders",
        json={
            "address_id": address.id,
            "payment_method": DEFAULT_PAYMENT_METHOD.value,
        },
        headers=headers,
    )

    assert response.status_code == 201
    assert len(response.json()["items"]) == 1

    order_items = db_session.scalars(
        select(OrderItem).where(OrderItem.order_id == response.json()["id"])
    ).all()

    reservations = db_session.scalars(
        select(InventoryReservation).where(
            InventoryReservation.order_item_id.in_(
                [item.id for item in order_items]
            )
        )
    ).all()

    assert len(reservations) == 1
    assert reservations[0].status == ReservationStatus.ACTIVE
    assert reservations[0].quantity == 2

    inventory = db_session.scalar(
        select(Inventory).where(
            Inventory.warehouse_id == warehouse.id,
            Inventory.product_id == product.id,
        )
    )
    assert inventory is not None
    assert inventory.total_quantity == 2
    assert inventory.reserved_quantity == 0


def test_create_order_rejects_checkout_when_existing_reservation_uses_stock(
    client: TestClient, db_session: Session
) -> None:
    email = "reservation.conflict@leasyt.example"
    headers = _register_and_login_customer(client, email=email)
    user = db_session.scalar(select(User).where(User.email == email))
    assert user is not None

    _create_rental_settings(db_session)
    _create_delivery_settings(db_session)

    category = _create_category(db_session)
    product = _create_product(db_session, category_id=category.id)
    address = _create_user_address(db_session, user_id=user.id)

    warehouse = _create_serviceable_inventory(
        db_session,
        product_ids=[product.id],
        postal_code=address.postal_code,
        total_quantity=1,
    )

    start_date = _future_date(4)
    end_date = start_date + timedelta(days=2)

    existing_order = Order(
        order_reference="TEST-EXISTING-RESERVATION",
        user_id=user.id,
        payment_method=DEFAULT_PAYMENT_METHOD,
    )
    db_session.add(existing_order)
    db_session.flush()

    existing_item = OrderItem(
        order_id=existing_order.id,
        product_id=product.id,
        product_name_snapshot=product.name,
        product_sku_snapshot=product.sku,
        category_name_snapshot=category.name,
        daily_rental_price_snapshot=product.daily_rental_price,
        security_deposit_snapshot=product.security_deposit,
        rental_start_date=start_date,
        rental_duration_days=3,
        rental_end_date=end_date,
        quantity=1,
    )
    db_session.add(existing_item)
    db_session.flush()

    inventory = db_session.scalar(
        select(Inventory).where(
            Inventory.warehouse_id == warehouse.id,
            Inventory.product_id == product.id,
        )
    )
    assert inventory is not None

    create_reservation(
        db_session,
        inventory_id=inventory.id,
        order_item_id=existing_item.id,
        quantity=1,
        rental_start_date=start_date,
        rental_end_date=end_date,
    )
    db_session.commit()

    cart = _create_cart_with_item(
        db_session,
        user_id=user.id,
        product_id=product.id,
        rental_start_date=start_date,
        rental_duration_days=3,
        quantity=1,
    )

    response = client.post(
        "/api/v1/orders",
        json={
            "address_id": address.id,
            "payment_method": DEFAULT_PAYMENT_METHOD.value,
        },
        headers=headers,
    )

    assert response.status_code == 422

    db_session.refresh(cart)
    assert cart.status == CartStatus.ACTIVE

    reservations = db_session.scalars(
        select(InventoryReservation).where(
            InventoryReservation.inventory_id == inventory.id
        )
    ).all()

    assert len(reservations) == 1
    assert reservations[0].status == ReservationStatus.ACTIVE
    assert reservations[0].order_item_id == existing_item.id


def test_create_order_allows_non_overlapping_existing_reservation(
    client: TestClient, db_session: Session
) -> None:
    email = "reservation.nonoverlap@leasyt.example"
    headers = _register_and_login_customer(client, email=email)
    user = db_session.scalar(select(User).where(User.email == email))
    assert user is not None

    _create_rental_settings(db_session)
    _create_delivery_settings(db_session)

    category = _create_category(db_session)
    product = _create_product(db_session, category_id=category.id)
    address = _create_user_address(db_session, user_id=user.id)

    warehouse = _create_serviceable_inventory(
        db_session,
        product_ids=[product.id],
        postal_code=address.postal_code,
        total_quantity=1,
    )

    existing_start = _future_date(4)
    existing_end = existing_start + timedelta(days=2)

    existing_order = Order(
        order_reference="TEST-NONOVERLAP-RESERVATION",
        user_id=user.id,
        payment_method=DEFAULT_PAYMENT_METHOD,
    )
    db_session.add(existing_order)
    db_session.flush()

    existing_item = OrderItem(
        order_id=existing_order.id,
        product_id=product.id,
        product_name_snapshot=product.name,
        product_sku_snapshot=product.sku,
        category_name_snapshot=category.name,
        daily_rental_price_snapshot=product.daily_rental_price,
        security_deposit_snapshot=product.security_deposit,
        rental_start_date=existing_start,
        rental_duration_days=3,
        rental_end_date=existing_end,
        quantity=1,
    )
    db_session.add(existing_item)
    db_session.flush()

    inventory = db_session.scalar(
        select(Inventory).where(
            Inventory.warehouse_id == warehouse.id,
            Inventory.product_id == product.id,
        )
    )
    assert inventory is not None

    create_reservation(
        db_session,
        inventory_id=inventory.id,
        order_item_id=existing_item.id,
        quantity=1,
        rental_start_date=existing_start,
        rental_end_date=existing_end,
    )
    db_session.commit()

    cart = _create_cart_with_item(
        db_session,
        user_id=user.id,
        product_id=product.id,
        rental_start_date=existing_end + timedelta(days=1),
        rental_duration_days=3,
        quantity=1,
    )

    response = client.post(
        "/api/v1/orders",
        json={
            "address_id": address.id,
            "payment_method": DEFAULT_PAYMENT_METHOD.value,
        },
        headers=headers,
    )

    assert response.status_code == 201

    db_session.refresh(cart)
    assert cart.status != CartStatus.ACTIVE

    reservations = db_session.scalars(
        select(InventoryReservation).where(
            InventoryReservation.inventory_id == inventory.id
        )
    ).all()

    assert len(reservations) == 2
    assert all(r.status == ReservationStatus.ACTIVE for r in reservations)
    assert sum(r.quantity for r in reservations) == 2


def test_create_order_rejects_product_without_inventory_record(
    client: TestClient, db_session: Session
) -> None:
    email = "missing.inventory@leasyt.example"
    headers = _register_and_login_customer(client, email=email)
    user = db_session.scalar(select(User).where(User.email == email))
    assert user is not None

    _create_rental_settings(db_session)
    _create_delivery_settings(db_session)

    category = _create_category(db_session)
    product = _create_product(db_session, category_id=category.id)
    address = _create_user_address(db_session, user_id=user.id)

    warehouse = _create_serviceable_inventory(
        db_session,
        product_ids=[],
        postal_code=address.postal_code,
        total_quantity=10,
    )

    cart = _create_cart_with_item(
        db_session,
        user_id=user.id,
        product_id=product.id,
        rental_start_date=_future_date(4),
        rental_duration_days=3,
        quantity=1,
    )

    response = client.post(
        "/api/v1/orders",
        json={
            "address_id": address.id,
            "payment_method": DEFAULT_PAYMENT_METHOD.value,
        },
        headers=headers,
    )

    assert response.status_code == 422

    db_session.refresh(cart)
    assert cart.status == CartStatus.ACTIVE

    inventory = db_session.scalar(
        select(Inventory).where(
            Inventory.warehouse_id == warehouse.id,
            Inventory.product_id == product.id,
        )
    )
    assert inventory is None

    orders = db_session.scalars(
        select(Order).where(Order.user_id == user.id)
    ).all()
    assert len(orders) == 0

    reservations = db_session.scalars(
        select(InventoryReservation)
    ).all()
    assert len(reservations) == 0

def test_create_order_zero_total_skips_payment_creation(
    client: TestClient, db_session: Session
) -> None:
    email = "zero.total.order@leasyt.example"
    headers = _register_and_login_customer(client, email=email)
    user = db_session.scalar(select(User).where(User.email == email))
    assert user is not None

    _create_rental_settings(db_session)
    _create_delivery_settings(
        db_session,
        delivery_fee=Decimal("50.00"),
        free_delivery_threshold=Decimal("0.00"),
    )
    category = _create_category(db_session)
    product = _create_product(
        db_session,
        category_id=category.id,
        daily_rental_price=Decimal("200.00"),
        security_deposit=Decimal("0.00"),
    )
    address = _create_user_address(db_session, user_id=user.id)
    _create_serviceable_inventory(
        db_session,
        product_ids=[product.id],
        postal_code=address.postal_code,
    )
    _create_cart_with_item(
        db_session,
        user_id=user.id,
        product_id=product.id,
        rental_duration_days=2,
        quantity=1,
    )
    _create_coupon(
        db_session,
        code="FREE100",
        discount_type=DiscountType.PERCENTAGE,
        discount_value=Decimal("100.00"),
    )

    response = client.post(
        "/api/v1/orders",
        json={
            "address_id": address.id,
            "payment_method": DEFAULT_PAYMENT_METHOD.value,
            "coupon_code": "free100",
        },
        headers=headers,
    )

    assert response.status_code == 201
    payload = response.json()
    assert Decimal(payload["estimated_total"]) == Decimal("0.00")
    assert payload["payment_status"] is None

    assert (
        db_session.scalar(select(Payment).where(Payment.order_id == payload["id"]))
        is None
    )


def test_create_order_coupon_recalculation_cap_and_delivery_threshold(
    client: TestClient, db_session: Session
) -> None:
    email_pct = "coupon.pct.order@leasyt.example"
    email_fix = "coupon.fix.order@leasyt.example"
    headers_pct = _register_and_login_customer(client, email=email_pct)
    headers_fix = _register_and_login_customer(client, email=email_fix)

    user_pct = db_session.scalar(select(User).where(User.email == email_pct))
    user_fix = db_session.scalar(select(User).where(User.email == email_fix))
    assert user_pct is not None and user_fix is not None

    _create_rental_settings(db_session)
    _create_delivery_settings(
        db_session,
        delivery_fee=Decimal("150.00"),
        free_delivery_threshold=Decimal("900.00"),
    )
    category = _create_category(db_session)
    product = _create_product(
        db_session,
        category_id=category.id,
        daily_rental_price=Decimal("500.00"),
        security_deposit=Decimal("2000.00"),
    )
    addr_pct = _create_user_address(db_session, user_id=user_pct.id)
    addr_fix = _create_user_address(db_session, user_id=user_fix.id)
    _create_serviceable_inventory(
        db_session,
        product_ids=[product.id],
        postal_code=addr_pct.postal_code,
    )

    _create_cart_with_item(
        db_session,
        user_id=user_pct.id,
        product_id=product.id,
        rental_duration_days=2,
        quantity=1,
    )
    _create_cart_with_item(
        db_session,
        user_id=user_fix.id,
        product_id=product.id,
        rental_duration_days=2,
        quantity=1,
    )

    _create_coupon(
        db_session,
        code="CAP250",
        discount_type=DiscountType.PERCENTAGE,
        discount_value=Decimal("50.00"),
        max_discount_amount=Decimal("250.00"),
    )
    _create_coupon(
        db_session,
        code="FLAT100",
        discount_type=FIXED_DISCOUNT_TYPE,
        discount_value=Decimal("100.00"),
    )

    resp_pct = client.post(
        "/api/v1/orders",
        json={
            "address_id": addr_pct.id,
            "payment_method": DEFAULT_PAYMENT_METHOD.value,
            "coupon_code": "  cap250  ",
        },
        headers=headers_pct,
    )
    assert resp_pct.status_code == 201
    p_pct = resp_pct.json()
    assert p_pct["coupon_code_snapshot"] == "CAP250"
    assert Decimal(p_pct["rental_subtotal"]) == Decimal("1000.00")
    assert Decimal(p_pct["discount_amount"]) == Decimal("250.00")
    assert Decimal(p_pct["delivery_fee"]) == Decimal("150.00")
    assert Decimal(p_pct["security_deposit"]) == Decimal("2000.00")
    assert Decimal(p_pct["estimated_total"]) == Decimal("2900.00")

    resp_fix = client.post(
        "/api/v1/orders",
        json={
            "address_id": addr_fix.id,
            "payment_method": DEFAULT_PAYMENT_METHOD.value,
            "coupon_code": "FLAT100",
        },
        headers=headers_fix,
    )
    assert resp_fix.status_code == 201
    p_fix = resp_fix.json()
    assert p_fix["coupon_code_snapshot"] == "FLAT100"
    assert Decimal(p_fix["discount_amount"]) == Decimal("100.00")
    assert Decimal(p_fix["delivery_fee"]) == Decimal("0.00")
    assert Decimal(p_fix["estimated_total"]) == Decimal("2900.00")


def test_create_order_rejects_invalid_expired_and_min_subtotal_coupons(
    client: TestClient, db_session: Session
) -> None:
    email = "bad.coupon.order@leasyt.example"
    headers = _register_and_login_customer(client, email=email)
    user = db_session.scalar(select(User).where(User.email == email))
    assert user is not None

    _create_rental_settings(db_session)
    _create_delivery_settings(db_session)
    category = _create_category(db_session)
    product = _create_product(
        db_session,
        category_id=category.id,
        daily_rental_price=Decimal("200.00"),
    )
    address = _create_user_address(db_session, user_id=user.id)
    _create_serviceable_inventory(
        db_session,
        product_ids=[product.id],
        postal_code=address.postal_code,
    )

    cart = _create_cart_with_item(
        db_session,
        user_id=user.id,
        product_id=product.id,
        rental_duration_days=2,
        quantity=1,
    )

    _create_coupon(
        db_session,
        code="EXPIRED",
        expires_at=datetime.now(timezone.utc) - timedelta(hours=1),
    )
    _create_coupon(
        db_session,
        code="MIN1000",
        min_rental_subtotal=Decimal("1000.00"),
    )

    assert (
        client.post(
            "/api/v1/orders",
            json={
                "address_id": address.id,
                "payment_method": DEFAULT_PAYMENT_METHOD.value,
                "coupon_code": "UNKNOWN",
            },
            headers=headers,
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/api/v1/orders",
            json={
                "address_id": address.id,
                "payment_method": DEFAULT_PAYMENT_METHOD.value,
                "coupon_code": "EXPIRED",
            },
            headers=headers,
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/orders",
            json={
                "address_id": address.id,
                "payment_method": DEFAULT_PAYMENT_METHOD.value,
                "coupon_code": "MIN1000",
            },
            headers=headers,
        ).status_code
        == 422
    )

    db_session.expire_all()
    persisted_cart = db_session.scalar(select(Cart).where(Cart.id == cart.id))
    assert persisted_cart is not None
    assert persisted_cart.status == CartStatus.ACTIVE
    assert db_session.scalars(select(Order)).all() == []


def test_create_order_rolls_back_atomically_on_database_failure(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    email = "rollback.order@leasyt.example"
    headers = _register_and_login_customer(client, email=email)
    user = db_session.scalar(select(User).where(User.email == email))
    assert user is not None

    _create_rental_settings(db_session)
    _create_delivery_settings(db_session)
    category = _create_category(db_session)
    product = _create_product(db_session, category_id=category.id)
    address = _create_user_address(db_session, user_id=user.id)
    _create_serviceable_inventory(
        db_session,
        product_ids=[product.id],
        postal_code=address.postal_code,
    )
    cart = _create_cart_with_item(db_session, user_id=user.id, product_id=product.id)

    original_commit = Session.commit
    failure_triggered = False

    def _failing_commit(self: Session) -> None:
        nonlocal failure_triggered
        if any(isinstance(obj, Order) for obj in self.new) or any(
            isinstance(obj, Order) for obj in self.identity_map.values()
        ):
            failure_triggered = True
            raise SQLAlchemyError("simulated commit failure")
        original_commit(self)

    monkeypatch.setattr(Session, "commit", _failing_commit)

    response = client.post(
        "/api/v1/orders",
        json={
            "address_id": address.id,
            "payment_method": DEFAULT_PAYMENT_METHOD.value,
        },
        headers=headers,
    )

    assert failure_triggered is True
    assert response.status_code == 500
    assert "simulated commit failure" not in response.json()["detail"]

    db_session.expire_all()
    assert db_session.scalars(select(Order)).all() == []
    assert db_session.scalars(select(OrderItem)).all() == []
    assert db_session.scalars(select(InventoryReservation)).all() == []
    assert db_session.scalars(select(OrderAddress)).all() == []
    assert db_session.scalars(select(OrderStatusHistory)).all() == []
    assert db_session.scalars(select(Payment)).all() == []

    persisted_cart = db_session.scalar(select(Cart).where(Cart.id == cart.id))
    assert persisted_cart is not None
    assert persisted_cart.status == CartStatus.ACTIVE

@contextmanager
def _assistant_overrides() -> Iterator[None]:
    """Override assistant dependencies for deterministic tests without clearing other overrides."""
    targets = (get_ai_settings_dep, get_rag_service, get_rate_limiter)
    sentinel = object()
    previous = {key: app.dependency_overrides.get(key, sentinel) for key in targets}

    enabled_ai_settings = get_ai_settings_dep().model_copy(update={"AI_ENABLED": True})
    # VERIFY: confirm InMemoryRateLimiter constructor arguments in app/core/assistant_rate_limit.py
    fresh_limiter = InMemoryRateLimiter(
        max_requests=100,
        window_seconds=60,
    )

    app.dependency_overrides[get_ai_settings_dep] = lambda: enabled_ai_settings
    app.dependency_overrides[get_rag_service] = lambda: object()
    app.dependency_overrides[get_rate_limiter] = lambda: fresh_limiter
    try:
        yield
    finally:
        for key, original in previous.items():
            if original is sentinel:
                app.dependency_overrides.pop(key, None)
            else:
                app.dependency_overrides[key] = original


def _collect_dict_keys(payload: Any) -> set[str]:
    """Recursively collect all dictionary keys from a JSON response structure."""
    keys: set[str] = set()
    if isinstance(payload, dict):
        for key, value in payload.items():
            keys.add(key)
            keys.update(_collect_dict_keys(value))
    elif isinstance(payload, list):
        for item in payload:
            keys.update(_collect_dict_keys(item))
    return keys


def _create_persisted_customer_order(
    client: TestClient,
    db_session: Session,
    *,
    full_name: str = "Aarav Sharma",
    email: str = "aarav.sharma@leasyt.example",
    category_name: str = "Cameras",
    category_slug: str = "cameras",
    product_name: str = "Sony A7 IV",
    product_slug: str = "sony-a7-iv",
    sku: str = "CAM-SONY-A7IV",
    address_line_1: str = "42 Residency Road",
    phone: str = "9876543210",
    postal_code: str = "560025",
) -> tuple[dict[str, str], Product, dict[str, Any]]:
    """Create a real customer order through the existing setup helpers and order API."""
    headers = _register_and_login_customer(
        client,
        full_name=full_name,
        email=email,
    )
    user = db_session.scalar(select(User).where(User.email == email))
    assert user is not None

    if db_session.scalar(select(RentalSettings).limit(1)) is None:
        _create_rental_settings(db_session)
    if db_session.scalar(select(DeliverySettings).limit(1)) is None:
        _create_delivery_settings(db_session)

    category = db_session.scalar(select(Category).where(Category.slug == category_slug))
    if category is None:
        category = _create_category(db_session, name=category_name, slug=category_slug)

    product = _create_product(
        db_session,
        category_id=category.id,
        name=product_name,
        slug=product_slug,
        sku=sku,
    )

    # VERIFY: confirm exact Warehouse and Inventory fields against
    # test_create_order_success_persists_snapshots_payment_history_and_converts_cart
    warehouse = Warehouse(
        name="Main Hub",
        code="HUB-01",
        address="10 Industrial Area",
        locality="Koramangala",
        city="Bengaluru",
        state="Karnataka",
        postal_code="560034",
        is_active=True,
    )
    db_session.add(warehouse)
    db_session.flush()

    inventory = Inventory(
        product_id=product.id,
        warehouse_id=warehouse.id,
        total_quantity=10,
        reserved_quantity=0,
    )
    db_session.add(inventory)
    service_area = WarehouseServiceArea(
        warehouse_id=warehouse.id,
        postal_code=postal_code,
        is_active=True,
    )
    db_session.add(service_area)
    db_session.commit()

    address = _create_user_address(
        db_session,
        user_id=user.id,
        full_name=full_name,
        phone=phone,
        address_line_1=address_line_1,
        postal_code=postal_code,
    )
    _create_cart_with_item(
        db_session,
        user_id=user.id,
        product_id=product.id,
        rental_start_date=_future_date(2),
        rental_duration_days=3,
        quantity=1,
    )

    # VERIFY: confirm exact POST /api/v1/orders payload keys against
    # test_create_order_success_persists_snapshots_payment_history_and_converts_cart
    order_response = client.post(
        "/api/v1/orders",
        json={
            "address_id": address.id,
            "payment_method": DEFAULT_PAYMENT_METHOD.value,
        },
        headers=headers,
    )
    assert order_response.status_code in (200, 201), order_response.text
    order_data = order_response.json()
    return headers, product, order_data


def test_assistant_customer_order_lookup_requires_authentication(
    client: TestClient,
) -> None:
    with _assistant_overrides():
        response = client.post(
            "/api/v1/assistant/turn",
            json={"message": "Show me my recent orders."},
        )

    assert response.status_code == 401
    assert response.headers.get("www-authenticate") == "Bearer"


def test_assistant_customer_order_lookup_by_reference_returns_owned_order(
    client: TestClient,
    db_session: Session,
) -> None:
    headers, product, order_data = _create_persisted_customer_order(client, db_session)
    order_ref = order_data["order_reference"]

    with _assistant_overrides():
        response = client.post(
            "/api/v1/assistant/turn",
            json={"message": f"Check the status of order {order_ref}"},
            headers=headers,
        )

    assert response.status_code == 200
    body = response.json()
    assert body["intent"] == AssistantIntent.CUSTOMER_ORDER_QUERY.value
    assert body["status"] == "ok"
    assert body["grounded"] is True
    assert order_ref in body["answer"]

    orders = body["customer_data"]["orders"]
    assert len(orders) == 1

    order_summary = orders[0]
    assert order_summary["id"] == order_data["id"]
    assert order_summary["order_reference"] == order_ref
    assert order_summary["status"] == order_data["status"]
    assert Decimal(order_summary["estimated_total"]) == Decimal(
        str(order_data["estimated_total"])
    )

    assert len(order_summary["items"]) == 1
    item = order_summary["items"][0]
    assert item["product_id"] == product.id
    assert item["product_name_snapshot"] == product.name
    assert item["quantity"] == 1
    assert item["rental_duration_days"] == 3


def test_assistant_customer_recent_orders_returns_authenticated_customers_orders(
    client: TestClient,
    db_session: Session,
) -> None:
    headers, _, order_data = _create_persisted_customer_order(client, db_session)
    order_ref = order_data["order_reference"]

    with _assistant_overrides():
        response = client.post(
            "/api/v1/assistant/turn",
            json={"message": "Show me my recent orders."},
            headers=headers,
        )

    assert response.status_code == 200
    body = response.json()
    assert body["intent"] == AssistantIntent.CUSTOMER_ORDER_QUERY.value
    assert body["status"] == "ok"
    assert body["grounded"] is True
    assert order_ref in body["answer"]

    orders = body["customer_data"]["orders"]
    assert len(orders) == 1
    assert orders[0]["order_reference"] == order_ref
    assert orders[0]["status"] == order_data["status"]
    assert orders[0]["items"] == []


def test_assistant_customer_order_lookup_isolates_other_customers_order(
    client: TestClient,
    db_session: Session,
) -> None:
    _, product, customer_a_order = _create_persisted_customer_order(
        client,
        db_session,
        full_name="Aarav Sharma",
        email="aarav.sharma@leasyt.example",
    )
    customer_a_ref = customer_a_order["order_reference"]

    customer_b_headers = _register_and_login_customer(
        client,
        full_name="Diya Nair",
        email="diya.nair@leasyt.example",
    )

    with _assistant_overrides():
        response = client.post(
            "/api/v1/assistant/turn",
            json={"message": f"Check the status of my order {customer_a_ref}"},
            headers=customer_b_headers,
        )

    assert response.status_code == 200
    body = response.json()
    assert body["intent"] == AssistantIntent.CUSTOMER_ORDER_QUERY.value
    assert body["status"] == "no_results"
    assert body["grounded"] is False
    assert body["customer_data"]["orders"] == []
    assert product.name not in body["answer"]


def test_assistant_customer_order_lookup_unknown_reference_returns_no_results(
    client: TestClient,
) -> None:
    headers = _register_and_login_customer(client)
    unknown_ref = "ORD-20261225-DEADBEEF"

    with _assistant_overrides():
        response = client.post(
            "/api/v1/assistant/turn",
            json={"message": f"Tell me about my order {unknown_ref}"},
            headers=headers,
        )

    assert response.status_code == 200
    body = response.json()
    assert body["intent"] == AssistantIntent.CUSTOMER_ORDER_QUERY.value
    assert body["status"] == "no_results"
    assert body["grounded"] is False
    assert body["customer_data"]["orders"] == []


def test_assistant_customer_order_lookup_multiple_references_returns_clarification(
    client: TestClient,
) -> None:
    headers = _register_and_login_customer(client)

    with _assistant_overrides():
        response = client.post(
            "/api/v1/assistant/turn",
            json={
                "message": (
                    "Check order ORD-20261225-A1B2C3D4 and ORD-20261225-11223344"
                )
            },
            headers=headers,
        )

    assert response.status_code == 200
    body = response.json()
    assert body["intent"] == AssistantIntent.CUSTOMER_ORDER_QUERY.value
    assert body["status"] == "clarification"
    assert body["grounded"] is False
    assert body["customer_data"] is None
    assert "one order reference" in body["answer"].lower()


def test_assistant_customer_order_lookup_excludes_sensitive_fields(
    client: TestClient,
    db_session: Session,
) -> None:
    secret_sku = "INTERNAL-SKU-9988"
    street_address = "42 Residency Road"
    postal_code = "560025"
    phone = "9876543210"

    headers, _, order_data = _create_persisted_customer_order(
        client,
        db_session,
        sku=secret_sku,
        address_line_1=street_address,
        postal_code=postal_code,
        phone=phone,
    )
    order_ref = order_data["order_reference"]

    with _assistant_overrides():
        response = client.post(
            "/api/v1/assistant/turn",
            json={"message": f"Check the status of my order {order_ref}"},
            headers=headers,
        )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["customer_data"]["payments"] == []
    assert body["customer_data"]["refunds"] == []
    assert body["customer_data"]["requests"] == []

    all_keys = _collect_dict_keys(body)
    forbidden_keys = {
        "product_sku",
        "product_sku_snapshot",
        "address",
        "delivery_address",
        "address_line_1",
        "address_line_2",
        "postal_code",
        "phone",
        "payment_id",
        "status_history",
        "user_id",
    }
    assert forbidden_keys.isdisjoint(all_keys)

    raw_response = response.text
    assert secret_sku not in raw_response
    assert street_address not in raw_response
    assert postal_code not in raw_response
    assert phone not in raw_response

def test_resolve_warehouse_by_postal_code_returns_active_warehouse(
    db_session: Session,
) -> None:
    category = _create_category(db_session)
    product = _create_product(db_session, category_id=category.id)
    warehouse = _create_serviceable_inventory(
        db_session,
        product_ids=[product.id],
        postal_code="560025",
    )

    resolved = resolve_warehouse_by_postal_code(db_session, "560025")
    assert resolved is not None
    assert resolved.id == warehouse.id

    resolved_trimmed = resolve_warehouse_by_postal_code(db_session, " 560025 ")
    assert resolved_trimmed is not None
    assert resolved_trimmed.id == warehouse.id


def test_resolve_warehouse_by_postal_code_returns_none_for_unmapped_pin(
    db_session: Session,
) -> None:
    assert resolve_warehouse_by_postal_code(db_session, "560099") is None


def test_resolve_warehouse_by_postal_code_rejects_inactive_service_area(
    db_session: Session,
) -> None:
    category = _create_category(db_session)
    product = _create_product(db_session, category_id=category.id)
    _create_serviceable_inventory(
        db_session,
        product_ids=[product.id],
        postal_code="560025",
    )

    service_area = db_session.scalar(
        select(WarehouseServiceArea).where(
            WarehouseServiceArea.postal_code == "560025"
        )
    )
    assert service_area is not None
    service_area.is_active = False
    db_session.commit()

    assert resolve_warehouse_by_postal_code(db_session, "560025") is None


def test_resolve_warehouse_by_postal_code_rejects_inactive_warehouse(
    db_session: Session,
) -> None:
    category = _create_category(db_session)
    product = _create_product(db_session, category_id=category.id)
    warehouse = _create_serviceable_inventory(
        db_session,
        product_ids=[product.id],
        postal_code="560025",
    )
    warehouse.is_active = False
    db_session.commit()

    assert resolve_warehouse_by_postal_code(db_session, "560025") is None


def test_get_product_available_quantity_returns_unreserved_stock(
    db_session: Session,
) -> None:
    category = _create_category(db_session)
    product = _create_product(db_session, category_id=category.id)
    warehouse = _create_serviceable_inventory(
        db_session,
        product_ids=[product.id],
        total_quantity=10,
        reserved_quantity=3,
    )

    available = get_product_available_quantity(
        db_session,
        product_id=product.id,
        warehouse_id=warehouse.id,
    )
    assert available == 7


def test_get_product_available_quantity_returns_zero_when_inventory_missing(
    db_session: Session,
) -> None:
    category = _create_category(db_session)
    product = _create_product(db_session, category_id=category.id)
    warehouse = _create_serviceable_inventory(
        db_session,
        product_ids=[product.id],
    )

    inventory = db_session.scalar(
        select(Inventory).where(
            Inventory.product_id == product.id,
            Inventory.warehouse_id == warehouse.id,
        )
    )
    assert inventory is not None
    db_session.delete(inventory)
    db_session.commit()

    available = get_product_available_quantity(
        db_session,
        product_id=product.id,
        warehouse_id=warehouse.id,
    )
    assert available == 0


def test_get_product_available_quantity_returns_zero_for_inactive_product(
    db_session: Session,
) -> None:
    category = _create_category(db_session)
    product = _create_product(db_session, category_id=category.id)
    warehouse = _create_serviceable_inventory(
        db_session,
        product_ids=[product.id],
        total_quantity=10,
        reserved_quantity=2,
    )
    product.is_active = False
    db_session.commit()

    available = get_product_available_quantity(
        db_session,
        product_id=product.id,
        warehouse_id=warehouse.id,
    )
    assert available == 0


def test_get_product_available_quantity_returns_zero_for_inactive_category(
    db_session: Session,
) -> None:
    category = _create_category(db_session)
    product = _create_product(db_session, category_id=category.id)
    warehouse = _create_serviceable_inventory(
        db_session,
        product_ids=[product.id],
        total_quantity=10,
        reserved_quantity=2,
    )
    category.is_active = False
    db_session.commit()

    available = get_product_available_quantity(
        db_session,
        product_id=product.id,
        warehouse_id=warehouse.id,
    )
    assert available == 0


def test_get_product_available_quantity_returns_zero_for_inactive_warehouse(
    db_session: Session,
) -> None:
    category = _create_category(db_session)
    product = _create_product(db_session, category_id=category.id)
    warehouse = _create_serviceable_inventory(
        db_session,
        product_ids=[product.id],
        total_quantity=10,
        reserved_quantity=2,
    )
    warehouse.is_active = False
    db_session.commit()

    available = get_product_available_quantity(
        db_session,
        product_id=product.id,
        warehouse_id=warehouse.id,
    )
    assert available == 0


def test_serviceability_api_returns_true_for_mapped_active_pin(
    client: TestClient, db_session: Session
) -> None:
    category = _create_category(db_session)
    product = _create_product(db_session, category_id=category.id)
    _create_serviceable_inventory(
        db_session,
        product_ids=[product.id],
        postal_code="560025",
    )

    resp = client.get("/api/v1/serviceability/560025")
    assert resp.status_code == 200
    data = resp.json()
    assert data["postal_code"] == "560025"
    assert data["serviceable"] is True
    assert isinstance(data["message"], str)
    assert data["message"]
    assert "warehouse_id" not in data


def test_serviceability_api_returns_false_for_unmapped_pin(
    client: TestClient,
) -> None:
    resp = client.get("/api/v1/serviceability/560099")
    assert resp.status_code == 200
    data = resp.json()
    assert data["postal_code"] == "560099"
    assert data["serviceable"] is False
    assert isinstance(data["message"], str)
    assert data["message"]


@pytest.mark.parametrize(
    "invalid_pin",
    ["5600", "5600012", "56000a", "abcdef", "560-01"],
)
def test_serviceability_api_rejects_malformed_postal_codes(
    client: TestClient, invalid_pin: str
) -> None:
    resp = client.get(f"/api/v1/serviceability/{invalid_pin}")
    assert resp.status_code == 422