from collections.abc import Generator
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
import uuid

import pytest
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.models import (
    AdminUser,
    Base,
    Category,
    Coupon,
    DiscountType,
    Order,
    OrderAddress,
    OrderItem,
    OrderStatus,
    OrderStatusHistory,
    PaymentMethod,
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
        full_name="Ananya Rao",
        email=email,
        password_hash="hashed_password",
    )
    db_session.add(user)
    db_session.commit()
    return user


def _create_product(
    db_session: Session,
    slug: str = "canon-eos-r6",
    sku: str = "GAD-CAM-R6",
) -> Product:
    category = Category(name=f"Gadgets-{slug}", slug=f"gadgets-{slug}")
    product = Product(
        category=category,
        name="Canon EOS R6",
        slug=slug,
        sku=sku,
        daily_rental_price=Decimal("1200.00"),
        security_deposit=Decimal("4000.00"),
    )
    db_session.add_all([category, product])
    db_session.commit()
    return product


def test_order_tables_registered(db_session: Session) -> None:
    inspector = inspect(db_session.get_bind())
    table_names = set(inspector.get_table_names())

    assert {
        "orders",
        "order_items",
        "order_addresses",
        "order_status_history",
    }.issubset(table_names)


def test_order_creation_relationships_and_reference_uniqueness(
    db_session: Session,
) -> None:
    user = _create_user(db_session)
    coupon = Coupon(
        code="WELCOME10",
        discount_type=DiscountType.PERCENTAGE,
        discount_value=Decimal("10.00"),
    )
    db_session.add(coupon)
    db_session.commit()

    order = Order(
        order_reference="  ly-2026-000001 ",
        user=user,
        status=OrderStatus.PENDING,
        payment_method=PaymentMethod.UPI,
        rental_subtotal=Decimal("2400.00"),
        discount_amount=Decimal("240.00"),
        delivery_fee=Decimal("99.00"),
        security_deposit=Decimal("4000.00"),
        estimated_total=Decimal("6259.00"),
        coupon=coupon,
        coupon_code_snapshot=coupon.code,
    )
    db_session.add(order)
    db_session.commit()
    db_session.refresh(order)

    assert uuid.UUID(order.id)
    assert order.order_reference == "LY-2026-000001"
    assert order.status == OrderStatus.PENDING
    assert order.payment_method == PaymentMethod.UPI
    assert order.rental_subtotal == Decimal("2400.00")
    assert order.estimated_total == Decimal("6259.00")
    assert order.coupon_code_snapshot == "WELCOME10"
    assert order.created_at is not None
    assert order.updated_at is not None

    duplicate_order = Order(
        order_reference="LY-2026-000001",
        user_id=user.id,
        payment_method=PaymentMethod.CARD,
    )
    db_session.add(duplicate_order)

    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_valid_and_invalid_order_statuses_and_payment_methods(
    db_session: Session,
) -> None:
    user = _create_user(db_session)

    for idx, status_value in enumerate(OrderStatus):
        order = Order(
            order_reference=f"LY-2026-1000{idx:02d}",
            user_id=user.id,
            status=status_value,
            payment_method=PaymentMethod.CASH,
        )
        db_session.add(order)
    db_session.commit()

    for idx, method_value in enumerate(PaymentMethod):
        order = Order(
            order_reference=f"LY-2026-2000{idx:02d}",
            user_id=user.id,
            status=OrderStatus.PENDING,
            payment_method=method_value,
        )
        db_session.add(order)
    db_session.commit()

    with pytest.raises(IntegrityError):
        db_session.execute(
            text(
                "INSERT INTO orders (id, order_reference, user_id, status, payment_method, "
                "rental_subtotal, discount_amount, delivery_fee, security_deposit, estimated_total) "
                "VALUES (:id, :ref, :uid, :status, :pm, 0, 0, 0, 0, 0)"
            ),
            {
                "id": str(uuid.uuid4()),
                "ref": "LY-2026-BAD-STATUS",
                "uid": user.id,
                "status": "invalid_status",
                "pm": "upi",
            },
        )
        db_session.commit()
    db_session.rollback()

    with pytest.raises(IntegrityError):
        db_session.execute(
            text(
                "INSERT INTO orders (id, order_reference, user_id, status, payment_method, "
                "rental_subtotal, discount_amount, delivery_fee, security_deposit, estimated_total) "
                "VALUES (:id, :ref, :uid, :status, :pm, 0, 0, 0, 0, 0)"
            ),
            {
                "id": str(uuid.uuid4()),
                "ref": "LY-2026-BAD-PM",
                "uid": user.id,
                "status": "pending",
                "pm": "crypto",
            },
        )
        db_session.commit()
    db_session.rollback()


