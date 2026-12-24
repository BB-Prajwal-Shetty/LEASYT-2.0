from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.v1.admin_auth import require_admin_roles
from app.database.connection import get_db
from app.models import AdminUser, OrderStatus
from app.schemas.admin_order import (
    AdminOrderDetailResponse,
    AdminOrderListResponse,
    AdminOrderStatusUpdateRequest,
)
from app.services.admin_order_service import (
    get_admin_order_detail,
    list_admin_orders,
    update_admin_order_status,
)

router = APIRouter(prefix="/admin/orders", tags=["Admin Orders"])

_require_order_role = require_admin_roles("super_admin", "warehouse_ops")


@router.get(
    "",
    response_model=AdminOrderListResponse,
    dependencies=[Depends(_require_order_role)],
)
def get_admin_orders(
    order_status: OrderStatus | None = Query(default=None, alias="status"),
    customer_id: str | None = Query(default=None),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=10, ge=1, le=50),
    db: Session = Depends(get_db),
) -> AdminOrderListResponse:
    """List orders with optional status and customer filters."""
    return list_admin_orders(
        db=db,
        order_status=order_status,
        customer_id=customer_id,
        offset=offset,
        limit=limit,
    )


@router.get(
    "/{order_id}",
    response_model=AdminOrderDetailResponse,
    dependencies=[Depends(_require_order_role)],
)
def get_admin_order(
    order_id: str,
    db: Session = Depends(get_db),
) -> AdminOrderDetailResponse:
    """Retrieve full order details for an administrator."""
    return get_admin_order_detail(db=db, order_id=order_id)


@router.patch(
    "/{order_id}/status",
    response_model=AdminOrderDetailResponse,
)
def patch_admin_order_status(
    order_id: str,
    payload: AdminOrderStatusUpdateRequest,
    current_admin: AdminUser = Depends(_require_order_role),
    db: Session = Depends(get_db),
) -> AdminOrderDetailResponse:
    """Validate and update an order's status and record status history."""
    return update_admin_order_status(
        db=db,
        admin=current_admin,
        order_id=order_id,
        payload=payload,
    )
