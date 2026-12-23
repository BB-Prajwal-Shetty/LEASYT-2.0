from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.v1.admin_auth import require_admin_roles
from app.database.connection import get_db
from app.schemas.inventory import (
    AdminInventoryItemResponse,
    AdminInventoryListResponse,
)
from app.services.inventory_service import list_inventory_records

router = APIRouter(prefix="/admin/inventory", tags=["Admin Inventory"])

_require_inventory_read_role = require_admin_roles(
    "super_admin",
    "warehouse_ops",
)


@router.get(
    "",
    response_model=AdminInventoryListResponse,
    dependencies=[Depends(_require_inventory_read_role)],
)
def get_admin_inventory(
    product_id: str | None = None,
    warehouse_id: str | None = None,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> AdminInventoryListResponse:
    items, total = list_inventory_records(
        db=db,
        product_id=product_id,
        warehouse_id=warehouse_id,
        skip=skip,
        limit=limit,
    )
    return AdminInventoryListResponse(
        items=[AdminInventoryItemResponse.model_validate(item) for item in items],
        total=total,
        skip=skip,
        limit=limit,
    )