@pytest.mark.parametrize(
    "field_name",
    [
        "rental_subtotal",
        "discount_amount",
        "delivery_fee",
        "security_deposit",
        "estimated_total",
    ],
)
def test_order_negative_monetary_fields_rejected(
    db_session: Session,
    field_name: str,
) -> None:
    user = _create_user(db_session)
    kwargs = {
        "order_reference": f"LY-2026-NEG-{field_name.upper()}",
        "user_id": user.id,
        "payment_method": PaymentMethod.UPI,
        field_name: Decimal("-1.00"),
    }
    db_session.add(Order(**kwargs))

    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_order_item_snapshots_preserved_when_product_changes_or_deleted(
    db_session: Session,
) -> None:
    user = _create_user(db_session)
    product = _create_product(db_session)
    order = Order(
        order_reference="LY-2026-000002",
        user_id=user.id,
        payment_method=PaymentMethod.PHONEPE,
    )
    start_date = date(2026, 12, 28)
    item = OrderItem(
        order=order,
        product=product,
        product_name_snapshot=product.name,
        product_sku_snapshot=product.sku,
        category_name_snapshot=product.category.name,
        daily_rental_price_snapshot=product.daily_rental_price,
        security_deposit_snapshot=product.security_deposit,
        rental_start_date=start_date,
        rental_duration_days=3,
        rental_end_date=start_date + timedelta(days=3),
        quantity=2,
    )
    db_session.add_all([order, item])
    db_session.commit()

    # Mutating product later does not alter historical order item snapshots
    product.name = "Canon EOS R6 Mark II"
    product.daily_rental_price = Decimal("1800.00")
    db_session.commit()
    db_session.refresh(item)

    assert item.product_name_snapshot == "Canon EOS R6"
    assert item.daily_rental_price_snapshot == Decimal("1200.00")

    # Deleting product preserves historical order item and sets product_id to NULL
    db_session.delete(product)
    db_session.commit()
    db_session.refresh(item)

    assert db_session.query(OrderItem).count() == 1
    assert item.product_id is None
    assert item.product_name_snapshot == "Canon EOS R6"


