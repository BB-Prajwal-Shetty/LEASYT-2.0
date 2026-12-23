from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models import Cart, CartItem, CartStatus, Coupon, DiscountType, Order, OrderStatus, User
from app.schemas.coupon import CouponValidateResponse

_MONEY_QUANTUM = Decimal("0.01")


def _quantize_money(amount: Decimal) -> Decimal:
    return amount.quantize(_MONEY_QUANTUM, rounding=ROUND_HALF_UP)


def _to_utc_datetime(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _calculate_cart_subtotals(cart: Cart) -> tuple[Decimal, Decimal]:
    rental_subtotal = Decimal("0.00")
    security_deposit_total = Decimal("0.00")

    for item in cart.items:
        daily_price = _quantize_money(Decimal(item.product.daily_rental_price))
        security_deposit = _quantize_money(Decimal(item.product.security_deposit))

        item_rental = _quantize_money(
            daily_price * item.rental_duration_days * item.quantity
        )
        item_deposit = _quantize_money(security_deposit * item.quantity)

        rental_subtotal += item_rental
        security_deposit_total += item_deposit

    return _quantize_money(rental_subtotal), _quantize_money(security_deposit_total)


def validate_coupon_for_cart(
    db: Session,
    *,
    user: User,
    code: str,
) -> CouponValidateResponse:
    """Validate coupon eligibility against the customer's active cart and return a preview."""
    normalized_code = code.strip().upper()
    if not normalized_code:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Coupon code must not be empty.",
        )

    cart = db.scalar(
        select(Cart)
        .where(
            Cart.user_id == user.id,
            Cart.status == CartStatus.ACTIVE,
        )
        .options(selectinload(Cart.items).selectinload(CartItem.product))
    )
    if cart is None or not cart.items:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Cannot validate coupon on an empty cart.",
        )

    rental_subtotal, security_deposit_total = _calculate_cart_subtotals(cart)
    if rental_subtotal <= Decimal("0.00"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Cart has no eligible rental subtotal for coupon discount.",
        )

    coupon = db.scalar(
        select(Coupon).where(
            Coupon.code == normalized_code,
            Coupon.is_active.is_(True),
        )
    )
    if coupon is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Active coupon not found.",
        )

    now_utc = datetime.now(timezone.utc)
    if coupon.starts_at is not None and now_utc < _to_utc_datetime(coupon.starts_at):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Coupon is not active yet.",
        )
    if coupon.expires_at is not None and now_utc >= _to_utc_datetime(coupon.expires_at):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Coupon has expired.",
        )

    if coupon.min_rental_subtotal is not None:
        min_subtotal = _quantize_money(Decimal(coupon.min_rental_subtotal))
        if rental_subtotal < min_subtotal:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Cart rental subtotal does not meet the minimum required for this coupon.",
            )

    base_usage_stmt = select(func.count(Order.id)).where(
        Order.coupon_id == coupon.id,
        Order.status != OrderStatus.CANCELLED,
    )

    if coupon.usage_limit is not None:
        global_used = db.scalar(base_usage_stmt) or 0
        if global_used >= coupon.usage_limit:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Coupon global usage limit has been reached.",
            )

    if coupon.per_customer_limit is not None:
        user_used = db.scalar(base_usage_stmt.where(Order.user_id == user.id)) or 0
        if user_used >= coupon.per_customer_limit:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="You have reached the usage limit for this coupon.",
            )

    discount_value = _quantize_money(Decimal(coupon.discount_value))
    if coupon.discount_type == DiscountType.PERCENTAGE:
        discount_amount = _quantize_money((rental_subtotal * discount_value) / Decimal("100"))
    else:
        discount_amount = discount_value

    if coupon.max_discount_amount is not None:
        max_cap = _quantize_money(Decimal(coupon.max_discount_amount))
        discount_amount = min(discount_amount, max_cap)

    discount_amount = _quantize_money(
        max(Decimal("0.00"), min(discount_amount, rental_subtotal))
    )
    discounted_rental_subtotal = _quantize_money(rental_subtotal - discount_amount)
    estimated_total = _quantize_money(discounted_rental_subtotal + security_deposit_total)

    return CouponValidateResponse(
        code=coupon.code,
        discount_type=coupon.discount_type,
        discount_value=discount_value,
        rental_subtotal=rental_subtotal,
        discount_amount=discount_amount,
        discounted_rental_subtotal=discounted_rental_subtotal,
        security_deposit_total=security_deposit_total,
        estimated_total=estimated_total,
        message="Coupon is valid for preview and will be checked again at checkout.",
    )