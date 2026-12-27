from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.inventory import Inventory
from app.models.inventory_reservation import InventoryReservation, ReservationStatus
from app.models.order_item import OrderItem

BENGALURU_TIMEZONE = ZoneInfo("Asia/Kolkata")


class ReservationError(Exception):
    """Base exception for inventory reservation domain errors."""


class ReservationValidationError(ReservationError, ValueError):
    """Raised when reservation input values or rental dates are invalid."""


class ReservationNotFoundError(ReservationError):
    """Raised when a referenced inventory or order item record does not exist."""


class ReservationStateError(ReservationError):
    """Raised when an operation is invalid for the reservation's current status."""


class DuplicateReservationError(ReservationError):
    """Raised when an order item already has an inventory reservation."""


class InsufficientAvailabilityError(ReservationError):
    """Raised when available date-scoped inventory cannot satisfy the request."""


def get_current_rental_date() -> date:
    """Return the current calendar date in the Asia/Kolkata timezone."""
    return datetime.now(BENGALURU_TIMEZONE).date()


def validate_rental_date_range(
    rental_start_date: date,
    rental_end_date: date,
) -> None:
    """Ensure the inclusive rental date range is valid."""
    if rental_end_date < rental_start_date:
        raise ReservationValidationError(
            "rental_end_date cannot be earlier than rental_start_date."
        )


def validate_reservation_quantity(quantity: int) -> None:
    """Ensure reservation quantity is at least 1."""
    if quantity < 1:
        raise ReservationValidationError("Reservation quantity must be at least 1.")


def get_peak_concurrent_reserved_quantity(
    db: Session,
    *,
    inventory_id: str,
    rental_start_date: date,
    rental_end_date: date,
    exclude_reservation_id: str | None = None,
    lock_for_update: bool = False,
) -> int:
    """Return peak concurrent ACTIVE reserved units across an inclusive date range."""
    validate_rental_date_range(
        rental_start_date=rental_start_date,
        rental_end_date=rental_end_date,
    )

    stmt = select(InventoryReservation).where(
        InventoryReservation.inventory_id == inventory_id,
        InventoryReservation.status == ReservationStatus.ACTIVE,
        InventoryReservation.rental_start_date <= rental_end_date,
        InventoryReservation.rental_end_date >= rental_start_date,
    )
    if exclude_reservation_id is not None:
        stmt = stmt.where(InventoryReservation.id != exclude_reservation_id)
    if lock_for_update:
        stmt = stmt.with_for_update()

    overlapping_reservations = db.scalars(stmt).all()
    if not overlapping_reservations:
        return 0

    events: list[tuple[date, int]] = []
    for reservation in overlapping_reservations:
        events.append((reservation.rental_start_date, reservation.quantity))
        if reservation.rental_end_date < date.max:
            events.append(
                (reservation.rental_end_date + timedelta(days=1), -reservation.quantity)
            )

    # Sort by event date, processing removals (-quantity) before additions (+quantity).
    events.sort(key=lambda event: (event[0], event[1]))

    running_reserved = 0
    peak_reserved = 0
    for event_date, delta in events:
        if event_date > rental_end_date:
            break
        running_reserved += delta
        if running_reserved > peak_reserved:
            peak_reserved = running_reserved

    return peak_reserved


def get_date_aware_available_quantity(
    db: Session,
    *,
    inventory: Inventory,
    rental_start_date: date,
    rental_end_date: date,
    exclude_reservation_id: str | None = None,
    lock_for_update: bool = False,
) -> int:
    """Return date-aware available stock for an inventory record over an inclusive range."""
    peak_reserved = get_peak_concurrent_reserved_quantity(
        db,
        inventory_id=inventory.id,
        rental_start_date=rental_start_date,
        rental_end_date=rental_end_date,
        exclude_reservation_id=exclude_reservation_id,
        lock_for_update=lock_for_update,
    )
    base_capacity = inventory.available_quantity
    return max(0, base_capacity - peak_reserved)


