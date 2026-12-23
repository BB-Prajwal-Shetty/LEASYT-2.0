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
    Cart,
    CartItem,
    CartStatus,
    Category,
    Coupon,
    DiscountType,
    Order,
    OrderStatus,
    PaymentMethod,
    Product,
    User,
)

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


def _create_cart_with_item(
    db_session: Session,
    *,
    user_id: str,
    product_id: str,
    rental_duration_days: int = 2,
    quantity: int = 1,
) -> Cart:
    cart = Cart(user_id=user_id, status=CartStatus.ACTIVE)
    db_session.add(cart)
    db_session.flush()

    item = CartItem(
        cart_id=cart.id,
        product_id=product_id,
        rental_start_date=date.today() + timedelta(days=2),
        rental_duration_days=rental_duration_days,
        quantity=quantity,
    )
    db_session.add(item)
    db_session.commit()
    db_session.refresh(cart)
    return cart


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


def _create_order(
    db_session: Session,
    *,
    user_id: str,
    order_reference: str,
    coupon: Coupon | None = None,
    status_value: OrderStatus = OrderStatus.CONFIRMED,
    payment_method: PaymentMethod = DEFAULT_PAYMENT_METHOD,
    rental_subtotal: Decimal = Decimal("500.00"),
    discount_amount: Decimal = Decimal("100.00"),
    delivery_fee: Decimal = Decimal("0.00"),
    security_deposit: Decimal = Decimal("1000.00"),
) -> Order:
    estimated_total = (
        rental_subtotal - discount_amount + delivery_fee + security_deposit
    )
    order = Order(
        order_reference=order_reference,
        user_id=user_id,
        status=status_value,
        payment_method=payment_method,
        rental_subtotal=rental_subtotal,
        discount_amount=discount_amount,
        delivery_fee=delivery_fee,
        security_deposit=security_deposit,
        estimated_total=estimated_total,
        coupon_id=coupon.id if coupon is not None else None,
        coupon_code_snapshot=coupon.code if coupon is not None else None,
    )
    db_session.add(order)
    db_session.commit()
    db_session.refresh(order)
    return order


def test_validate_coupon_requires_authentication(client: TestClient) -> None:
    assert (
        client.post("/api/v1/cart/coupon/validate", json={"code": "SAVE20"}).status_code
        == 401
    )
    assert (
        client.post(
            "/api/v1/cart/coupon/validate",
            json={"code": "SAVE20"},
            headers={"Authorization": "Bearer invalid-token"},
        ).status_code
        == 401
    )


def test_validate_coupon_rejects_inactive_customer(
    client: TestClient, db_session: Session
) -> None:
    email = "inactive.coupon@leasyt.example"
    headers = _register_and_login_customer(client, email=email)
    user = db_session.scalar(select(User).where(User.email == email))
    assert user is not None
    user.is_active = False
    db_session.commit()

    response = client.post(
        "/api/v1/cart/coupon/validate",
        json={"code": "SAVE20"},
        headers=headers,
    )
    assert response.status_code == 403


def test_validate_coupon_rejects_empty_cart(
    client: TestClient, db_session: Session
) -> None:
    headers = _register_and_login_customer(client, email="empty.coupon@leasyt.example")
    _create_coupon(db_session, code="SAVE20")

    response = client.post(
        "/api/v1/cart/coupon/validate",
        json={"code": "SAVE20"},
        headers=headers,
    )
    assert response.status_code == 422


@pytest.mark.parametrize("bad_code", ["", "   ", "A" * 51])
def test_validate_coupon_rejects_empty_or_excessively_long_code(
    client: TestClient,
    bad_code: str,
) -> None:
    headers = _register_and_login_customer(
        client,
        email=f"badcode.{len(bad_code)}@leasyt.example",
    )

    response = client.post(
        "/api/v1/cart/coupon/validate",
        json={"code": bad_code},
        headers=headers,
    )
    assert response.status_code == 422


def test_validate_coupon_unknown_or_inactive_returns_404(
    client: TestClient, db_session: Session
) -> None:
    email = "unknown.coupon@leasyt.example"
    headers = _register_and_login_customer(client, email=email)
    user = db_session.scalar(select(User).where(User.email == email))
    assert user is not None
    category = _create_category(db_session)
    product = _create_product(db_session, category_id=category.id)
    _create_cart_with_item(db_session, user_id=user.id, product_id=product.id)
    _create_coupon(db_session, code="INACTIVE10", is_active=False)

    assert (
        client.post(
            "/api/v1/cart/coupon/validate",
            json={"code": "DOESNOTEXIST"},
            headers=headers,
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/api/v1/cart/coupon/validate",
            json={"code": "INACTIVE10"},
            headers=headers,
        ).status_code
        == 404
    )


