from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.v1.admin_auth import require_admin_roles
from app.database.connection import get_db
from app.schemas.inventory import (
    AdminInventoryCreateRequest,
    AdminInventoryItemResponse,
    AdminInventoryListResponse,
    AdminInventoryUpdateRequest,
)
from app.services.inventory_service import (
    create_inventory_record,
    list_inventory_records,
    update_inventory_record,
)

router = APIRouter(prefix="/admin/inventory", tags=["Admin Inventory"])

_require_inventory_role = require_admin_roles(
    "super_admin",
    "warehouse_ops",
)


@router.get(
    "",
    response_model=AdminInventoryListResponse,
    dependencies=[Depends(_require_inventory_role)],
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


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=AdminInventoryItemResponse,
    dependencies=[Depends(_require_inventory_role)],
)
def create_admin_inventory(
    payload: AdminInventoryCreateRequest,
    db: Session = Depends(get_db),
) -> AdminInventoryItemResponse:
    inventory = create_inventory_record(
        db=db,
        product_id=payload.product_id,
        warehouse_id=payload.warehouse_id,
        total_quantity=payload.total_quantity,
    )
    return AdminInventoryItemResponse.model_validate(inventory)


@router.patch(
    "/{inventory_id}",
    response_model=AdminInventoryItemResponse,
    dependencies=[Depends(_require_inventory_role)],
)
def update_admin_inventory(
    inventory_id: str,
    payload: AdminInventoryUpdateRequest,
    db: Session = Depends(get_db),
) -> AdminInventoryItemResponse:
    inventory = update_inventory_record(
        db=db,
        inventory_id=inventory_id,
        total_quantity=payload.total_quantity,
    )
    return AdminInventoryItemResponse.model_validate(inventory)