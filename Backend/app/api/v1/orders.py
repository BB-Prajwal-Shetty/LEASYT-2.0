from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.database.connection import get_db
from app.models import User
from app.schemas.order import (
    OrderCreateRequest,
    OrderCreateResponse,
    OrderDetailResponse,
    OrderListResponse,
)
from app.services.order_service import (
    create_order,
    get_customer_order_detail,
    list_customer_orders,
)

router = APIRouter(prefix="/orders", tags=["Orders"])


@router.get("", response_model=OrderListResponse)
def get_customer_orders(
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=10, ge=1, le=50),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderListResponse:
    return list_customer_orders(
        db=db,
        user=current_user,
        offset=offset,
        limit=limit,
    )


@router.get("/{order_id}", response_model=OrderDetailResponse)
def get_customer_order(
    order_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderDetailResponse:
    return get_customer_order_detail(
        db=db,
        user=current_user,
        order_id=order_id,
    )


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=OrderCreateResponse,
)
def place_order(
    payload: OrderCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderCreateResponse:
    return create_order(
        db=db,
        user=current_user,
        request=payload,
    )