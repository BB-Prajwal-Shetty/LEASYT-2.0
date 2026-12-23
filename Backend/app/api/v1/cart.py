from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.database.connection import get_db
from app.models import User
from app.schemas.cart import (
    CartItemCreateRequest,
    CartItemUpdateRequest,
    CartResponse,
)
from app.schemas.coupon import CouponValidateRequest, CouponValidateResponse
from app.services.cart_service import (
    add_cart_item,
    delete_cart_item,
    get_cart,
    update_cart_item,
)
from app.services.coupon_service import validate_coupon_for_cart

router = APIRouter(prefix="/cart", tags=["Cart"])


@router.get("", response_model=CartResponse)
def get_customer_cart(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartResponse:
    return get_cart(db=db, user=current_user)


@router.post("/items", response_model=CartResponse)
def add_item_to_cart(
    payload: CartItemCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartResponse:
    return add_cart_item(
        db=db,
        user=current_user,
        product_id=payload.product_id,
        rental_start_date=payload.rental_start_date,
        rental_duration_days=payload.rental_duration_days,
        quantity=payload.quantity,
    )


@router.patch("/items/{item_id}", response_model=CartResponse)
def update_item_in_cart(
    item_id: str,
    payload: CartItemUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartResponse:
    return update_cart_item(
        db=db,
        user=current_user,
        item_id=item_id,
        quantity=payload.quantity,
        rental_start_date=payload.rental_start_date,
        rental_duration_days=payload.rental_duration_days,
    )


@router.delete(
    "/items/{item_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def remove_item_from_cart(
    item_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    delete_cart_item(db=db, user=current_user, item_id=item_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/coupon/validate", response_model=CouponValidateResponse)
def validate_coupon_preview(
    payload: CouponValidateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CouponValidateResponse:
    return validate_coupon_for_cart(
        db=db,
        user=current_user,
        code=payload.code,
    )