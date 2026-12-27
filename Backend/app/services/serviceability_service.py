from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.category import Category
from app.models.inventory import Inventory
from app.models.product import Product
from app.models.warehouse import Warehouse
from app.models.warehouse_service_area import WarehouseServiceArea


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


def get_product_available_quantity(
    db: Session,
    *,
    product_id: str,
    warehouse_id: str,
) -> int:
    """Return available stock for an active product/category at an active warehouse."""
    if not product_id or not warehouse_id:
        return 0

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
    inventory = db.scalar(stmt)
    if inventory is None:
        return 0
    return inventory.available_quantity