def ensure_reservation_capacity(
    db: Session,
    *,
    inventory: Inventory,
    quantity: int,
    rental_start_date: date,
    rental_end_date: date,
    exclude_reservation_id: str | None = None,
    lock_for_update: bool = False,
) -> int:
    """Validate requested quantity against date-aware availability and return available units."""
    validate_reservation_quantity(quantity)
    available = get_date_aware_available_quantity(
        db,
        inventory=inventory,
        rental_start_date=rental_start_date,
        rental_end_date=rental_end_date,
        exclude_reservation_id=exclude_reservation_id,
        lock_for_update=lock_for_update,
    )
    if available < quantity:
        raise InsufficientAvailabilityError(
            f"Insufficient inventory for requested rental dates: "
            f"requested {quantity}, available {available}."
        )
    return available


def create_reservation(
    db: Session,
    *,
    inventory_id: str,
    order_item_id: str,
    quantity: int,
    rental_start_date: date,
    rental_end_date: date,
    lock_for_update: bool = False,
) -> InventoryReservation:
    """Create and flush an ACTIVE date-scoped reservation without committing."""
    validate_reservation_quantity(quantity)
    validate_rental_date_range(rental_start_date, rental_end_date)

    inventory = db.get(Inventory, inventory_id)
    if inventory is None:
        raise ReservationNotFoundError("Inventory record not found.")

    order_item = db.get(OrderItem, order_item_id)
    if order_item is None:
        raise ReservationNotFoundError("Order item not found.")

    if order_item.product_id != inventory.product_id:
        raise ReservationValidationError(
            "Inventory product does not match the order item product."
        )    

    if (
        order_item.quantity != quantity
        or order_item.rental_start_date != rental_start_date
        or order_item.rental_end_date != rental_end_date
    ):
        raise ReservationValidationError(
            "Reservation details must match the order item."
        )

    existing_reservation = db.scalar(
        select(InventoryReservation).where(
            InventoryReservation.order_item_id == order_item_id
        )
    )
    if existing_reservation is not None:
        raise DuplicateReservationError(
            "An inventory reservation already exists for this order item."
        )

    ensure_reservation_capacity(
        db,
        inventory=inventory,
        quantity=quantity,
        rental_start_date=rental_start_date,
        rental_end_date=rental_end_date,
        lock_for_update=lock_for_update,
    )

    reservation = InventoryReservation(
        inventory_id=inventory.id,
        order_item_id=order_item.id,
        quantity=quantity,
        rental_start_date=rental_start_date,
        rental_end_date=rental_end_date,
        status=ReservationStatus.ACTIVE,
    )
    db.add(reservation)
    db.flush()
    return reservation


def release_reservation(
    db: Session,
    reservation: InventoryReservation,
) -> InventoryReservation:
    """Transition an ACTIVE reservation to RELEASED idempotently without committing."""
    if reservation.status == ReservationStatus.RELEASED:
        return reservation

    reservation.status = ReservationStatus.RELEASED
    db.flush()
    return reservation


def update_reservation(
    db: Session,
    reservation: InventoryReservation,
    *,
    quantity: int | None = None,
    rental_start_date: date | None = None,
    rental_end_date: date | None = None,
    lock_for_update: bool = False,
) -> InventoryReservation:
    """Validate capacity excluding self and update an ACTIVE reservation in place."""
    if reservation.status != ReservationStatus.ACTIVE:
        raise ReservationStateError("Only active reservations can be updated.")

    target_quantity = reservation.quantity if quantity is None else quantity
    target_start_date = (
        reservation.rental_start_date
        if rental_start_date is None
        else rental_start_date
    )
    target_end_date = (
        reservation.rental_end_date if rental_end_date is None else rental_end_date
    )

    validate_reservation_quantity(target_quantity)
    validate_rental_date_range(target_start_date, target_end_date)

    inventory = db.get(Inventory, reservation.inventory_id)
    if inventory is None:
        raise ReservationNotFoundError("Inventory record not found.")

    ensure_reservation_capacity(
        db,
        inventory=inventory,
        quantity=target_quantity,
        rental_start_date=target_start_date,
        rental_end_date=target_end_date,
        exclude_reservation_id=reservation.id,
        lock_for_update=lock_for_update,
    )

    reservation.quantity = target_quantity
    reservation.rental_start_date = target_start_date
    reservation.rental_end_date = target_end_date
    db.flush()
    return reservation