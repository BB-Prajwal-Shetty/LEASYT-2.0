
from datetime import date, datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models.customer_request import (
    CustomerRequest,
    CustomerRequestStatus,
    CustomerRequestType,
)
from app.models.order import Order, OrderStatus
from app.models.order_item import OrderItem
from app.models.order_status_history import OrderStatusHistory
from app.schemas.customer_request import (
    CustomerRequestCreate,
    CustomerRequestReview,
)


def _get_customer_order(
    db: Session,
    order_id: str,
    user_id: str,
) -> Order:
    order = db.scalar(
        select(Order)
        .where(
            Order.id == order_id,
            Order.user_id == user_id,
        )
        .options(selectinload(Order.items))
        .with_for_update()
    )

    if order is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order not found.",
        )

    return order


def _get_customer_request(
    db: Session,
    request_id: str,
    user_id: str,
) -> CustomerRequest:
    customer_request = db.scalar(
        select(CustomerRequest).where(
            CustomerRequest.id == request_id,
            CustomerRequest.user_id == user_id,
        )
    )

    if customer_request is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Customer request not found.",
        )

    return customer_request


def _validate_extension(
    order: Order,
    extension_days: int,
    *,
    check_rental_period: bool = True,
) -> None:
    if order.status != OrderStatus.DELIVERED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Extensions are allowed only for delivered orders.",
        )

    if not order.items:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Order has no items to extend.",
        )

    today = date.today()

    for item in order.items:
        if check_rental_period and not (
            item.rental_start_date <= today <= item.rental_end_date
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Every order item must be within its rental period.",
            )

        if item.rental_duration_days + extension_days > 30:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=(
                    "The extension would exceed the maximum "
                    "rental duration of 30 days for an item."
                ),
            )


def submit_customer_request(
    db: Session,
    user,
    order_id: str,
    payload: CustomerRequestCreate,
) -> CustomerRequest:
    try:
        order = _get_customer_order(db, order_id, user.id)

        duplicate = db.scalar(
            select(CustomerRequest.id).where(
                CustomerRequest.order_id == order.id,
                CustomerRequest.user_id == user.id,
                CustomerRequest.request_type == payload.request_type,
                CustomerRequest.status == CustomerRequestStatus.PENDING,
            )
        )

        if duplicate is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A pending request of this type already exists.",
            )

        if payload.request_type == CustomerRequestType.CANCELLATION:
            if order.status not in (
                OrderStatus.PENDING,
                OrderStatus.CONFIRMED,
                OrderStatus.PROCESSING,
            ):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Cancellation is not allowed for this order status.",
                )

        elif payload.request_type == CustomerRequestType.RETURN:
            if order.status != OrderStatus.DELIVERED:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Return requests are allowed only for delivered orders.",
                )

        elif payload.request_type == CustomerRequestType.EXTENSION:
            _validate_extension(
                order,
                payload.requested_extension_days,
            )

        customer_request = CustomerRequest(
            user_id=user.id,
            order_id=order.id,
            request_type=payload.request_type,
            reason=payload.reason,
            requested_extension_days=payload.requested_extension_days,
            status=CustomerRequestStatus.PENDING,
        )

        db.add(customer_request)
        db.flush()

        if payload.request_type == CustomerRequestType.CANCELLATION:
            previous_status = order.status
            order.status = OrderStatus.CANCELLATION_REQUESTED

            db.add(
                OrderStatusHistory(
                    order_id=order.id,
                    previous_status=previous_status,
                    new_status=OrderStatus.CANCELLATION_REQUESTED,
                    note=(
                        f"Customer cancellation request "
                        f"{customer_request.id} submitted."
                    ),
                    changed_by_admin_id=None,
                )
            )

        elif payload.request_type == CustomerRequestType.RETURN:
            previous_status = order.status
            order.status = OrderStatus.RETURN_REQUESTED

            db.add(
                OrderStatusHistory(
                    order_id=order.id,
                    previous_status=previous_status,
                    new_status=OrderStatus.RETURN_REQUESTED,
                    note=(
                        f"Customer return request "
                        f"{customer_request.id} submitted."
                    ),
                    changed_by_admin_id=None,
                )
            )

        db.commit()
        db.refresh(customer_request)

        return customer_request

    except Exception:
        db.rollback()
        raise


def list_customer_requests(
    db: Session,
    user,
    offset: int = 0,
    limit: int = 10,
) -> dict:
    filters = [CustomerRequest.user_id == user.id]

    total = db.scalar(
        select(func.count())
        .select_from(CustomerRequest)
        .where(*filters)
    ) or 0

    items = db.scalars(
        select(CustomerRequest)
        .where(*filters)
        .order_by(
            CustomerRequest.created_at.desc(),
            CustomerRequest.id.desc(),
        )
        .offset(offset)
        .limit(limit)
    ).all()

    return {
        "items": items,
        "total": total,
        "offset": offset,
        "limit": limit,
    }


