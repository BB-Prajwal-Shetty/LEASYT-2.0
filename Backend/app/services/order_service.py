from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
import logging
import secrets

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, selectinload
from app.models import (
    Cart,
    CartItem,
    CartStatus,
    Coupon,
    DeliverySettings,
    DiscountType,
    Inventory,
    Order,
    OrderAddress,
    OrderItem,
    OrderStatus,
    OrderStatusHistory,
    Payment,
    PaymentStatus,
    Product,
    RentalSettings,
    User,
    UserAddress,
)
from app.services.admin_notification_service import create_new_order_notifications
from app.services.reservation_service import (
    DuplicateReservationError,
    InsufficientAvailabilityError,
    ReservationError,
    ReservationNotFoundError,
    ReservationValidationError,
    create_reservation,
    get_current_rental_date,
)
from app.services.serviceability_service import resolve_warehouse_by_postal_code
from app.schemas.order import (
    OrderAddressResponse,
    OrderCreateRequest,
    OrderCreateResponse,
    OrderDetailResponse,
    OrderItemResponse,
    OrderListResponse,
    OrderPaymentResponse,
    OrderStatusHistoryResponse,
    OrderSummaryResponse,
)

_MONEY_QUANTUM = Decimal("0.01")
_MAX_ORDER_REFERENCE_ATTEMPTS = 5


def _quantize_money(amount: Decimal) -> Decimal:
    return amount.quantize(_MONEY_QUANTUM, rounding=ROUND_HALF_UP)


def _to_utc_datetime(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _get_attr(obj: object, *names: str):
    for name in names:
        if hasattr(obj, name):
            return getattr(obj, name)
    raise AttributeError(f"{type(obj).__name__} has none of {names}")


def _generate_unique_order_reference(db: Session) -> str:
    date_part = datetime.now(timezone.utc).strftime("%Y%m%d")
    for _ in range(_MAX_ORDER_REFERENCE_ATTEMPTS):
        candidate = f"ORD-{date_part}-{secrets.token_hex(4).upper()}"
        exists = db.scalar(select(Order.id).where(Order.order_reference == candidate))
        if exists is None:
            return candidate
    raise HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="Unable to generate a unique order reference. Please try again.",
    )


def _validate_and_calculate_coupon(
    db: Session,
    *,
    user_id: str,
    coupon_code: str,
    rental_subtotal: Decimal,
) -> tuple[Coupon, Decimal]:
    normalized_code = coupon_code.strip().upper()
    if not normalized_code:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Coupon code must not be empty.",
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
    if coupon.expires_at is not None and now_utc > _to_utc_datetime(coupon.expires_at):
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
        user_used = db.scalar(base_usage_stmt.where(Order.user_id == user_id)) or 0
        if user_used >= coupon.per_customer_limit:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="You have reached the usage limit for this coupon.",
            )

    discount_value = _quantize_money(Decimal(coupon.discount_value))
    if coupon.discount_type == DiscountType.PERCENTAGE:
        discount_amount = _quantize_money(
            (rental_subtotal * discount_value) / Decimal("100")
        )
    else:
        discount_amount = discount_value

    if coupon.max_discount_amount is not None:
        max_cap = _quantize_money(Decimal(coupon.max_discount_amount))
        discount_amount = min(discount_amount, max_cap)

    discount_amount = _quantize_money(
        max(Decimal("0.00"), min(discount_amount, rental_subtotal))
    )
    return coupon, discount_amount


def _build_order_item_response(order_item: OrderItem) -> OrderItemResponse:
    daily_price = _quantize_money(Decimal(order_item.daily_rental_price_snapshot))
    unit_deposit = _quantize_money(Decimal(order_item.security_deposit_snapshot))
    line_rental_subtotal = _quantize_money(
        daily_price * order_item.rental_duration_days * order_item.quantity
    )
    line_deposit_total = _quantize_money(unit_deposit * order_item.quantity)
    line_estimated_total = _quantize_money(line_rental_subtotal + line_deposit_total)

    return OrderItemResponse(
        id=order_item.id,
        product_id=order_item.product_id,
        product_name=order_item.product_name_snapshot,
        product_sku=order_item.product_sku_snapshot,
        category_name=order_item.category_name_snapshot,
        daily_rental_price=order_item.daily_rental_price_snapshot,
        security_deposit=order_item.security_deposit_snapshot,
        rental_start_date=order_item.rental_start_date,
        rental_duration_days=order_item.rental_duration_days,
        rental_end_date=order_item.rental_end_date,
        quantity=order_item.quantity,
        rental_subtotal=line_rental_subtotal,
        security_deposit_total=line_deposit_total,
        estimated_total=line_estimated_total,
    )


