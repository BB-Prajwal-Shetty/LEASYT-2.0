from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from itertools import count

import pytest
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.database.base import Base
from app.models import (
    Category,
    Inventory,
    InventoryReservation,
    Order,
    OrderItem,
    PaymentMethod,
    Product,
    ReservationStatus,
    User,
    Warehouse,
)
from app.services import reservation_service
from app.services.reservation_service import (
    BENGALURU_TIMEZONE,
    DuplicateReservationError,
    InsufficientAvailabilityError,
    ReservationNotFoundError,
    ReservationStateError,
    ReservationValidationError,
    create_reservation,
    ensure_reservation_capacity,
    get_current_rental_date,
    get_date_aware_available_quantity,
    get_peak_concurrent_reserved_quantity,
    release_reservation,
    update_reservation,
    validate_rental_date_range,
    validate_reservation_quantity,
)

_SEQ = count(1)


@pytest.fixture
def db_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _enable_sqlite_foreign_keys(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def _create_category(db: Session) -> Category:
    idx = next(_SEQ)
    category = Category(
        name=f"Cameras {idx}",
        slug=f"cameras-{idx}",
    )
    db.add(category)
    db.flush()
    return category


def _create_product(db: Session, *, category_id: str) -> Product:
    idx = next(_SEQ)
    product = Product(
        category_id=category_id,
        name=f"Mirrorless Camera {idx}",
        slug=f"mirrorless-camera-{idx}",
        sku=f"SKU-CAM-{idx}",
        daily_rental_price=Decimal("500.00"),
        security_deposit=Decimal("1000.00"),
    )
    db.add(product)
    db.flush()
    return product


def _create_warehouse(db: Session) -> Warehouse:
    idx = next(_SEQ)
    warehouse = Warehouse(
        name=f"Bengaluru Hub {idx}",
        code=f"BLR-{idx}",
        address="100 Feet Road",
        locality="Indiranagar",
        city="Bengaluru",
        state="Karnataka",
        postal_code="560038",
    )
    db.add(warehouse)
    db.flush()
    return warehouse


def _create_inventory(
    db: Session,
    *,
    product_id: str,
    warehouse_id: str,
    total_quantity: int = 5,
    reserved_quantity: int = 0,
) -> Inventory:
    inventory = Inventory(
        product_id=product_id,
        warehouse_id=warehouse_id,
        total_quantity=total_quantity,
        reserved_quantity=reserved_quantity,
    )
    db.add(inventory)
    db.flush()
    return inventory


def _create_user(db: Session) -> User:
    idx = next(_SEQ)
    user = User(
        full_name=f"Customer {idx}",
        email=f"customer{idx}@leasyt.example",
        password_hash="hashed-password",
    )
    db.add(user)
    db.flush()
    return user


def _create_order(db: Session, *, user_id: str) -> Order:
    idx = next(_SEQ)
    order = Order(
        order_reference=f"ORD-RES-{idx}",
        user_id=user_id,
        payment_method=PaymentMethod.UPI,
    )
    db.add(order)
    db.flush()
    return order


def _create_order_item(
    db: Session,
    *,
    order_id: str,
    product: Product,
    category_name: str,
    rental_start_date: date,
    rental_end_date: date,
    quantity: int = 1,
) -> OrderItem:
    duration_days = (rental_end_date - rental_start_date).days + 1
    order_item = OrderItem(
        order_id=order_id,
        product_id=product.id,
        product_name_snapshot=product.name,
        product_sku_snapshot=product.sku,
        category_name_snapshot=category_name,
        daily_rental_price_snapshot=product.daily_rental_price,
        security_deposit_snapshot=product.security_deposit,
        rental_start_date=rental_start_date,
        rental_duration_days=duration_days,
        rental_end_date=rental_end_date,
        quantity=quantity,
    )
    db.add(order_item)
    db.flush()
    return order_item


def _create_scenario(
    db: Session,
    *,
    total_quantity: int = 5,
    reserved_quantity: int = 0,
) -> tuple[Category, Product, Warehouse, Inventory, User, Order]:
    category = _create_category(db)
    product = _create_product(db, category_id=category.id)
    warehouse = _create_warehouse(db)
    inventory = _create_inventory(
        db,
        product_id=product.id,
        warehouse_id=warehouse.id,
        total_quantity=total_quantity,
        reserved_quantity=reserved_quantity,
    )
    user = _create_user(db)
    order = _create_order(db, user_id=user.id)
    db.commit()
    return category, product, warehouse, inventory, user, order


def test_get_current_rental_date_uses_asia_kolkata_timezone(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class _FixedDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            utc_instant = datetime(2026, 6, 15, 19, 0, 0, tzinfo=timezone.utc)
            return utc_instant if tz is None else utc_instant.astimezone(tz)

    monkeypatch.setattr(reservation_service, "datetime", _FixedDatetime)

    assert BENGALURU_TIMEZONE.key == "Asia/Kolkata"
    assert get_current_rental_date() == date(2026, 6, 16)


def test_validate_rental_date_range_accepts_same_and_ordered_dates() -> None:
    validate_rental_date_range(
        rental_start_date=date(2026, 6, 10),
        rental_end_date=date(2026, 6, 10),
    )
    validate_rental_date_range(
        rental_start_date=date(2026, 6, 10),
        rental_end_date=date(2026, 6, 15),
    )


def test_validate_rental_date_range_rejects_end_before_start() -> None:
    with pytest.raises(ReservationValidationError):
        validate_rental_date_range(
            rental_start_date=date(2026, 6, 10),
            rental_end_date=date(2026, 6, 9),
        )


@pytest.mark.parametrize("quantity", [1, 5])
def test_validate_reservation_quantity_accepts_positive_values(quantity: int) -> None:
    validate_reservation_quantity(quantity)


@pytest.mark.parametrize("quantity", [0, -1, -10])
def test_validate_reservation_quantity_rejects_non_positive_values(
    quantity: int,
) -> None:
    with pytest.raises(ReservationValidationError):
        validate_reservation_quantity(quantity)


def test_peak_concurrent_reserved_quantity_calculates_sweep_line_peak(
    db_session: Session,
) -> None:
    category, product, _, inventory, _, order = _create_scenario(
        db_session, total_quantity=10
    )
    periods = [
        (date(2026, 6, 1), date(2026, 6, 4), 2),
        (date(2026, 6, 3), date(2026, 6, 6), 1),
        (date(2026, 6, 8), date(2026, 6, 10), 2),
    ]
    for start, end, qty in periods:
        item = _create_order_item(
            db_session,
            order_id=order.id,
            product=product,
            category_name=category.name,
            rental_start_date=start,
            rental_end_date=end,
            quantity=qty,
        )
        create_reservation(
            db_session,
            inventory_id=inventory.id,
            order_item_id=item.id,
            quantity=qty,
            rental_start_date=start,
            rental_end_date=end,
        )
    db_session.commit()

    peak = get_peak_concurrent_reserved_quantity(
        db_session,
        inventory_id=inventory.id,
        rental_start_date=date(2026, 6, 1),
        rental_end_date=date(2026, 6, 10),
    )
    assert peak == 3


def test_peak_concurrent_reserved_quantity_handles_adjacent_non_overlapping_ranges(
    db_session: Session,
) -> None:
    category, product, _, inventory, _, order = _create_scenario(
        db_session, total_quantity=5
    )
    item_first = _create_order_item(
        db_session,
        order_id=order.id,
        product=product,
        category_name=category.name,
        rental_start_date=date(2026, 6, 1),
        rental_end_date=date(2026, 6, 5),
        quantity=2,
    )
    item_second = _create_order_item(
        db_session,
        order_id=order.id,
        product=product,
        category_name=category.name,
        rental_start_date=date(2026, 6, 6),
        rental_end_date=date(2026, 6, 10),
        quantity=2,
    )
    create_reservation(
        db_session,
        inventory_id=inventory.id,
        order_item_id=item_first.id,
        quantity=2,
        rental_start_date=date(2026, 6, 1),
        rental_end_date=date(2026, 6, 5),
    )
    create_reservation(
        db_session,
        inventory_id=inventory.id,
        order_item_id=item_second.id,
        quantity=2,
        rental_start_date=date(2026, 6, 6),
        rental_end_date=date(2026, 6, 10),
    )
    db_session.commit()

    peak = get_peak_concurrent_reserved_quantity(
        db_session,
        inventory_id=inventory.id,
        rental_start_date=date(2026, 6, 1),
        rental_end_date=date(2026, 6, 10),
    )
    assert peak == 2


def test_peak_concurrent_reserved_quantity_counts_same_day_boundary_overlap(
    db_session: Session,
) -> None:
    category, product, _, inventory, _, order = _create_scenario(
        db_session, total_quantity=5
    )
    item = _create_order_item(
        db_session,
        order_id=order.id,
        product=product,
        category_name=category.name,
        rental_start_date=date(2026, 6, 1),
        rental_end_date=date(2026, 6, 5),
        quantity=3,
    )
    create_reservation(
        db_session,
        inventory_id=inventory.id,
        order_item_id=item.id,
        quantity=3,
        rental_start_date=date(2026, 6, 1),
        rental_end_date=date(2026, 6, 5),
    )
    db_session.commit()

    assert (
        get_peak_concurrent_reserved_quantity(
            db_session,
            inventory_id=inventory.id,
            rental_start_date=date(2026, 6, 5),
            rental_end_date=date(2026, 6, 8),
        )
        == 3
    )
    assert (
        get_peak_concurrent_reserved_quantity(
            db_session,
            inventory_id=inventory.id,
            rental_start_date=date(2026, 5, 28),
            rental_end_date=date(2026, 6, 1),
        )
        == 3
    )


def test_peak_concurrent_reserved_quantity_ignores_released_other_inventory_and_historical(
    db_session: Session,
) -> None:
    category, product, _, inventory, _, order = _create_scenario(
        db_session, total_quantity=10
    )
    other_warehouse = _create_warehouse(db_session)
    other_inventory = _create_inventory(
        db_session,
        product_id=product.id,
        warehouse_id=other_warehouse.id,
        total_quantity=10,
    )

    released_item = _create_order_item(
        db_session,
        order_id=order.id,
        product=product,
        category_name=category.name,
        rental_start_date=date(2026, 6, 10),
        rental_end_date=date(2026, 6, 12),
        quantity=4,
    )
    released_reservation = create_reservation(
        db_session,
        inventory_id=inventory.id,
        order_item_id=released_item.id,
        quantity=4,
        rental_start_date=date(2026, 6, 10),
        rental_end_date=date(2026, 6, 12),
    )
    release_reservation(db_session, released_reservation)

    other_inv_item = _create_order_item(
        db_session,
        order_id=order.id,
        product=product,
        category_name=category.name,
        rental_start_date=date(2026, 6, 10),
        rental_end_date=date(2026, 6, 12),
        quantity=3,
    )
    create_reservation(
        db_session,
        inventory_id=other_inventory.id,
        order_item_id=other_inv_item.id,
        quantity=3,
        rental_start_date=date(2026, 6, 10),
        rental_end_date=date(2026, 6, 12),
    )

    historical_item = _create_order_item(
        db_session,
        order_id=order.id,
        product=product,
        category_name=category.name,
        rental_start_date=date(2026, 6, 1),
        rental_end_date=date(2026, 6, 9),
        quantity=2,
    )
    create_reservation(
        db_session,
        inventory_id=inventory.id,
        order_item_id=historical_item.id,
        quantity=2,
        rental_start_date=date(2026, 6, 1),
        rental_end_date=date(2026, 6, 9),
    )

    future_outside_item = _create_order_item(
        db_session,
        order_id=order.id,
        product=product,
        category_name=category.name,
        rental_start_date=date(2026, 6, 13),
        rental_end_date=date(2026, 6, 15),
        quantity=2,
    )
    create_reservation(
        db_session,
        inventory_id=inventory.id,
        order_item_id=future_outside_item.id,
        quantity=2,
        rental_start_date=date(2026, 6, 13),
        rental_end_date=date(2026, 6, 15),
    )
    db_session.commit()

    peak = get_peak_concurrent_reserved_quantity(
        db_session,
        inventory_id=inventory.id,
        rental_start_date=date(2026, 6, 10),
        rental_end_date=date(2026, 6, 12),
    )
    assert peak == 0


def test_peak_concurrent_reserved_quantity_handles_date_max_safely(
    db_session: Session,
) -> None:
    category, product, _, inventory, _, order = _create_scenario(
        db_session, total_quantity=5
    )
    item = _create_order_item(
        db_session,
        order_id=order.id,
        product=product,
        category_name=category.name,
        rental_start_date=date(9999, 12, 30),
        rental_end_date=date.max,
        quantity=2,
    )
    create_reservation(
        db_session,
        inventory_id=inventory.id,
        order_item_id=item.id,
        quantity=2,
        rental_start_date=date(9999, 12, 30),
        rental_end_date=date.max,
    )
    db_session.commit()

    peak = get_peak_concurrent_reserved_quantity(
        db_session,
        inventory_id=inventory.id,
        rental_start_date=date(9999, 12, 30),
        rental_end_date=date.max,
    )
    assert peak == 2


def test_availability_and_capacity_respect_legacy_reserved_quantity(
    db_session: Session,
) -> None:
    category, product, _, inventory, _, order = _create_scenario(
        db_session,
        total_quantity=5,
        reserved_quantity=2,
    )
    item = _create_order_item(
        db_session,
        order_id=order.id,
        product=product,
        category_name=category.name,
        rental_start_date=date(2026, 7, 1),
        rental_end_date=date(2026, 7, 3),
        quantity=1,
    )
    create_reservation(
        db_session,
        inventory_id=inventory.id,
        order_item_id=item.id,
        quantity=1,
        rental_start_date=date(2026, 7, 1),
        rental_end_date=date(2026, 7, 3),
    )
    db_session.commit()

    available = get_date_aware_available_quantity(
        db_session,
        inventory=inventory,
        rental_start_date=date(2026, 7, 1),
        rental_end_date=date(2026, 7, 3),
    )
    assert available == 2
    assert inventory.reserved_quantity == 2

    remaining = ensure_reservation_capacity(
        db_session,
        inventory=inventory,
        quantity=2,
        rental_start_date=date(2026, 7, 1),
        rental_end_date=date(2026, 7, 3),
    )
    assert remaining == 2

    with pytest.raises(InsufficientAvailabilityError):
        ensure_reservation_capacity(
            db_session,
            inventory=inventory,
            quantity=3,
            rental_start_date=date(2026, 7, 1),
            rental_end_date=date(2026, 7, 3),
        )


def test_create_reservation_flushes_active_row_without_committing(
    db_session: Session,
) -> None:
    category, product, _, inventory, _, order = _create_scenario(
        db_session,
        total_quantity=4,
        reserved_quantity=1,
    )
    item = _create_order_item(
        db_session,
        order_id=order.id,
        product=product,
        category_name=category.name,
        rental_start_date=date(2026, 8, 1),
        rental_end_date=date(2026, 8, 4),
        quantity=2,
    )
    db_session.commit()

    reservation = create_reservation(
        db_session,
        inventory_id=inventory.id,
        order_item_id=item.id,
        quantity=2,
        rental_start_date=date(2026, 8, 1),
        rental_end_date=date(2026, 8, 4),
    )
    reservation_id = reservation.id

    assert reservation.status == ReservationStatus.ACTIVE
    assert inventory.reserved_quantity == 1
    assert (
        get_date_aware_available_quantity(
            db_session,
            inventory=inventory,
            rental_start_date=date(2026, 8, 1),
            rental_end_date=date(2026, 8, 4),
        )
        == 1
    )

    db_session.rollback()
    assert (
        db_session.scalar(
            select(InventoryReservation).where(
                InventoryReservation.id == reservation_id
            )
        )
        is None
    )


def test_create_reservation_validation_and_duplicate_errors(
    db_session: Session,
) -> None:
    category, product, _, inventory, _, order = _create_scenario(
        db_session, total_quantity=5
    )
    other_product = _create_product(db_session, category_id=category.id)
    item = _create_order_item(
        db_session,
        order_id=order.id,
        product=product,
        category_name=category.name,
        rental_start_date=date(2026, 8, 10),
        rental_end_date=date(2026, 8, 12),
        quantity=2,
    )
    other_warehouse = _create_warehouse(db_session)
    other_product_inventory = _create_inventory(
        db_session,
        product_id=other_product.id,
        warehouse_id=other_warehouse.id,
        total_quantity=5,
    )
    db_session.commit()

    with pytest.raises(ReservationNotFoundError):
        create_reservation(
            db_session,
            inventory_id="missing-inventory-id",
            order_item_id=item.id,
            quantity=2,
            rental_start_date=date(2026, 8, 10),
            rental_end_date=date(2026, 8, 12),
        )

    with pytest.raises(ReservationNotFoundError):
        create_reservation(
            db_session,
            inventory_id=inventory.id,
            order_item_id="missing-order-item-id",
            quantity=2,
            rental_start_date=date(2026, 8, 10),
            rental_end_date=date(2026, 8, 12),
        )

    with pytest.raises(ReservationValidationError):
        create_reservation(
            db_session,
            inventory_id=other_product_inventory.id,
            order_item_id=item.id,
            quantity=2,
            rental_start_date=date(2026, 8, 10),
            rental_end_date=date(2026, 8, 12),
        )

    with pytest.raises(ReservationValidationError):
        create_reservation(
            db_session,
            inventory_id=inventory.id,
            order_item_id=item.id,
            quantity=1,
            rental_start_date=date(2026, 8, 10),
            rental_end_date=date(2026, 8, 12),
        )

    with pytest.raises(ReservationValidationError):
        create_reservation(
            db_session,
            inventory_id=inventory.id,
            order_item_id=item.id,
            quantity=2,
            rental_start_date=date(2026, 8, 11),
            rental_end_date=date(2026, 8, 12),
        )

    with pytest.raises(ReservationValidationError):
        create_reservation(
            db_session,
            inventory_id=inventory.id,
            order_item_id=item.id,
            quantity=2,
            rental_start_date=date(2026, 8, 10),
            rental_end_date=date(2026, 8, 13),
        )

    create_reservation(
        db_session,
        inventory_id=inventory.id,
        order_item_id=item.id,
        quantity=2,
        rental_start_date=date(2026, 8, 10),
        rental_end_date=date(2026, 8, 12),
    )

    with pytest.raises(DuplicateReservationError):
        create_reservation(
            db_session,
            inventory_id=inventory.id,
            order_item_id=item.id,
            quantity=2,
            rental_start_date=date(2026, 8, 10),
            rental_end_date=date(2026, 8, 12),
        )


def test_release_reservation_transitions_idempotently_without_committing(
    db_session: Session,
) -> None:
    category, product, _, inventory, _, order = _create_scenario(
        db_session, total_quantity=3
    )
    item = _create_order_item(
        db_session,
        order_id=order.id,
        product=product,
        category_name=category.name,
        rental_start_date=date(2026, 9, 1),
        rental_end_date=date(2026, 9, 3),
        quantity=2,
    )
    reservation = create_reservation(
        db_session,
        inventory_id=inventory.id,
        order_item_id=item.id,
        quantity=2,
        rental_start_date=date(2026, 9, 1),
        rental_end_date=date(2026, 9, 3),
    )
    db_session.commit()
    reservation_id = reservation.id

    released = release_reservation(db_session, reservation)
    assert released.status == ReservationStatus.RELEASED

    released_again = release_reservation(db_session, released)
    assert released_again.status == ReservationStatus.RELEASED
    assert inventory.reserved_quantity == 0
    assert (
        db_session.scalar(
            select(InventoryReservation).where(
                InventoryReservation.id == reservation_id
            )
        )
        is not None
    )

    db_session.rollback()
    db_session.expire_all()
    persisted = db_session.scalar(
        select(InventoryReservation).where(InventoryReservation.id == reservation_id)
    )
    assert persisted is not None
    assert persisted.status == ReservationStatus.ACTIVE


def test_update_reservation_excludes_self_and_modifies_in_place_without_committing(
    db_session: Session,
) -> None:
    category, product, _, inventory, _, order = _create_scenario(
        db_session, total_quantity=3
    )
    item_primary = _create_order_item(
        db_session,
        order_id=order.id,
        product=product,
        category_name=category.name,
        rental_start_date=date(2026, 10, 1),
        rental_end_date=date(2026, 10, 3),
        quantity=2,
    )
    item_other = _create_order_item(
        db_session,
        order_id=order.id,
        product=product,
        category_name=category.name,
        rental_start_date=date(2026, 10, 4),
        rental_end_date=date(2026, 10, 6),
        quantity=1,
    )
    reservation_primary = create_reservation(
        db_session,
        inventory_id=inventory.id,
        order_item_id=item_primary.id,
        quantity=2,
        rental_start_date=date(2026, 10, 1),
        rental_end_date=date(2026, 10, 3),
    )
    create_reservation(
        db_session,
        inventory_id=inventory.id,
        order_item_id=item_other.id,
        quantity=1,
        rental_start_date=date(2026, 10, 4),
        rental_end_date=date(2026, 10, 6),
    )
    db_session.commit()
    primary_id = reservation_primary.id

    updated = update_reservation(
        db_session,
        reservation_primary,
        rental_end_date=date(2026, 10, 5),
    )
    assert updated.id == primary_id
    assert updated.rental_start_date == date(2026, 10, 1)
    assert updated.rental_end_date == date(2026, 10, 5)
    assert updated.quantity == 2
    assert (
        db_session.scalar(
            select(func.count(InventoryReservation.id)).where(
                InventoryReservation.order_item_id == item_primary.id
            )
        )
        == 1
    )

    db_session.rollback()
    db_session.expire_all()
    persisted = db_session.scalar(
        select(InventoryReservation).where(InventoryReservation.id == primary_id)
    )
    assert persisted is not None
    assert persisted.rental_end_date == date(2026, 10, 3)
    assert persisted.quantity == 2


def test_update_reservation_rejects_insufficient_capacity_released_state_and_missing_inventory(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    category, product, _, inventory, _, order = _create_scenario(
        db_session, total_quantity=3
    )
    item_primary = _create_order_item(
        db_session,
        order_id=order.id,
        product=product,
        category_name=category.name,
        rental_start_date=date(2026, 11, 1),
        rental_end_date=date(2026, 11, 3),
        quantity=2,
    )
    item_conflict = _create_order_item(
        db_session,
        order_id=order.id,
        product=product,
        category_name=category.name,
        rental_start_date=date(2026, 11, 4),
        rental_end_date=date(2026, 11, 6),
        quantity=2,
    )
    reservation_primary = create_reservation(
        db_session,
        inventory_id=inventory.id,
        order_item_id=item_primary.id,
        quantity=2,
        rental_start_date=date(2026, 11, 1),
        rental_end_date=date(2026, 11, 3),
    )
    reservation_conflict = create_reservation(
        db_session,
        inventory_id=inventory.id,
        order_item_id=item_conflict.id,
        quantity=2,
        rental_start_date=date(2026, 11, 4),
        rental_end_date=date(2026, 11, 6),
    )
    db_session.commit()

    with pytest.raises(InsufficientAvailabilityError):
        update_reservation(
            db_session,
            reservation_primary,
            rental_end_date=date(2026, 11, 5),
        )

    db_session.expire_all()
    persisted_primary = db_session.scalar(
        select(InventoryReservation).where(
            InventoryReservation.id == reservation_primary.id
        )
    )
    assert persisted_primary is not None
    assert persisted_primary.rental_end_date == date(2026, 11, 3)
    assert persisted_primary.quantity == 2

    release_reservation(db_session, reservation_conflict)
    db_session.commit()

    with pytest.raises(ReservationStateError):
        update_reservation(
            db_session,
            reservation_conflict,
            quantity=1,
        )

    original_get = db_session.get
    monkeypatch.setattr(
        db_session,
        "get",
        lambda entity, ident: None if entity is Inventory else original_get(entity, ident),
    )
    with pytest.raises(ReservationNotFoundError):
        update_reservation(
            db_session,
            persisted_primary,
            quantity=1,
        )