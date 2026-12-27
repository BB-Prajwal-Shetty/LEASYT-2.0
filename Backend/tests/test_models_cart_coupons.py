from collections.abc import Generator
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
import uuid

import pytest
from sqlalchemy import create_engine, event, inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.models import (
    Base,
    Cart,
    CartItem,
    CartStatus,
    Category,
    Coupon,
    DiscountType,
    Product,
    User,
)


@pytest.fixture
def db_session() -> Generator[Session, None, None]:
    """Create an isolated in-memory SQLite database with foreign keys enabled."""
    engine = create_engine("sqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(bind=engine, class_=Session, expire_on_commit=False)

    with session_factory() as session:
        yield session

    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def _create_user(db_session: Session, email: str = "customer@leasyt.in") -> User:
    user = User(
        full_name="Test Customer",
        email=email,
        password_hash="hashed_password",
    )
    db_session.add(user)
    db_session.commit()
    return user


def _create_product(
    db_session: Session,
    slug: str = "sony-camera",
    sku: str = "GAD-CAM-01",
) -> Product:
    category = Category(name=f"Category-{slug}", slug=f"cat-{slug}")
    product = Product(
        category=category,
        name="Sony Camera",
        slug=slug,
        sku=sku,
        daily_rental_price=Decimal("999.00"),
        security_deposit=Decimal("3000.00"),
    )
    db_session.add_all([category, product])
    db_session.commit()
    return product


def test_cart_and_coupon_tables_registered(db_session: Session) -> None:
    inspector = inspect(db_session.get_bind())
    table_names = set(inspector.get_table_names())

    assert {"carts", "cart_items", "coupons"}.issubset(table_names)


def test_cart_creation_and_one_active_cart_per_customer(db_session: Session) -> None:
    user = _create_user(db_session)

    cart = Cart(user_id=user.id)
    db_session.add(cart)
    db_session.commit()
    db_session.refresh(cart)

    assert uuid.UUID(cart.id)
    assert cart.status == CartStatus.ACTIVE
    assert cart.user.id == user.id
    assert cart.created_at is not None
    assert cart.updated_at is not None

    duplicate_cart = Cart(user_id=user.id, status=CartStatus.ACTIVE)
    db_session.add(duplicate_cart)

    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_cart_item_relationships_and_duplicate_prevention(
    db_session: Session,
) -> None:
    user = _create_user(db_session)
    product = _create_product(db_session)
    cart = Cart(user_id=user.id)
    db_session.add(cart)
    db_session.commit()

    start_date = date(2026, 12, 25)
    item_1 = CartItem(
        cart=cart,
        product=product,
        rental_start_date=start_date,
        rental_duration_days=5,
        quantity=2,
    )
    # Same product with a different duration is allowed as a separate line item
    item_2 = CartItem(
        cart=cart,
        product=product,
        rental_start_date=start_date,
        rental_duration_days=7,
        quantity=1,
    )
    db_session.add_all([item_1, item_2])
    db_session.commit()
    db_session.refresh(cart)

    assert len(cart.items) == 2
    assert item_1.cart.id == cart.id
    assert item_1.product.id == product.id
    assert item_1.product.daily_rental_price == Decimal("999.00")

    duplicate_item = CartItem(
        cart_id=cart.id,
        product_id=product.id,
        rental_start_date=start_date,
        rental_duration_days=5,
        quantity=1,
    )
    db_session.add(duplicate_item)

    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


@pytest.mark.parametrize("duration_days", [0, -1, 31])
def test_cart_item_invalid_duration_rejected(
    db_session: Session,
    duration_days: int,
) -> None:
    user = _create_user(db_session)
    product = _create_product(db_session)
    cart = Cart(user_id=user.id)
    db_session.add(cart)
    db_session.commit()

    item = CartItem(
        cart_id=cart.id,
        product_id=product.id,
        rental_start_date=date(2026, 12, 26),
        rental_duration_days=duration_days,
        quantity=1,
    )
    db_session.add(item)

    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


@pytest.mark.parametrize("quantity", [0, -2, 11])
def test_cart_item_invalid_quantity_rejected(
    db_session: Session,
    quantity: int,
) -> None:
    user = _create_user(db_session)
    product = _create_product(db_session)
    cart = Cart(user_id=user.id)
    db_session.add(cart)
    db_session.commit()

    item = CartItem(
        cart_id=cart.id,
        product_id=product.id,
        rental_start_date=date(2026, 12, 26),
        rental_duration_days=3,
        quantity=quantity,
    )
    db_session.add(item)

    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_cart_item_foreign_keys_enforced(db_session: Session) -> None:
    user = _create_user(db_session)
    product = _create_product(db_session)
    cart = Cart(user_id=user.id)
    db_session.add(cart)
    db_session.commit()

    bad_cart_item = CartItem(
        cart_id=str(uuid.uuid4()),
        product_id=product.id,
        rental_start_date=date(2026, 12, 26),
        rental_duration_days=3,
        quantity=1,
    )
    db_session.add(bad_cart_item)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    bad_product_item = CartItem(
        cart_id=cart.id,
        product_id=str(uuid.uuid4()),
        rental_start_date=date(2026, 12, 26),
        rental_duration_days=3,
        quantity=1,
    )
    db_session.add(bad_product_item)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_coupon_creation_uppercase_and_uniqueness(db_session: Session) -> None:
    now = datetime.now(UTC)
    coupon = Coupon(
        code="  blr20  ",
        discount_type=DiscountType.PERCENTAGE,
        discount_value=Decimal("20.00"),
        min_rental_subtotal=Decimal("500.00"),
        max_discount_amount=Decimal("300.00"),
        starts_at=now,
        expires_at=now + timedelta(days=30),
        usage_limit=100,
        per_customer_limit=2,
    )
    db_session.add(coupon)
    db_session.commit()
    db_session.refresh(coupon)

    assert uuid.UUID(coupon.id)
    assert coupon.code == "BLR20"
    assert coupon.discount_type == DiscountType.PERCENTAGE
    assert coupon.discount_value == Decimal("20.00")
    assert coupon.is_active is True
    assert coupon.usage_limit == 100
    assert coupon.per_customer_limit == 2

    duplicate_coupon = Coupon(
        code="blr20",
        discount_type=DiscountType.FIXED_AMOUNT,
        discount_value=Decimal("100.00"),
    )
    db_session.add(duplicate_coupon)

    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_coupon_fixed_amount_and_optional_fields(db_session: Session) -> None:
    coupon = Coupon(
        code="FLAT250",
        discount_type=DiscountType.FIXED_AMOUNT,
        discount_value=Decimal("250.00"),
    )
    db_session.add(coupon)
    db_session.commit()
    db_session.refresh(coupon)

    assert coupon.discount_type == DiscountType.FIXED_AMOUNT
    assert coupon.discount_value == Decimal("250.00")
    assert coupon.min_rental_subtotal is None
    assert coupon.max_discount_amount is None
    assert coupon.starts_at is None
    assert coupon.expires_at is None
    assert coupon.usage_limit is None
    assert coupon.per_customer_limit is None


@pytest.mark.parametrize(
    ("discount_type", "discount_value"),
    [
        (DiscountType.PERCENTAGE, Decimal("0.00")),
        (DiscountType.PERCENTAGE, Decimal("-5.00")),
        (DiscountType.PERCENTAGE, Decimal("100.01")),
        (DiscountType.FIXED_AMOUNT, Decimal("0.00")),
        (DiscountType.FIXED_AMOUNT, Decimal("-50.00")),
    ],
)
def test_coupon_invalid_discount_values_rejected(
    db_session: Session,
    discount_type: DiscountType,
    discount_value: Decimal,
) -> None:
    coupon = Coupon(
        code="BADCODE",
        discount_type=discount_type,
        discount_value=discount_value,
    )
    db_session.add(coupon)

    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_coupon_invalid_limits_and_dates_rejected(db_session: Session) -> None:
    now = datetime.now(UTC)

    bad_min_subtotal = Coupon(
        code="BADMIN",
        discount_type=DiscountType.FIXED_AMOUNT,
        discount_value=Decimal("100.00"),
        min_rental_subtotal=Decimal("-1.00"),
    )
    db_session.add(bad_min_subtotal)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    bad_dates = Coupon(
        code="BADDATE",
        discount_type=DiscountType.PERCENTAGE,
        discount_value=Decimal("10.00"),
        starts_at=now,
        expires_at=now - timedelta(hours=1),
    )
    db_session.add(bad_dates)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_cart_and_item_deletion_cascades(db_session: Session) -> None:
    user = _create_user(db_session)
    product_a = _create_product(db_session, slug="prod-a", sku="SKU-A")
    product_b = _create_product(db_session, slug="prod-b", sku="SKU-B")

    cart = Cart(user_id=user.id)
    item_a = CartItem(
        cart=cart,
        product=product_a,
        rental_start_date=date(2026, 12, 27),
        rental_duration_days=2,
        quantity=1,
    )
    item_b = CartItem(
        cart=cart,
        product=product_b,
        rental_start_date=date(2026, 12, 28),
        rental_duration_days=4,
        quantity=1,
    )
    db_session.add_all([cart, item_a, item_b])
    db_session.commit()

    # Deleting a product removes only its cart items, preserving the cart
    db_session.delete(product_a)
    db_session.commit()

    # Synchronize the loaded cart relationship after database-level cascade.
    db_session.expire(cart, ["items"])

    assert db_session.query(Cart).count() == 1
    assert db_session.query(CartItem).count() == 1

    # Deleting a cart cascades to remaining cart items, preserving product_b and user
    db_session.delete(cart)
    db_session.commit()
    assert db_session.query(CartItem).count() == 0
    assert db_session.query(Product).count() == 1
    assert db_session.query(User).count() == 1