def test_validate_coupon_not_yet_started_and_expired_return_422(
    client: TestClient, db_session: Session
) -> None:
    email = "dates.coupon@leasyt.example"
    headers = _register_and_login_customer(client, email=email)
    user = db_session.scalar(select(User).where(User.email == email))
    assert user is not None
    category = _create_category(db_session)
    product = _create_product(db_session, category_id=category.id)
    _create_cart_with_item(db_session, user_id=user.id, product_id=product.id)

    now_utc = datetime.now(timezone.utc)
    _create_coupon(
        db_session,
        code="FUTURE10",
        starts_at=now_utc + timedelta(hours=2),
    )
    _create_coupon(
        db_session,
        code="EXPIRED10",
        starts_at=now_utc - timedelta(days=5),
        expires_at=now_utc - timedelta(minutes=5),
    )

    assert (
        client.post(
            "/api/v1/cart/coupon/validate",
            json={"code": "FUTURE10"},
            headers=headers,
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/cart/coupon/validate",
            json={"code": "EXPIRED10"},
            headers=headers,
        ).status_code
        == 422
    )


def test_validate_coupon_minimum_subtotal_not_met_returns_422(
    client: TestClient, db_session: Session
) -> None:
    email = "minsub.coupon@leasyt.example"
    headers = _register_and_login_customer(client, email=email)
    user = db_session.scalar(select(User).where(User.email == email))
    assert user is not None
    category = _create_category(db_session)
    product = _create_product(
        db_session,
        category_id=category.id,
        daily_rental_price=Decimal("200.00"),
        security_deposit=Decimal("2000.00"),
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
        code="MIN500",
        min_rental_subtotal=Decimal("500.00"),
    )

    response = client.post(
        "/api/v1/cart/coupon/validate",
        json={"code": "MIN500"},
        headers=headers,
    )
    assert response.status_code == 422


