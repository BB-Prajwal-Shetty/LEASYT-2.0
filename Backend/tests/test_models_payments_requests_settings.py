from collections.abc import Generator
from datetime import UTC, datetime
from decimal import Decimal
import uuid

import pytest
from sqlalchemy import create_engine, event, inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.models import (
    AdminUser,
    Base,
    Category,
    CategoryDepositSetting,
    CustomerRequest,
    CustomerRequestStatus,
    CustomerRequestType,
    DeliverySettings,
    NotificationPreference,
    Order,
    OrderStatus,
    Payment,
    PaymentMethod,
    PaymentStatus,
    Refund,
    RefundStatus,
    RentalSettings,
    StoreSettings,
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
        full_name="Rohan Kulkarni",
        email=email,
        password_hash="hashed_password",
    )
    db_session.add(user)
    db_session.commit()
    return user


def _create_order(
    db_session: Session,
    user: User,
    reference: str = "LY-2026-000101",
) -> Order:
    order = Order(
        order_reference=reference,
        user_id=user.id,
        payment_method=PaymentMethod.UPI,
        rental_subtotal=Decimal("1500.00"),
        estimated_total=Decimal("1500.00"),
    )
    db_session.add(order)
    db_session.commit()
    return order


def test_batch5_tables_registered(db_session: Session) -> None:
    inspector = inspect(db_session.get_bind())
    table_names = set(inspector.get_table_names())

    assert {
        "payments",
        "refunds",
        "customer_requests",
        "store_settings",
        "delivery_settings",
        "rental_settings",
        "category_deposit_settings",
        "notification_preferences",
    }.issubset(table_names)


def test_payment_creation_constraints_and_order_cascade(db_session: Session) -> None:
    user = _create_user(db_session)
    order = _create_order(db_session, user)

    payment = Payment(
        order=order,
        payment_method=PaymentMethod.UPI,
        status=PaymentStatus.INITIATED,
        amount=Decimal("1500.00"),
        currency=" inr ",
        provider="razorpay_mock",
        transaction_reference="TXN-BLR-0001",
    )
    db_session.add(payment)
    db_session.commit()
    db_session.refresh(payment)

    assert uuid.UUID(payment.id)
    assert payment.currency == "INR"
    assert payment.status == PaymentStatus.INITIATED
    assert payment.amount == Decimal("1500.00")

    # Duplicate transaction_reference rejected
    duplicate_ref_payment = Payment(
        order_id=order.id,
        payment_method=PaymentMethod.CARD,
        amount=Decimal("500.00"),
        transaction_reference="TXN-BLR-0001",
    )
    db_session.add(duplicate_ref_payment)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    # Non-positive amount rejected
    bad_amount = Payment(
        order_id=order.id,
        payment_method=PaymentMethod.CASH,
        amount=Decimal("0.00"),
    )
    db_session.add(bad_amount)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    # Invalid currency length rejected
    bad_currency = Payment(
        order_id=order.id,
        payment_method=PaymentMethod.CASH,
        amount=Decimal("100.00"),
        currency="IN",
    )
    db_session.add(bad_currency)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    # Deleting order cascades to payments
    db_session.delete(order)
    db_session.commit()
    assert db_session.query(Payment).count() == 0


def test_refund_lifecycle_and_deletion_behavior(db_session: Session) -> None:
    user = _create_user(db_session)
    order = _create_order(db_session, user)
    payment = Payment(
        order=order,
        payment_method=PaymentMethod.PHONEPE,
        status=PaymentStatus.SUCCEEDED,
        amount=Decimal("1500.00"),
    )
    db_session.add(payment)
    db_session.commit()

    refund = Refund(
        order=order,
        payment=payment,
        amount=Decimal("500.00"),
        status=RefundStatus.REQUESTED,
        reason="  Returned two days early.  ",
        external_reference="REF-001",
    )
    db_session.add(refund)
    db_session.commit()
    db_session.refresh(refund)

    assert refund.reason == "Returned two days early."
    assert refund.status == RefundStatus.REQUESTED
    assert refund.payment_id == payment.id

    with pytest.raises(ValueError):
        Refund(
            order_id=order.id,
            amount=Decimal("100.00"),
            reason="   ",
        )

    # Deleting payment preserves refund and sets payment_id to NULL
    db_session.delete(payment)
    db_session.commit()
    db_session.refresh(refund)
    assert db_session.query(Refund).count() == 1
    assert refund.payment_id is None

    # Deleting order cascades to refund
    db_session.delete(order)
    db_session.commit()
    assert db_session.query(Refund).count() == 0