@pytest.mark.parametrize(
    ("duration_days", "quantity"),
    [
        (0, 1),
        (31, 1),
        (5, 0),
        (5, 11),
    ],
)
def test_order_item_duration_and_quantity_constraints(
    db_session: Session,
    duration_days: int,
    quantity: int,
) -> None:
    user = _create_user(db_session)
    order = Order(
        order_reference="LY-2026-000003",
        user_id=user.id,
        payment_method=PaymentMethod.GOOGLE_PAY,
    )
    db_session.add(order)
    db_session.commit()

    start_date = date(2026, 12, 28)
    item = OrderItem(
        order_id=order.id,
        product_name_snapshot="Test Item",
        product_sku_snapshot="SKU-TEST",
        category_name_snapshot="Gadgets",
        daily_rental_price_snapshot=Decimal("100.00"),
        security_deposit_snapshot=Decimal("500.00"),
        rental_start_date=start_date,
        rental_duration_days=duration_days,
        rental_end_date=start_date + timedelta(days=max(duration_days, 1)),
        quantity=quantity,
    )
    db_session.add(item)

    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_order_address_snapshot_uniqueness_and_required_fields(
    db_session: Session,
) -> None:
    user = _create_user(db_session)
    order = Order(
        order_reference="LY-2026-000004",
        user_id=user.id,
        payment_method=PaymentMethod.PAYTM,
    )
    address = OrderAddress(
        order=order,
        recipient_name="Ananya Rao",
        phone="+919876543210",
        address_line_1="24th Main, Sector 1",
        address_line_2="2nd Floor",
        locality="HSR Layout",
        landmark="Near BDA Complex",
        postal_code="560102",
        city="Bengaluru",
        state="Karnataka",
    )
    db_session.add_all([order, address])
    db_session.commit()
    db_session.refresh(order)

    assert order.address is not None
    assert order.address.postal_code == "560102"

    duplicate_address = OrderAddress(
        order_id=order.id,
        recipient_name="Duplicate",
        phone="+919876543210",
        address_line_1="Other Street",
        locality="Koramangala",
        postal_code="560034",
        city="Bengaluru",
        state="Karnataka",
    )
    db_session.add(duplicate_address)

    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    other_order = Order(
        order_reference="LY-2026-000005",
        user_id=user.id,
        payment_method=PaymentMethod.CASH,
    )
    db_session.add(other_order)
    db_session.commit()

    invalid_address = OrderAddress(
        order_id=other_order.id,
        recipient_name="",
        phone="+919876543210",
        address_line_1="Some Road",
        locality="Indiranagar",
        postal_code="560038",
        city="Bengaluru",
        state="Karnataka",
    )
    db_session.add(invalid_address)

    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_order_status_history_ordering_and_admin_deletion_preserves_history(
    db_session: Session,
) -> None:
    user = _create_user(db_session)
    admin = AdminUser(
        full_name="Ops Admin",
        email="ops@leasyt.in",
        password_hash="admin_hash",
    )
    order = Order(
        order_reference="LY-2026-000006",
        user_id=user.id,
        payment_method=PaymentMethod.UPI,
    )
    db_session.add_all([admin, order])
    db_session.commit()

    t0 = datetime(2026, 12, 22, 10, 0, 0, tzinfo=UTC)
    h1 = OrderStatusHistory(
        order=order,
        previous_status=None,
        new_status=OrderStatus.PENDING,
        note="Order placed by customer.",
        changed_by_admin_id=None,
        created_at=t0,
    )
    h2 = OrderStatusHistory(
        order=order,
        previous_status=OrderStatus.PENDING,
        new_status=OrderStatus.CONFIRMED,
        note="Confirmed by Bengaluru warehouse ops.",
        changed_by_admin=admin,
        created_at=t0 + timedelta(minutes=15),
    )
    db_session.add_all([h2, h1])
    db_session.commit()
    db_session.refresh(order)

    assert [h.new_status for h in order.status_history] == [
        OrderStatus.PENDING,
        OrderStatus.CONFIRMED,
    ]
    assert order.status_history[1].changed_by_admin_id == admin.id

    # Deleting admin must preserve status history and set changed_by_admin_id to NULL
    db_session.delete(admin)
    db_session.commit()
    db_session.refresh(h2)

    assert db_session.query(OrderStatusHistory).count() == 2
    assert h2.changed_by_admin_id is None


def test_order_deletion_cascades_children_only(db_session: Session) -> None:
    user = _create_user(db_session)
    coupon = Coupon(
        code="KEEPME",
        discount_type=DiscountType.FIXED_AMOUNT,
        discount_value=Decimal("100.00"),
    )
    order = Order(
        order_reference="LY-2026-000007",
        user=user,
        coupon=coupon,
        coupon_code_snapshot=coupon.code,
        payment_method=PaymentMethod.CARD,
    )
    start_date = date(2026, 12, 29)
    item = OrderItem(
        order=order,
        product_name_snapshot="Kundan Necklace",
        product_sku_snapshot="JWL-001",
        category_name_snapshot="Jewellery",
        daily_rental_price_snapshot=Decimal("700.00"),
        security_deposit_snapshot=Decimal("2000.00"),
        rental_start_date=start_date,
        rental_duration_days=2,
        rental_end_date=start_date + timedelta(days=2),
        quantity=1,
    )
    address = OrderAddress(
        order=order,
        recipient_name="Ananya Rao",
        phone="+919876543210",
        address_line_1="100 Feet Road",
        locality="Indiranagar",
        postal_code="560038",
        city="Bengaluru",
        state="Karnataka",
    )
    history = OrderStatusHistory(
        order=order,
        previous_status=None,
        new_status=OrderStatus.PENDING,
    )
    db_session.add_all([coupon, order, item, address, history])
    db_session.commit()

    db_session.delete(order)
    db_session.commit()

    assert db_session.query(Order).count() == 0
    assert db_session.query(OrderItem).count() == 0
    assert db_session.query(OrderAddress).count() == 0
    assert db_session.query(OrderStatusHistory).count() == 0
    assert db_session.query(User).count() == 1
    assert db_session.query(Coupon).count() == 1