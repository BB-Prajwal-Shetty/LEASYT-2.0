from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.models import Category, Product, User
from app.models.cart import Cart, CartItem, CartStatus
from app.schemas.cart import CartItemResponse, CartProductSummary, CartResponse

_MONEY_QUANTUM = Decimal("0.01")


def _quantize_money(amount: Decimal) -> Decimal:
    return amount.quantize(_MONEY_QUANTUM, rounding=ROUND_HALF_UP)


def _validate_start_date(rental_start_date: date) -> None:
    if rental_start_date < date.today():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Rental start date cannot be in the past.",
        )


def _load_cart_for_user(db: Session, user_id: str) -> Cart | None:
    return db.scalar(
        select(Cart)
        .where(
            Cart.user_id == user_id,
            Cart.status == CartStatus.ACTIVE,
        )
        .options(
            selectinload(Cart.items)
            .selectinload(CartItem.product)
            .selectinload(Product.category)
        )
    )


def _is_unique_constraint_error(exc: IntegrityError) -> bool:
    message = str(exc.orig or exc).lower()
    return "unique constraint failed" in message or "duplicate entry" in message


def _get_or_create_active_cart(db: Session, user_id: str) -> Cart:
    cart = _load_cart_for_user(db, user_id)
    if cart is not None:
        return cart

    cart = Cart(user_id=user_id, status=CartStatus.ACTIVE)
    db.add(cart)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if _is_unique_constraint_error(exc):
            existing = _load_cart_for_user(db, user_id)
            if existing is not None:
                return existing
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while creating cart.",
        ) from exc

    db.refresh(cart)
    loaded = _load_cart_for_user(db, user_id)
    if loaded is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to load cart.",
        )
    return loaded


def _ensure_cart_is_active(cart: Cart) -> None:
    if cart.status == CartStatus.CONVERTED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot modify a converted cart.",
        )


def _build_cart_response(cart: Cart) -> CartResponse:
    sorted_items = sorted(
        cart.items,
        key=lambda item: (item.rental_start_date, item.product.name, item.id),
    )

    item_responses: list[CartItemResponse] = []
    item_count = 0
    cart_rental_subtotal = Decimal("0.00")
    cart_security_deposit_total = Decimal("0.00")

    for item in sorted_items:
        daily_price = _quantize_money(Decimal(item.product.daily_rental_price))
        security_deposit = _quantize_money(Decimal(item.product.security_deposit))

        item_rental_subtotal = _quantize_money(
            daily_price * item.rental_duration_days * item.quantity
        )
        item_security_deposit_total = _quantize_money(security_deposit * item.quantity)
        item_estimated_total = _quantize_money(
            item_rental_subtotal + item_security_deposit_total
        )

        item_count += item.quantity
        cart_rental_subtotal += item_rental_subtotal
        cart_security_deposit_total += item_security_deposit_total

        item_responses.append(
            CartItemResponse(
                id=item.id,
                product=CartProductSummary.model_validate(item.product),
                rental_start_date=item.rental_start_date,
                rental_duration_days=item.rental_duration_days,
                quantity=item.quantity,
                rental_subtotal=item_rental_subtotal,
                security_deposit_total=item_security_deposit_total,
                estimated_total=item_estimated_total,
            )
        )

    cart_rental_subtotal = _quantize_money(cart_rental_subtotal)
    cart_security_deposit_total = _quantize_money(cart_security_deposit_total)
    cart_estimated_total = _quantize_money(
        cart_rental_subtotal + cart_security_deposit_total
    )

    return CartResponse(
        id=cart.id,
        status=cart.status,
        items=item_responses,
        item_count=item_count,
        rental_subtotal=cart_rental_subtotal,
        security_deposit_total=cart_security_deposit_total,
        estimated_total=cart_estimated_total,
    )


def get_cart(db: Session, *, user: User) -> CartResponse:
    """Retrieve the authenticated customer's cart, creating an active one if absent."""
    cart = _get_or_create_active_cart(db, user.id)
    return _build_cart_response(cart)


