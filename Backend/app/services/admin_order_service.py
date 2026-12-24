from datetime import datetime, timezone
from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from app.models import (
    AdminUser,
    Order,
    OrderItem,
    OrderStatus,
    OrderStatusHistory,
    Payment,
    Refund,
)
from app.schemas.admin_order import (
    AdminOrderCustomerSummary,
    AdminOrderDetailResponse,
    AdminOrderListResponse,
    AdminOrderPaymentResponse,
    AdminOrderRefundResponse,
    AdminOrderStatusUpdateRequest,
    AdminOrderSummaryResponse,
)
from app.schemas.order import (
    OrderAddressResponse,
    OrderStatusHistoryResponse,
)
from app.services.order_service import _build_order_item_response

_REQUEST_MANAGED_STATUSES = frozenset(
    {
        OrderStatus.CANCELLATION_REQUESTED,
        OrderStatus.RETURN_REQUESTED,
    }
)

_ALLOWED_ADMIN_STATUS_TRANSITIONS: dict[OrderStatus, frozenset[OrderStatus]] = {
    OrderStatus.PENDING: frozenset({OrderStatus.CONFIRMED}),
    OrderStatus.CONFIRMED: frozenset({OrderStatus.PROCESSING}),
    OrderStatus.PROCESSING: frozenset({OrderStatus.READY_FOR_DELIVERY}),
    OrderStatus.READY_FOR_DELIVERY: frozenset({OrderStatus.OUT_FOR_DELIVERY}),
    OrderStatus.OUT_FOR_DELIVERY: frozenset({OrderStatus.DELIVERED}),
    OrderStatus.DELIVERED: frozenset({OrderStatus.COMPLETED}),
    OrderStatus.RETURNED: frozenset({OrderStatus.COMPLETED}),
    OrderStatus.CANCELLATION_REQUESTED: frozenset(),
    OrderStatus.RETURN_REQUESTED: frozenset(),
    OrderStatus.CANCELLED: frozenset(),
    OrderStatus.COMPLETED: frozenset(),
}


def list_admin_orders(
    db: Session,
    *,
    order_status: OrderStatus | None = None,
    customer_id: str | None = None,
    offset: int = 0,
    limit: int = 10,
) -> AdminOrderListResponse:
    """Return a paginated, optionally filtered list of orders for administrators."""
    conditions = []
    if order_status is not None:
        conditions.append(Order.status == order_status)

    if customer_id is not None:
        normalized_customer_id = customer_id.strip()
        if normalized_customer_id:
            conditions.append(Order.user_id == normalized_customer_id)

    count_stmt = select(func.count(Order.id))
    if conditions:
        count_stmt = count_stmt.where(*conditions)

    total = int(db.scalar(count_stmt) or 0)
    if total == 0:
        return AdminOrderListResponse(items=[], total=0, offset=offset, limit=limit)

    stmt = (
        select(Order)
        .options(selectinload(Order.user))
        .order_by(Order.created_at.desc(), Order.id.desc())
        .offset(offset)
        .limit(limit)
    )
    if conditions:
        stmt = stmt.where(*conditions)

    orders = list(db.scalars(stmt).all())
    if not orders:
        return AdminOrderListResponse(items=[], total=total, offset=offset, limit=limit)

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
        AdminOrderSummaryResponse(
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
            updated_at=order.updated_at,
            item_count=item_counts.get(order.id, 0),
            customer=AdminOrderCustomerSummary.model_validate(order.user),
        )
        for order in orders
    ]

    return AdminOrderListResponse(
        items=summaries,
        total=total,
        offset=offset,
        limit=limit,
    )


def get_admin_order_detail(
    db: Session,
    *,
    order_id: str,
) -> AdminOrderDetailResponse:
    """Return full order details, customer summary, payments, refunds, and status history."""
    normalized_order_id = order_id.strip()
    if not normalized_order_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order not found.",
        )

    order = db.scalar(
        select(Order)
        .where(Order.id == normalized_order_id)
        .options(
            selectinload(Order.user),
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

    payments = list(
        db.scalars(
            select(Payment)
            .where(Payment.order_id == order.id)
            .order_by(Payment.created_at.asc(), Payment.id.asc())
        ).all()
    )
    refunds = list(
        db.scalars(
            select(Refund)
            .where(Refund.order_id == order.id)
            .order_by(Refund.created_at.asc(), Refund.id.asc())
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

    return AdminOrderDetailResponse(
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
        updated_at=order.updated_at,
        customer=AdminOrderCustomerSummary.model_validate(order.user),
        items=[_build_order_item_response(item) for item in sorted_items],
        address=(
            OrderAddressResponse.model_validate(order.address)
            if order.address is not None
            else None
        ),
        status_history=[
            OrderStatusHistoryResponse.model_validate(entry)
            for entry in sorted_history
        ],
        payments=[
            AdminOrderPaymentResponse.model_validate(payment)
            for payment in payments
        ],
        refunds=[AdminOrderRefundResponse.model_validate(refund) for refund in refunds],
    )


def update_admin_order_status(
    db: Session,
    *,
    admin: AdminUser,
    order_id: str,
    payload: AdminOrderStatusUpdateRequest,
) -> AdminOrderDetailResponse:
    """Validate and apply an authorized forward order status transition and record history."""
    normalized_order_id = order_id.strip()
    if not normalized_order_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order not found.",
        )

    try:
        order = db.scalar(
            select(Order)
            .where(Order.id == normalized_order_id)
            .with_for_update()
        )
        if order is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Order not found.",
            )

        current_status = order.status
        target_status = payload.status

        if current_status == target_status:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Order is already in the requested status.",
            )

        if current_status in _REQUEST_MANAGED_STATUSES:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "Orders with a pending customer request must be resolved "
                    "through the customer request review endpoint."
                ),
            )

        if target_status in _REQUEST_MANAGED_STATUSES:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "Cannot manually transition an order to a customer-request status."
                ),
            )

        if target_status == OrderStatus.CANCELLED:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "Direct cancellation via status update is not permitted; "
                    "cancellations must be processed through the customer request workflow."
                ),
            )

        allowed_targets = _ALLOWED_ADMIN_STATUS_TRANSITIONS.get(
            current_status,
            frozenset(),
        )
        if target_status not in allowed_targets:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Invalid order status transition from "
                    f"'{current_status.value}' to '{target_status.value}'."
                ),
            )

        order.status = target_status
        db.add(
            OrderStatusHistory(
                order_id=order.id,
                previous_status=current_status,
                new_status=target_status,
                note=payload.note
                or f"Order status updated to {target_status.value}.",
                changed_by_admin_id=admin.id,
                created_at=datetime.now(timezone.utc),
            )
        )

        db.commit()
    except HTTPException:
        db.rollback()
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while updating order status.",
        ) from exc

    return get_admin_order_detail(db, order_id=order.id)