def create_order(
    db: Session,
    *,
    user: User,
    request: OrderCreateRequest,
) -> OrderCreateResponse:
    """Validate cart, address, settings, and coupon, then atomically create an order."""
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Inactive customer account.",
        )

    cart = db.scalar(
        select(Cart)
        .where(
            Cart.user_id == user.id,
            Cart.status == CartStatus.ACTIVE,
        )
        .options(
            selectinload(Cart.items)
            .selectinload(CartItem.product)
            .selectinload(Product.category)
        )
        .with_for_update()
    )
    if cart is None or not cart.items:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Cannot place an order with an empty cart.",
        )

    address = db.scalar(
        select(UserAddress).where(
            UserAddress.id == request.address_id,
            UserAddress.user_id == user.id,
        )
    )
    if address is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Delivery address not found.",
        )

    rental_settings = db.scalar(select(RentalSettings))
    delivery_settings = db.scalar(select(DeliverySettings))
    if rental_settings is None or delivery_settings is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Rental or delivery settings are not configured.",
        )
    warehouse = resolve_warehouse_by_postal_code(
        db,
        address.postal_code,
    )
    if warehouse is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Delivery is not currently available for this postal code.",
        )

    min_rental_days = int(
        _get_attr(rental_settings, "min_rental_duration_days", "min_rental_days")
    )
    max_rental_days = int(
        _get_attr(rental_settings, "max_rental_duration_days", "max_rental_days")
    )

    today = get_current_rental_date()
    sorted_cart_items = sorted(
        cart.items,
        key=lambda item: (
            item.rental_start_date,
            item.product.name if item.product is not None else "",
            item.id,
        ),
    )

    prepared_lines: list[dict[str, object]] = []
    rental_subtotal = Decimal("0.00")
    security_deposit = Decimal("0.00")

    for cart_item in sorted_cart_items:
        product = cart_item.product
        category = product.category if product is not None else None
        if (
            product is None
            or not product.is_active
            or category is None
            or not category.is_active
        ):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="One or more products in your cart are no longer available.",
            )

        if cart_item.rental_start_date < today:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Rental start date cannot be in the past.",
            )

        if cart_item.quantity < 1 or cart_item.quantity > 10:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Cart item quantity must be between 1 and 10.",
            )

        if cart_item.rental_duration_days < 1 or cart_item.rental_duration_days > 30:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Rental duration must be between 1 and 30 days.",
            )

        if (
            cart_item.rental_duration_days < min_rental_days
            or cart_item.rental_duration_days > max_rental_days
        ):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=(
                    f"Rental duration must be between {min_rental_days} "
                    f"and {max_rental_days} days."
                ),
            )

        daily_price = _quantize_money(Decimal(product.daily_rental_price))
        unit_deposit = _quantize_money(Decimal(product.security_deposit))
        line_rental_subtotal = _quantize_money(
            daily_price * cart_item.rental_duration_days * cart_item.quantity
        )
        line_deposit_total = _quantize_money(unit_deposit * cart_item.quantity)
        line_estimated_total = _quantize_money(
            line_rental_subtotal + line_deposit_total
        )
        rental_end_date = cart_item.rental_start_date + timedelta(
            days=cart_item.rental_duration_days - 1
        )

        rental_subtotal += line_rental_subtotal
        security_deposit += line_deposit_total

        prepared_lines.append(
            {
                "product": product,
                "category": category,
                "daily_price": daily_price,
                "unit_deposit": unit_deposit,
                "rental_start_date": cart_item.rental_start_date,
                "rental_duration_days": cart_item.rental_duration_days,
                "rental_end_date": rental_end_date,
                "quantity": cart_item.quantity,
                "line_rental_subtotal": line_rental_subtotal,
                "line_deposit_total": line_deposit_total,
                "line_estimated_total": line_estimated_total,
            }
        )

    rental_subtotal = _quantize_money(rental_subtotal)
    security_deposit = _quantize_money(security_deposit)

    distinct_product_ids = sorted({line["product"].id for line in prepared_lines})
    active_product_name = ""

    try:
        locked_inventories = list(
            db.scalars(
                select(Inventory)
                .where(
                    Inventory.warehouse_id == warehouse.id,
                    Inventory.product_id.in_(distinct_product_ids),
                )
                .order_by(Inventory.id.asc())
                .with_for_update()
            ).all()
        )
        inventories_by_product_id = {
            inventory.product_id: inventory for inventory in locked_inventories
        }

        for line in prepared_lines:
            product = line["product"]
            if product.id not in inventories_by_product_id:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"Insufficient stock available for {product.name}.",
                )

        coupon: Coupon | None = None
        discount_amount = Decimal("0.00")
        if request.coupon_code is not None:
            coupon, discount_amount = _validate_and_calculate_coupon(
                db,
                user_id=user.id,
                coupon_code=request.coupon_code,
                rental_subtotal=rental_subtotal,
            )

        discounted_rental_subtotal = _quantize_money(rental_subtotal - discount_amount)
        free_delivery_threshold = _quantize_money(
            Decimal(_get_attr(delivery_settings, "free_delivery_threshold"))
        )
        configured_delivery_fee = _quantize_money(
            Decimal(_get_attr(delivery_settings, "delivery_fee", "standard_delivery_fee"))
        )

        if (
            free_delivery_threshold <= Decimal("0.00")
            or discounted_rental_subtotal >= free_delivery_threshold
        ):
            delivery_fee = Decimal("0.00")
        else:
            delivery_fee = configured_delivery_fee

        estimated_total = _quantize_money(
            rental_subtotal - discount_amount + delivery_fee + security_deposit
        )

        order_reference = _generate_unique_order_reference(db)

        order = Order(
            order_reference=order_reference,
            user_id=user.id,
            status=OrderStatus.PENDING,
            payment_method=request.payment_method,
            rental_subtotal=rental_subtotal,
            discount_amount=discount_amount,
            delivery_fee=delivery_fee,
            security_deposit=security_deposit,
            estimated_total=estimated_total,
            coupon_id=coupon.id if coupon is not None else None,
            coupon_code_snapshot=coupon.code if coupon is not None else None,
        )
        db.add(order)
        db.flush()

        order_items_with_totals: list[
            tuple[OrderItem, Inventory, Decimal, Decimal, Decimal]
        ] = []
        for line in prepared_lines:
            product = line["product"]
            category = line["category"]
            inventory = inventories_by_product_id[product.id]
            order_item = OrderItem(
                order_id=order.id,
                product_id=product.id,
                product_name_snapshot=product.name,
                product_sku_snapshot=product.sku,
                category_name_snapshot=category.name,
                daily_rental_price_snapshot=line["daily_price"],
                security_deposit_snapshot=line["unit_deposit"],
                rental_start_date=line["rental_start_date"],
                rental_duration_days=line["rental_duration_days"],
                rental_end_date=line["rental_end_date"],
                quantity=line["quantity"],
            )
            db.add(order_item)
            order_items_with_totals.append(
                (
                    order_item,
                    inventory,
                    line["line_rental_subtotal"],
                    line["line_deposit_total"],
                    line["line_estimated_total"],
                )
            )

        db.flush()

        for order_item, inventory, _, _, _ in order_items_with_totals:
            active_product_name = order_item.product_name_snapshot
            create_reservation(
                db,
                inventory_id=inventory.id,
                order_item_id=order_item.id,
                quantity=order_item.quantity,
                rental_start_date=order_item.rental_start_date,
                rental_end_date=order_item.rental_end_date,
                lock_for_update=True,
            )

        order_address = OrderAddress(
            order_id=order.id,
            recipient_name=address.full_name,
            phone=address.phone,
            address_line_1=address.address_line_1,
            address_line_2=address.address_line_2,
            locality=address.locality,
            landmark=address.landmark,
            postal_code=address.postal_code,
            city=address.city,
            state=address.state,
        )
        db.add(order_address)

        status_history = OrderStatusHistory(
            order_id=order.id,
            previous_status=None,
            new_status=OrderStatus.PENDING,
            note="Order placed by customer.",
            changed_by_admin_id=None,
        )
        db.add(status_history)

        payment: Payment | None = None
        if estimated_total > Decimal("0.00"):
            payment = Payment(
                order_id=order.id,
                payment_method=request.payment_method,
                status=PaymentStatus.INITIATED,
                amount=estimated_total,
                currency="INR",
            )
            db.add(payment)

        cart.status = CartStatus.CONVERTED
        create_new_order_notifications(db, order=order)

        db.commit()
    except HTTPException:
        db.rollback()
        raise
    except InsufficientAvailabilityError as exc:
        db.rollback()
        detail = (
            f"Insufficient stock available for {active_product_name}."
            if active_product_name
            else "Insufficient stock available for one or more items."
        )
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=detail,
        ) from exc
    except ReservationValidationError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except ReservationNotFoundError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except DuplicateReservationError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except ReservationError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Unable to reserve inventory for this order.",
        ) from exc
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Order could not be placed due to a data conflict.",
        ) from exc
    except SQLAlchemyError as exc:
        logging.getLogger(__name__).exception(
            "Database error while creating order (exception_type=%s)",
            type(exc).__name__,
        )
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while creating order.",
        ) from exc
    except Exception:
        db.rollback()
        raise

    db.refresh(order)
    db.refresh(order_address)
    for order_item, _, _, _, _ in order_items_with_totals:
        db.refresh(order_item)
    if payment is not None:
        db.refresh(payment)

    item_responses = [
        OrderItemResponse(
            id=order_item.id,
            product_id=order_item.product_id,
            product_name=order_item.product_name_snapshot,
            product_sku=order_item.product_sku_snapshot,
            category_name=order_item.category_name_snapshot,
            daily_rental_price=order_item.daily_rental_price_snapshot,
            security_deposit=order_item.security_deposit_snapshot,
            rental_start_date=order_item.rental_start_date,
            rental_duration_days=order_item.rental_duration_days,
            rental_end_date=order_item.rental_end_date,
            quantity=order_item.quantity,
            rental_subtotal=line_rental_subtotal,
            security_deposit_total=line_deposit_total,
            estimated_total=line_estimated_total,
        )
        for order_item, _, line_rental_subtotal, line_deposit_total, line_estimated_total in order_items_with_totals
    ]

    return OrderCreateResponse(
        id=order.id,
        order_reference=order.order_reference,
        status=order.status,
        payment_method=order.payment_method,
        rental_subtotal=order.rental_subtotal,
        discount_amount=order.discount_amount,
        delivery_fee=order.delivery_fee,
        security_deposit=order.security_deposit,
        estimated_total=order.estimated_total,
        coupon_code_snapshot=order.coupon_code_snapshot,
        items=item_responses,
        address=OrderAddressResponse.model_validate(order_address),
        payment_status=payment.status if payment is not None else None,
        created_at=order.created_at,
    )