def get_customer_request_detail(
    db: Session,
    user,
    request_id: str,
) -> CustomerRequest:
    return _get_customer_request(db, request_id, user.id)


def list_admin_customer_requests(
    db: Session,
    request_status: CustomerRequestStatus | None = None,
    request_type: CustomerRequestType | None = None,
    offset: int = 0,
    limit: int = 10,
) -> dict:
    filters = []

    if request_status is not None:
        filters.append(CustomerRequest.status == request_status)

    if request_type is not None:
        filters.append(CustomerRequest.request_type == request_type)

    total = db.scalar(
        select(func.count())
        .select_from(CustomerRequest)
        .where(*filters)
    ) or 0

    items = db.scalars(
        select(CustomerRequest)
        .where(*filters)
        .order_by(
            CustomerRequest.created_at.desc(),
            CustomerRequest.id.desc(),
        )
        .offset(offset)
        .limit(limit)
    ).all()

    return {
        "items": items,
        "total": total,
        "offset": offset,
        "limit": limit,
    }


def review_customer_request(
    db: Session,
    admin,
    request_id: str,
    payload: CustomerRequestReview,
) -> CustomerRequest:
    try:
        customer_request = db.scalar(
            select(CustomerRequest)
            .where(CustomerRequest.id == request_id)
            .with_for_update()
        )

        if customer_request is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Customer request not found.",
            )

        if customer_request.status != CustomerRequestStatus.PENDING:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This request has already been reviewed.",
            )

        order = db.scalar(
            select(Order)
            .where(Order.id == customer_request.order_id)
            .options(selectinload(Order.items))
            .with_for_update()
        )

        if order is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Associated order not found.",
            )

        now = datetime.now(timezone.utc)
        approved = payload.decision == "approved"

        customer_request.status = (
            CustomerRequestStatus.APPROVED
            if approved
            else CustomerRequestStatus.REJECTED
        )
        customer_request.admin_response = payload.admin_response
        customer_request.reviewed_by_admin_id = admin.id
        customer_request.reviewed_at = now

        if customer_request.request_type == CustomerRequestType.CANCELLATION:
            expected_status = OrderStatus.CANCELLATION_REQUESTED
            history_note = (
                f"Customer cancellation request "
                f"{customer_request.id} submitted."
            )

            if order.status != expected_status:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Order status has changed since the request.",
                )

            if approved:
                order.status = OrderStatus.CANCELLED
                new_status = OrderStatus.CANCELLED
                note = (
                    f"Cancellation request {customer_request.id} approved."
                )
            else:
                new_status = None
                note = (
                    f"Cancellation request {customer_request.id} rejected."
                )

        elif customer_request.request_type == CustomerRequestType.RETURN:
            expected_status = OrderStatus.RETURN_REQUESTED
            history_note = (
                f"Customer return request "
                f"{customer_request.id} submitted."
            )

            if order.status != expected_status:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Order status has changed since the request.",
                )

            if approved:
                order.status = OrderStatus.RETURNED
                new_status = OrderStatus.RETURNED
                note = f"Return request {customer_request.id} approved."
            else:
                new_status = None
                note = f"Return request {customer_request.id} rejected."

        else:
            if approved:
                extension_days = customer_request.requested_extension_days

                if extension_days is None or not order.items:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="Invalid extension request.",
                    )

                _validate_extension(
                    order,
                    extension_days,
                    check_rental_period=False,
                )

                for item in order.items:
                    item.rental_duration_days += extension_days
                    item.rental_end_date += timedelta(days=extension_days)

        if customer_request.request_type in (
            CustomerRequestType.CANCELLATION,
            CustomerRequestType.RETURN,
        ):
            if approved:
                previous_status = (
                    OrderStatus.CANCELLATION_REQUESTED
                    if customer_request.request_type
                    == CustomerRequestType.CANCELLATION
                    else OrderStatus.RETURN_REQUESTED
                )
            else:
                submission_history = db.scalar(
                    select(OrderStatusHistory)
                    .where(
                        OrderStatusHistory.order_id == order.id,
                        OrderStatusHistory.new_status == expected_status,
                        OrderStatusHistory.note == history_note,
                    )
                    .with_for_update()
                )

                if (
                    submission_history is None
                    or submission_history.previous_status is None
                ):
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail=(
                            "Original order status could not be "
                            "determined safely."
                        ),
                    )

                previous_status = expected_status
                new_status = submission_history.previous_status
                order.status = new_status

            db.add(
                OrderStatusHistory(
                    order_id=order.id,
                    previous_status=previous_status,
                    new_status=new_status,
                    note=note,
                    changed_by_admin_id=admin.id,
                )
            )

        db.commit()
        db.refresh(customer_request)

        return customer_request

    except Exception:
        db.rollback()
        raise
