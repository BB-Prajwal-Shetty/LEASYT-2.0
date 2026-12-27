from datetime import date

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.models import Inventory, Product, Warehouse
from app.services.reservation_service import (
    get_current_rental_date,
    get_peak_concurrent_reserved_quantity,
)


def _normalize_filter_id(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = value.strip()
    return normalized or None


def _get_inventory_with_relations(db: Session, inventory_id: str) -> Inventory | None:
    return db.scalar(
        select(Inventory)
        .where(Inventory.id == inventory_id)
        .options(
            selectinload(Inventory.product),
            selectinload(Inventory.warehouse),
        )
    )


def _is_duplicate_inventory_error(exc: IntegrityError) -> bool:
    message = str(exc.orig or exc).lower()
    if "uq_inventory_product_warehouse" in message:
        return True
    return (
        "unique constraint failed" in message
        and "inventory.product_id" in message
        and "inventory.warehouse_id" in message
    )


def _is_reserved_lte_total_error(exc: IntegrityError) -> bool:
    message = str(exc.orig or exc).lower()
    if "ck_inventory_reserved_lte_total" in message:
        return True
    return (
        "check constraint failed" in message
        and "reserved_quantity <= total_quantity" in message
    )


def list_inventory_records(
    db: Session,
    *,
    product_id: str | None = None,
    warehouse_id: str | None = None,
    skip: int = 0,
    limit: int = 20,
) -> tuple[list[Inventory], int]:
    """Return paginated inventory records and total count matching optional filters."""
    normalized_product_id = _normalize_filter_id(product_id)
    normalized_warehouse_id = _normalize_filter_id(warehouse_id)

    conditions = []
    if normalized_product_id is not None:
        conditions.append(Inventory.product_id == normalized_product_id)
    if normalized_warehouse_id is not None:
        conditions.append(Inventory.warehouse_id == normalized_warehouse_id)

    count_stmt = select(func.count(Inventory.id))
    if conditions:
        count_stmt = count_stmt.where(*conditions)

    total = db.scalar(count_stmt) or 0
    if total == 0:
        return [], 0

    stmt = (
        select(Inventory)
        .join(Inventory.product)
        .join(Inventory.warehouse)
        .options(
            selectinload(Inventory.product),
            selectinload(Inventory.warehouse),
        )
    )
    if conditions:
        stmt = stmt.where(*conditions)

    stmt = (
        stmt.order_by(
            Product.name.asc(),
            Warehouse.name.asc(),
            Inventory.id.asc(),
        )
        .offset(skip)
        .limit(limit)
    )

    items = list(db.scalars(stmt).all())
    return items, total


def create_inventory_record(
    db: Session,
    *,
    product_id: str,
    warehouse_id: str,
    total_quantity: int,
) -> Inventory:
    """Create a new inventory record for an active product and active warehouse."""
    if total_quantity < 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Total quantity must be non-negative.",
        )

    normalized_product_id = product_id.strip()
    normalized_warehouse_id = warehouse_id.strip()

    product = db.scalar(
        select(Product).where(
            Product.id == normalized_product_id,
            Product.is_active.is_(True),
        )
    )
    if product is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Active product not found.",
        )

    warehouse = db.scalar(
        select(Warehouse).where(
            Warehouse.id == normalized_warehouse_id,
            Warehouse.is_active.is_(True),
        )
    )
    if warehouse is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Active warehouse not found.",
        )

    existing = db.scalar(
        select(Inventory).where(
            Inventory.product_id == normalized_product_id,
            Inventory.warehouse_id == normalized_warehouse_id,
        )
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Inventory record already exists for this product and warehouse.",
        )

    inventory = Inventory(
        product_id=normalized_product_id,
        warehouse_id=normalized_warehouse_id,
        total_quantity=total_quantity,
        reserved_quantity=0,
    )
    db.add(inventory)

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if _is_duplicate_inventory_error(exc):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Inventory record already exists for this product and warehouse.",
            ) from exc
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while creating inventory record.",
        ) from exc

    db.refresh(inventory)
    created = _get_inventory_with_relations(db, inventory.id)
    if created is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to load created inventory record.",
        )
    return created


def update_inventory_record(
    db: Session,
    *,
    inventory_id: str,
    total_quantity: int,
) -> Inventory:
    """Update total_quantity for an existing inventory record."""
    if total_quantity < 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Total quantity must be non-negative.",
        )

    inventory = db.scalar(
        select(Inventory)
        .where(Inventory.id == inventory_id)
        .with_for_update()
    )
    if inventory is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Inventory record not found.",
        )

    if total_quantity < inventory.reserved_quantity:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Total quantity cannot be less than reserved quantity.",
        )

    if total_quantity < inventory.total_quantity:
        today = get_current_rental_date()
        peak_future_reserved = get_peak_concurrent_reserved_quantity(
            db,
            inventory_id=inventory.id,
            rental_start_date=today,
            rental_end_date=date.max,
            lock_for_update=True,
        )
        minimum_required_quantity = inventory.reserved_quantity + peak_future_reserved
        if total_quantity < minimum_required_quantity:
            db.rollback()
            if peak_future_reserved == 0:
                detail = "Total quantity cannot be less than reserved quantity."
            else:
                detail = (
                    "Total quantity cannot be reduced below legacy reserved stock "
                    f"and active future reservations (minimum required: {minimum_required_quantity})."
                )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=detail,
            )

    inventory.total_quantity = total_quantity

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if _is_reserved_lte_total_error(exc):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Total quantity cannot be less than reserved quantity.",
            ) from exc
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while updating inventory record.",
        ) from exc

    db.refresh(inventory)
    updated = _get_inventory_with_relations(db, inventory.id)
    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Inventory record not found.",
        )
    return updated