def list_customer_orders(
    db: Session,
    *,
    user: User,
    offset: int = 0,
    limit: int = 10,
) -> OrderListResponse:
    """Return paginated order summaries belonging to the authenticated customer."""
    total = (
        db.scalar(select(func.count(Order.id)).where(Order.user_id == user.id)) or 0
    )
    if total == 0:
        return OrderListResponse(items=[], total=0, offset=offset, limit=limit)

    orders = list(
        db.scalars(
            select(Order)
            .where(Order.user_id == user.id)
            .order_by(Order.created_at.desc(), Order.id.desc())
            .offset(offset)
            .limit(limit)
        ).all()
    )
    if not orders:
        return OrderListResponse(items=[], total=total, offset=offset, limit=limit)

    order_ids = [order.id for order in orders]
    count_rows = db.execute(
        select(
            OrderItem.order_id,
            func.coalesce(func.sum(OrderItem.quantity), 0),
        )
        .where(OrderItem.order_id.in_(order_ids))
        .group_by(OrderItem.order_id)
    ).all()
    item_counts = {order_id: int(count) for order_id, count in count_rows}

    summaries = [
        OrderSummaryResponse(
            id=order.id,
            order_reference=order.order_reference,
            status=order.status,
            payment_method=order.payment_method,
            rental_subtotal=order.rental_subtotal,
            discount_amount=order.discount_amount,
            delivery_fee=order.delivery_fee,
            security_deposit=order.security_deposit,
            estimated_total=order.estimated_total,
            coupon_code_snapshot=order.coupon_code_snapshot,
            created_at=order.created_at,
            item_count=item_counts.get(order.id, 0),
        )
        for order in orders
    ]

    return OrderListResponse(
        items=summaries,
        total=total,
        offset=offset,
        limit=limit,
    )


