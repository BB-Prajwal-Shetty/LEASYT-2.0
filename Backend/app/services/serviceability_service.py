from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.category import Category
from app.models.inventory import Inventory
from app.models.product import Product
from app.models.warehouse import Warehouse
from app.models.warehouse_service_area import WarehouseServiceArea
from app.services.reservation_service import (
    get_date_aware_available_quantity,
    validate_rental_date_range,
)


def resolve_warehouse_by_postal_code(
    db: Session,
    postal_code: str,
) -> Warehouse | None:
    """Return the active warehouse mapped to the given postal code, or None."""
    normalized_postal_code = postal_code.strip()
    if not normalized_postal_code:
        return None

    stmt = (
        select(Warehouse)
        .join(
            WarehouseServiceArea,
            WarehouseServiceArea.warehouse_id == Warehouse.id,
        )
        .where(
            WarehouseServiceArea.postal_code == normalized_postal_code,
            WarehouseServiceArea.is_active.is_(True),
            Warehouse.is_active.is_(True),
        )
    )
    return db.scalar(stmt)


def _get_active_inventory(
    db: Session,
    *,
    product_id: str,
    warehouse_id: str,
) -> Inventory | None:
    """Return Inventory for an active product, category, and warehouse, or None."""
    if not product_id or not warehouse_id:
        return None

    stmt = (
        select(Inventory)
        .join(Product, Inventory.product_id == Product.id)
        .join(Category, Product.category_id == Category.id)
        .join(Warehouse, Inventory.warehouse_id == Warehouse.id)
        .where(
            Inventory.product_id == product_id,
            Inventory.warehouse_id == warehouse_id,
            Product.is_active.is_(True),
            Category.is_active.is_(True),
            Warehouse.is_active.is_(True),
        )
    )
    return db.scalar(stmt)


def get_product_available_quantity(
    db: Session,
    *,
    product_id: str,
    warehouse_id: str,
) -> int:
    """Return available stock for an active product/category at an active warehouse."""
    inventory = _get_active_inventory(
        db,
        product_id=product_id,
        warehouse_id=warehouse_id,
    )
    if inventory is None:
        return 0
    return inventory.available_quantity


def get_product_available_quantity_for_dates(
    db: Session,
    *,
    product_id: str,
    warehouse_id: str,
    rental_start_date: date,
    rental_end_date: date,
) -> int:
    """Return date-aware available stock for an active product/category/warehouse."""
    validate_rental_date_range(rental_start_date, rental_end_date)

    inventory = _get_active_inventory(
        db,
        product_id=product_id,
        warehouse_id=warehouse_id,
    )
    if inventory is None:
        return 0

    return get_date_aware_available_quantity(
        db,
        inventory=inventory,
        rental_start_date=rental_start_date,
        rental_end_date=rental_end_date,
    )