def test_refund_negative_amount_and_duplicate_external_reference(
    db_session: Session,
) -> None:
    user = _create_user(db_session)
    order = _create_order(db_session, user)

    negative_refund = Refund(
        order_id=order.id,
        amount=Decimal("-10.00"),
        reason="Invalid negative refund",
    )
    db_session.add(negative_refund)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    first_refund = Refund(
        order_id=order.id,
        amount=Decimal("200.00"),
        reason="First refund",
        external_reference="REF-DUP-001",
    )
    db_session.add(first_refund)
    db_session.commit()

    duplicate_refund = Refund(
        order_id=order.id,
        amount=Decimal("150.00"),
        reason="Duplicate external reference",
        external_reference="REF-DUP-001",
    )
    db_session.add(duplicate_refund)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_customer_request_and_admin_deletion_behavior(db_session: Session) -> None:
    user = _create_user(db_session)
    order = _create_order(db_session, user)
    admin = AdminUser(
        full_name="Support Admin",
        email="support.admin@leasyt.in",
        password_hash="admin_hash",
    )
    db_session.add(admin)
    db_session.commit()

    req = CustomerRequest(
        user=user,
        order=order,
        request_type=CustomerRequestType.EXTENSION,
        status=CustomerRequestStatus.APPROVED,
        reason="  Need the camera for an extra weekend. ",
        requested_extension_days=3,
        admin_response="Approved based on availability.",
        reviewed_by_admin=admin,
        reviewed_at=datetime.now(UTC),
    )
    db_session.add(req)
    db_session.commit()
    db_session.refresh(req)

    assert req.reason == "Need the camera for an extra weekend."
    assert req.status == CustomerRequestStatus.APPROVED
    assert order.status == OrderStatus.PENDING

    with pytest.raises(ValueError):
        CustomerRequest(
            user_id=user.id,
            order_id=order.id,
            request_type=CustomerRequestType.CANCELLATION,
            reason="   ",
        )

    bad_ext = CustomerRequest(
        user_id=user.id,
        order_id=order.id,
        request_type=CustomerRequestType.EXTENSION,
        reason="Too long",
        requested_extension_days=31,
    )
    db_session.add(bad_ext)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    # Deleting admin preserves customer request and sets reviewed_by_admin_id to NULL
    db_session.delete(admin)
    db_session.commit()
    db_session.refresh(req)
    assert db_session.query(CustomerRequest).count() == 1
    assert req.reviewed_by_admin_id is None


def test_store_settings_validation_and_singleton(db_session: Session) -> None:
    store = StoreSettings(
        store_name="  LEASYT Bengaluru  ",
        support_email="  Support@Leasyt.IN ",
        support_phone=" +918040001234 ",
        location=" Indiranagar, Bengaluru ",
    )
    db_session.add(store)
    db_session.commit()
    db_session.refresh(store)

    assert store.store_name == "LEASYT Bengaluru"
    assert store.support_email == "support@leasyt.in"
    assert store.support_phone == "+918040001234"
    assert store.location == "Indiranagar, Bengaluru"

    with pytest.raises(ValueError):
        StoreSettings(
            store_name="   ",
            support_email="support@leasyt.in",
            support_phone="+918040001234",
            location="Bengaluru",
        )

    with pytest.raises(ValueError):
        StoreSettings(
            store_name="LEASYT",
            support_email="not-an-email",
            support_phone="+918040001234",
            location="Bengaluru",
        )

    duplicate_store = StoreSettings(
        store_name="LEASYT Second",
        support_email="help@leasyt.in",
        support_phone="+918040009999",
        location="Koramangala, Bengaluru",
    )
    db_session.add(duplicate_store)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_delivery_settings_constraints_and_singleton(db_session: Session) -> None:
    delivery = DeliverySettings(
        service_area="  Bengaluru Urban  ",
        estimated_delivery_days=2,
        delivery_fee=Decimal("99.00"),
        free_delivery_threshold=Decimal("1499.00"),
    )
    db_session.add(delivery)
    db_session.commit()
    db_session.refresh(delivery)

    assert delivery.service_area == "Bengaluru Urban"
    assert delivery.delivery_fee == Decimal("99.00")

    duplicate_delivery = DeliverySettings(
        service_area="Bengaluru East",
        estimated_delivery_days=1,
        delivery_fee=Decimal("49.00"),
        free_delivery_threshold=Decimal("999.00"),
    )
    db_session.add(duplicate_delivery)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    db_session.delete(delivery)
    db_session.commit()

    for bad_days in (0, 31):
        db_session.add(
            DeliverySettings(
                service_area="Bengaluru",
                estimated_delivery_days=bad_days,
                delivery_fee=Decimal("50.00"),
                free_delivery_threshold=Decimal("500.00"),
            )
        )
        with pytest.raises(IntegrityError):
            db_session.commit()
        db_session.rollback()


def test_rental_settings_constraints_and_singleton(db_session: Session) -> None:
    rental = RentalSettings(min_rental_days=2, max_rental_days=14)
    db_session.add(rental)
    db_session.commit()

    duplicate_rental = RentalSettings(min_rental_days=1, max_rental_days=30)
    db_session.add(duplicate_rental)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    db_session.delete(rental)
    db_session.commit()

    for min_d, max_d in ((0, 10), (10, 5), (1, 31)):
        db_session.add(RentalSettings(min_rental_days=min_d, max_rental_days=max_d))
        with pytest.raises(IntegrityError):
            db_session.commit()
        db_session.rollback()


def test_category_deposit_and_notification_preferences(db_session: Session) -> None:
    category = Category(name="Gadgets", slug="gadgets")
    admin = AdminUser(
        full_name="Ops Lead",
        email="ops.lead@leasyt.in",
        password_hash="admin_hash",
    )
    db_session.add_all([category, admin])
    db_session.commit()

    deposit_setting = CategoryDepositSetting(
        category=category,
        security_deposit=Decimal("2500.00"),
    )
    notif_pref = NotificationPreference(
        admin_user=admin,
        notify_new_orders=True,
        notify_customer_requests=False,
    )
    db_session.add_all([deposit_setting, notif_pref])
    db_session.commit()

    # Duplicate per-category deposit setting rejected
    db_session.add(
        CategoryDepositSetting(
            category_id=category.id,
            security_deposit=Decimal("3000.00"),
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    # Duplicate per-admin notification preference rejected
    db_session.add(NotificationPreference(admin_user_id=admin.id))
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    # Deleting category/admin cascades to their respective settings
    db_session.delete(category)
    db_session.delete(admin)
    db_session.commit()
    assert db_session.query(CategoryDepositSetting).count() == 0
    assert db_session.query(NotificationPreference).count() == 0