def test_validate_percentage_coupon_with_max_cap_normalization_and_no_persistence(
    client: TestClient, db_session: Session
) -> None:
    email = "pct.coupon@leasyt.example"
    headers = _register_and_login_customer(client, email=email)
    user = db_session.scalar(select(User).where(User.email == email))
    assert user is not None
    category = _create_category(db_session)
    product = _create_product(
        db_session,
        category_id=category.id,
        daily_rental_price=Decimal("500.00"),
        security_deposit=Decimal("1200.00"),
    )
    cart = _create_cart_with_item(
        db_session,
        user_id=user.id,
        product_id=product.id,
        rental_duration_days=4,
        quantity=1,
    )
    _create_coupon(
        db_session,
        code="SAVE25",
        discount_type=DiscountType.PERCENTAGE,
        discount_value=Decimal("25.00"),
        max_discount_amount=Decimal("300.00"),
        starts_at=datetime.now(timezone.utc) - timedelta(days=1),
        expires_at=datetime.now(timezone.utc) + timedelta(days=1),
    )

    response = client.post(
        "/api/v1/cart/coupon/validate",
        json={"code": "  save25  "},
        headers=headers,
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["code"] == "SAVE25"
    assert payload["discount_type"] == DiscountType.PERCENTAGE.value
    assert payload["discount_value"] == "25.00"
    assert payload["rental_subtotal"] == "2000.00"
    assert payload["discount_amount"] == "300.00"
    assert payload["discounted_rental_subtotal"] == "1700.00"
    assert payload["security_deposit_total"] == "1200.00"
    assert payload["estimated_total"] == "2900.00"
    assert "preview" in payload["message"].lower()

    cart_response = client.get("/api/v1/cart", headers=headers)
    assert cart_response.status_code == 200
    assert cart_response.json()["rental_subtotal"] == "2000.00"
    assert cart_response.json()["estimated_total"] == "3200.00"
    assert db_session.scalars(select(Order)).all() == []
    assert db_session.scalar(select(Cart).where(Cart.id == cart.id)) is not None


def test_validate_fixed_coupon_excludes_deposit_and_caps_at_rental_subtotal(
    client: TestClient, db_session: Session
) -> None:
    email = "fixed.coupon@leasyt.example"
    headers = _register_and_login_customer(client, email=email)
    user = db_session.scalar(select(User).where(User.email == email))
    assert user is not None
    category = _create_category(db_session)
    product = _create_product(
        db_session,
        category_id=category.id,
        daily_rental_price=Decimal("150.00"),
        security_deposit=Decimal("1000.00"),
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
        code="FLAT500",
        discount_type=FIXED_DISCOUNT_TYPE,
        discount_value=Decimal("500.00"),
    )

    response = client.post(
        "/api/v1/cart/coupon/validate",
        json={"code": "FLAT500"},
        headers=headers,
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["rental_subtotal"] == "300.00"
    assert payload["discount_amount"] == "300.00"
    assert payload["discounted_rental_subtotal"] == "0.00"
    assert payload["security_deposit_total"] == "1000.00"
    assert payload["estimated_total"] == "1000.00"


def test_validate_coupon_rounding_half_up(
    client: TestClient, db_session: Session
) -> None:
    email = "rounding.coupon@leasyt.example"
    headers = _register_and_login_customer(client, email=email)
    user = db_session.scalar(select(User).where(User.email == email))
    assert user is not None
    category = _create_category(db_session)
    product = _create_product(
        db_session,
        category_id=category.id,
        daily_rental_price=Decimal("100.05"),
        security_deposit=Decimal("250.00"),
    )
    _create_cart_with_item(
        db_session,
        user_id=user.id,
        product_id=product.id,
        rental_duration_days=1,
        quantity=1,
    )
    _create_coupon(
        db_session,
        code="TENOFF",
        discount_type=DiscountType.PERCENTAGE,
        discount_value=Decimal("10.00"),
    )

    response = client.post(
        "/api/v1/cart/coupon/validate",
        json={"code": "TENOFF"},
        headers=headers,
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["rental_subtotal"] == "100.05"
    assert payload["discount_amount"] == "10.01"
    assert payload["discounted_rental_subtotal"] == "90.04"
    assert payload["security_deposit_total"] == "250.00"
    assert payload["estimated_total"] == "340.04"


def test_validate_coupon_usage_limits_global_and_per_customer(
    client: TestClient, db_session: Session
) -> None:
    email_a = "usage.a@leasyt.example"
    email_b = "usage.b@leasyt.example"
    headers_a = _register_and_login_customer(client, email=email_a)
    _register_and_login_customer(client, email=email_b)

    user_a = db_session.scalar(select(User).where(User.email == email_a))
    user_b = db_session.scalar(select(User).where(User.email == email_b))
    assert user_a is not None and user_b is not None

    category = _create_category(db_session)
    product = _create_product(db_session, category_id=category.id)
    _create_cart_with_item(db_session, user_id=user_a.id, product_id=product.id)

    coupon_shared = _create_coupon(
        db_session,
        code="SHARED2",
        usage_limit=2,
        per_customer_limit=1,
    )
    _create_order(
        db_session,
        user_id=user_b.id,
        order_reference="ORD-SHARED-1",
        coupon=coupon_shared,
    )
    # Cancelled order must not count toward usage limits
    _create_order(
        db_session,
        user_id=user_a.id,
        order_reference="ORD-SHARED-CANCELLED",
        coupon=coupon_shared,
        status_value=OrderStatus.CANCELLED,
    )
    ok_resp = client.post(
        "/api/v1/cart/coupon/validate",
        json={"code": "SHARED2"},
        headers=headers_a,
    )
    assert ok_resp.status_code == 200

    _create_order(
        db_session,
        user_id=user_a.id,
        order_reference="ORD-SHARED-2",
        coupon=coupon_shared,
    )
    per_customer_resp = client.post(
        "/api/v1/cart/coupon/validate",
        json={"code": "SHARED2"},
        headers=headers_a,
    )
    assert per_customer_resp.status_code == 422

    coupon_global = _create_coupon(
        db_session,
        code="GLOBAL1",
        usage_limit=1,
        per_customer_limit=5,
    )
    _create_order(
        db_session,
        user_id=user_b.id,
        order_reference="ORD-GLOBAL-1",
        coupon=coupon_global,
    )
    global_resp = client.post(
        "/api/v1/cart/coupon/validate",
        json={"code": "GLOBAL1"},
        headers=headers_a,
    )
    assert global_resp.status_code == 422