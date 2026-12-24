from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.models import Order, OrderItem, User
from app.schemas.address import AddressResponse
from app.schemas.admin_customer import (
    AdminCustomerDetailResponse,
    AdminCustomerListResponse,
    AdminCustomerSummaryResponse,
)
from app.schemas.order import OrderSummaryResponse
from app.services.product_service import _escape_like_term

_CUSTOMER_DETAIL_ORDERS_LIMIT = 10


def list_admin_customers(
    db: Session,
    *,
    search: str | None = None,
    is_active: bool | None = None,
    offset: int = 0,
    limit: int = 10,
) -> AdminCustomerListResponse:
    """Return a paginated, searchable list of customer accounts without secrets."""
    conditions = []

    if is_active is not None:
        conditions.append(User.is_active.is_(is_active))

    if search is not None:
        normalized_search = search.strip()
        if normalized_search:
            pattern = f"%{_escape_like_term(normalized_search)}%"
            conditions.append(
                or_(
                    User.full_name.ilike(pattern, escape="\\"),
                    User.email.ilike(pattern, escape="\\"),
                    User.phone.ilike(pattern, escape="\\"),
                )
            )

    count_stmt = select(func.count(User.id))
    if conditions:
        count_stmt = count_stmt.where(*conditions)

    total = int(db.scalar(count_stmt) or 0)
    if total == 0:
        return AdminCustomerListResponse(items=[], total=0, offset=offset, limit=limit)

    stmt = (
        select(User)
        .order_by(User.created_at.desc(), User.id.desc())
        .offset(offset)
        .limit(limit)
    )
    if conditions:
        stmt = stmt.where(*conditions)

    users = list(db.scalars(stmt).all())
    if not users:
        return AdminCustomerListResponse(
            items=[],
            total=total,
            offset=offset,
            limit=limit,
        )

    user_ids = [user.id for user in users]
    order_count_rows = db.execute(
        select(Order.user_id, func.count(Order.id))
        .where(Order.user_id.in_(user_ids))
        .group_by(Order.user_id)
    ).all()
    order_counts = {user_id: int(count) for user_id, count in order_count_rows}

    items = [
        AdminCustomerSummaryResponse(
            id=user.id,
            full_name=user.full_name,
            email=user.email,
            phone=user.phone,
            is_active=user.is_active,
            email_verified=user.email_verified,
            created_at=user.created_at,
            updated_at=user.updated_at,
            order_count=order_counts.get(user.id, 0),
        )
        for user in users
    ]

    return AdminCustomerListResponse(
        items=items,
        total=total,
        offset=offset,
        limit=limit,
    )


def get_admin_customer_detail(
    db: Session,
    *,
    customer_id: str,
) -> AdminCustomerDetailResponse:
    """Return customer profile, saved addresses, and bounded recent order summaries."""
    normalized_customer_id = customer_id.strip()
    if not normalized_customer_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Customer not found.",
        )

    user = db.scalar(
        select(User)
        .where(User.id == normalized_customer_id)
        .options(selectinload(User.addresses))
    )
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Customer not found.",
        )

    sorted_addresses = sorted(
        user.addresses,
        key=lambda addr: (not addr.is_default, addr.created_at, addr.id),
    )

    total_orders = int(
        db.scalar(select(func.count(Order.id)).where(Order.user_id == user.id)) or 0
    )

    orders = list(
        db.scalars(
            select(Order)
            .where(Order.user_id == user.id)
            .order_by(Order.created_at.desc(), Order.id.desc())
            .limit(_CUSTOMER_DETAIL_ORDERS_LIMIT)
        ).all()
    )

    item_counts: dict[str, int] = {}
    if orders:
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

    order_summaries = [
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

    return AdminCustomerDetailResponse(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        phone=user.phone,
        is_active=user.is_active,
        email_verified=user.email_verified,
        created_at=user.created_at,
        updated_at=user.updated_at,
        order_count=total_orders,
        addresses=[AddressResponse.model_validate(addr) for addr in sorted_addresses],
        orders=order_summaries,
    )