def get_customer_order_detail(
    db: Session,
    *,
    user: User,
    order_id: str,
) -> OrderDetailResponse:
    """Return full order snapshot details for one order owned by the customer."""
    order = db.scalar(
        select(Order)
        .where(
            Order.id == order_id,
            Order.user_id == user.id,
        )
        .options(
            selectinload(Order.items),
            selectinload(Order.address),
            selectinload(Order.status_history),
        )
    )
    if order is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order not found.",
        )

    if order.address is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order address snapshot not found.",
        )

    payments = list(
        db.scalars(
            select(Payment)
            .where(Payment.order_id == order.id)
            .order_by(Payment.created_at.asc(), Payment.id.asc())
        ).all()
    )

    sorted_items = sorted(
        order.items,
        key=lambda item: (item.rental_start_date, item.product_name_snapshot, item.id),
    )
    sorted_history = sorted(
        order.status_history,
        key=lambda entry: (entry.created_at, entry.id),
    )

    return OrderDetailResponse(
        id=order.id,
        order_reference=order.order_reference,
        status=order.status,
        payment_method=order.payment_method,
        rental_subtotal=order.rental_subtotal,
        discount_amount=order.discount_amount,
        delivery_fee=order.delivery_fee,
        security_deposit=order.security_deposit,
        estimated_total=order.estimated_total,
        coupon_code_snapshot=order.coupon_code_snapshot,
        created_at=order.created_at,
        items=[_build_order_item_response(item) for item in sorted_items],
        address=OrderAddressResponse.model_validate(order.address),
        status_history=[
            OrderStatusHistoryResponse.model_validate(entry)
            for entry in sorted_history
        ],
        payments=[OrderPaymentResponse.model_validate(payment) for payment in payments],
    )