def add_cart_item(
    db: Session,
    *,
    user: User,
    product_id: str,
    rental_start_date: date,
    rental_duration_days: int,
    quantity: int,
) -> CartResponse:
    """Add an item to the customer's active cart or increment an existing matching line."""
    _validate_start_date(rental_start_date)

    if quantity < 1 or quantity > 10:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Quantity must be between 1 and 10.",
        )
    if rental_duration_days < 1 or rental_duration_days > 30:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Rental duration must be between 1 and 30 days.",
        )

    normalized_product_id = product_id.strip()
    product = db.scalar(
        select(Product)
        .join(Product.category)
        .where(
            Product.id == normalized_product_id,
            Product.is_active.is_(True),
            Category.is_active.is_(True),
        )
        .options(selectinload(Product.category))
    )
    if product is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Active product not found.",
        )

    cart = _get_or_create_active_cart(db, user.id)
    _ensure_cart_is_active(cart)

    existing_item = db.scalar(
        select(CartItem).where(
            CartItem.cart_id == cart.id,
            CartItem.product_id == product.id,
            CartItem.rental_start_date == rental_start_date,
            CartItem.rental_duration_days == rental_duration_days,
        )
    )

    if existing_item is not None:
        new_quantity = existing_item.quantity + quantity
        if new_quantity > 10:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Total quantity for this cart item cannot exceed 10.",
            )
        existing_item.quantity = new_quantity
    else:
        db.add(
            CartItem(
                cart_id=cart.id,
                product_id=product.id,
                rental_start_date=rental_start_date,
                rental_duration_days=rental_duration_days,
                quantity=quantity,
            )
        )

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if _is_unique_constraint_error(exc):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cart item already exists for this product, start date, and duration.",
            ) from exc
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while adding cart item.",
        ) from exc

    updated_cart = _load_cart_for_user(db, user.id)
    if updated_cart is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to load updated cart.",
        )
    return _build_cart_response(updated_cart)


def update_cart_item(
    db: Session,
    *,
    user: User,
    item_id: str,
    quantity: int | None = None,
    rental_start_date: date | None = None,
    rental_duration_days: int | None = None,
) -> CartResponse:
    """Update quantity, start date, or duration for an item in the customer's active cart."""
    if rental_start_date is not None:
        _validate_start_date(rental_start_date)

    item = db.scalar(
        select(CartItem)
        .join(CartItem.cart)
        .where(
            CartItem.id == item_id,
            Cart.user_id == user.id,
        )
        .options(selectinload(CartItem.cart))
    )
    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Cart item not found.",
        )

    _ensure_cart_is_active(item.cart)

    target_quantity = quantity if quantity is not None else item.quantity
    target_start_date = (
        rental_start_date if rental_start_date is not None else item.rental_start_date
    )
    target_duration_days = (
        rental_duration_days
        if rental_duration_days is not None
        else item.rental_duration_days
    )

    if target_quantity < 1 or target_quantity > 10:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Quantity must be between 1 and 10.",
        )
    if target_duration_days < 1 or target_duration_days > 30:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Rental duration must be between 1 and 30 days.",
        )

    colliding_item = db.scalar(
        select(CartItem).where(
            CartItem.cart_id == item.cart_id,
            CartItem.product_id == item.product_id,
            CartItem.rental_start_date == target_start_date,
            CartItem.rental_duration_days == target_duration_days,
            CartItem.id != item.id,
        )
    )
    if colliding_item is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Another cart item already exists for this product, start date, and duration.",
        )

    item.quantity = target_quantity
    item.rental_start_date = target_start_date
    item.rental_duration_days = target_duration_days

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if _is_unique_constraint_error(exc):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Another cart item already exists for this product, start date, and duration.",
            ) from exc
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while updating cart item.",
        ) from exc

    updated_cart = _load_cart_for_user(db, user.id)
    if updated_cart is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to load updated cart.",
        )
    return _build_cart_response(updated_cart)


def delete_cart_item(db: Session, *, user: User, item_id: str) -> None:
    """Delete an item belonging to the authenticated customer's active cart."""
    item = db.scalar(
        select(CartItem)
        .join(CartItem.cart)
        .where(
            CartItem.id == item_id,
            Cart.user_id == user.id,
        )
        .options(selectinload(CartItem.cart))
    )
    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Cart item not found.",
        )

    _ensure_cart_is_active(item.cart)

    db.delete(item)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while deleting cart item.",
        ) from exc