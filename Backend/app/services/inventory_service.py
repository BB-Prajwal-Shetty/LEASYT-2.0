from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models import Inventory, Product, Warehouse


def _normalize_filter_id(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = value.strip()
    return normalized or None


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