from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP

from fastapi import HTTPException, status
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.models import (
    Inventory,
    Order,
    OrderItem,
    OrderStatus,
    Payment,
    PaymentStatus,
    Product,
    Refund,
    RefundStatus,
    User,
)
from app.schemas.admin_dashboard import (
    AdminDashboardDailyTrendResponse,
    AdminDashboardInventoryAnalyticsResponse,
    AdminDashboardOrderAnalyticsResponse,
    AdminDashboardOverviewResponse,
    AdminDashboardResponse,
    AdminDashboardRevenueAnalyticsResponse,
    AdminDashboardTopProductResponse,
)

_MONEY_QUANTUM = Decimal("0.01")
_DEFAULT_LOOKBACK_DAYS = 7
_MAX_DATE_RANGE_DAYS = 366
_TOP_PRODUCTS_LIMIT = 5
_REPORTING_CURRENCY = "INR"
_QUALIFYING_RENTAL_STATUSES = (
    OrderStatus.DELIVERED,
    OrderStatus.RETURNED,
    OrderStatus.COMPLETED,
)


def _quantize_money(amount: Decimal) -> Decimal:
    return amount.quantize(_MONEY_QUANTUM, rounding=ROUND_HALF_UP)


def _to_utc_date(value: datetime) -> date:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc).date()
    return value.astimezone(timezone.utc).date()


def _resolve_date_range(
    start_date: date | None,
    end_date: date | None,
) -> tuple[date, date, datetime, datetime]:
    if start_date is None and end_date is None:
        resolved_end = datetime.now(timezone.utc).date()
        resolved_start = resolved_end - timedelta(days=_DEFAULT_LOOKBACK_DAYS - 1)
    elif start_date is not None and end_date is None:
        resolved_start = start_date
        resolved_end = start_date
    elif start_date is None and end_date is not None:
        resolved_start = end_date
        resolved_end = end_date
    else:
        assert start_date is not None and end_date is not None
        resolved_start = start_date
        resolved_end = end_date

    if resolved_start > resolved_end:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="start_date cannot be later than end_date.",
        )
    inclusive_days = (resolved_end - resolved_start).days + 1
    if inclusive_days > _MAX_DATE_RANGE_DAYS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Date range cannot exceed {_MAX_DATE_RANGE_DAYS} days.",
        )

    range_start_dt = datetime.combine(resolved_start, time.min, tzinfo=timezone.utc)
    range_end_exclusive_dt = datetime.combine(
        resolved_end + timedelta(days=1),
        time.min,
        tzinfo=timezone.utc,
    )
    return resolved_start, resolved_end, range_start_dt, range_end_exclusive_dt


def get_admin_dashboard(
    db: Session,
    *,
    start_date: date | None = None,
    end_date: date | None = None,
) -> AdminDashboardResponse:
    """Compute read-only dashboard analytics for the resolved UTC date window."""
    (
        resolved_start,
        resolved_end,
        range_start_dt,
        range_end_exclusive_dt,
    ) = _resolve_date_range(start_date, end_date)

    # A. Overview: current customer & product totals + range-filtered order count
    total_customers = int(db.scalar(select(func.count(User.id))) or 0)

    product_counts_row = db.execute(
        select(
            func.count(Product.id),
            func.coalesce(
                func.sum(case((Product.is_active.is_(True), 1), else_=0)),
                0,
            ),
            func.coalesce(
                func.sum(case((Product.is_active.is_(False), 1), else_=0)),
                0,
            ),
        )
    ).one()
    total_products = int(product_counts_row[0] or 0)
    active_products = int(product_counts_row[1] or 0)
    inactive_products = int(product_counts_row[2] or 0)

    # B. Order analytics: counts per OrderStatus within the date range
    status_counts: dict[OrderStatus, int] = {
        order_status: 0 for order_status in OrderStatus
    }
    status_rows = db.execute(
        select(Order.status, func.count(Order.id))
        .where(
            Order.created_at >= range_start_dt,
            Order.created_at < range_end_exclusive_dt,
        )
        .group_by(Order.status)
    ).all()
    total_orders = 0
    for order_status, count in status_rows:
        count_int = int(count or 0)
        status_counts[order_status] = count_int
        total_orders += count_int

    # C. Revenue analytics: successful INR payments & completed refunds in range
    gross_raw = db.scalar(
        select(func.coalesce(func.sum(Payment.amount), Decimal("0.00"))).where(
            Payment.status == PaymentStatus.SUCCEEDED,
            Payment.currency == _REPORTING_CURRENCY,
            Payment.updated_at >= range_start_dt,
            Payment.updated_at < range_end_exclusive_dt,
        )
    )
    gross_successful_payments = _quantize_money(
        Decimal(gross_raw) if gross_raw is not None else Decimal("0.00")
    )

    refunds_raw = db.scalar(
        select(func.coalesce(func.sum(Refund.amount), Decimal("0.00")))
        .join(Payment, Refund.payment_id == Payment.id)
        .where(
            Refund.status == RefundStatus.COMPLETED,
            Payment.currency == _REPORTING_CURRENCY,
            Refund.updated_at >= range_start_dt,
            Refund.updated_at < range_end_exclusive_dt,
        )
    )
    completed_refunds = _quantize_money(
        Decimal(refunds_raw) if refunds_raw is not None else Decimal("0.00")
    )
    net_revenue = _quantize_money(gross_successful_payments - completed_refunds)

    # D. Product analytics: top 5 most-rented products for qualifying orders
    resolved_product_name = func.coalesce(
        Product.name,
        OrderItem.product_name_snapshot,
    )
    summed_quantity = func.coalesce(func.sum(OrderItem.quantity), 0)

    top_product_rows = db.execute(
        select(
            OrderItem.product_id,
            resolved_product_name.label("product_name"),
            summed_quantity.label("total_quantity_rented"),
        )
        .join(Order, OrderItem.order_id == Order.id)
        .outerjoin(Product, OrderItem.product_id == Product.id)
        .where(
            Order.status.in_(_QUALIFYING_RENTAL_STATUSES),
            Order.created_at >= range_start_dt,
            Order.created_at < range_end_exclusive_dt,
        )
        .group_by(OrderItem.product_id, resolved_product_name)
        .order_by(
            summed_quantity.desc(),
            resolved_product_name.asc(),
            OrderItem.product_id.asc(),
        )
        .limit(_TOP_PRODUCTS_LIMIT)
    ).all()

    top_rented_products = [
        AdminDashboardTopProductResponse(
            product_id=row.product_id,
            product_name=row.product_name,
            total_quantity_rented=int(row.total_quantity_rented or 0),
        )
        for row in top_product_rows
    ]

    # E. Inventory analytics: aggregate all warehouse inventory rows
    inv_row = db.execute(
        select(
            func.coalesce(func.sum(Inventory.total_quantity), 0),
            func.coalesce(func.sum(Inventory.reserved_quantity), 0),
        )
    ).one()
    inv_total = int(inv_row[0] or 0)
    inv_reserved = int(inv_row[1] or 0)
    inv_available = inv_total - inv_reserved

    # F. Daily trends: database-agnostic UTC date bucketing over range columns
    daily_order_counts: dict[date, int] = defaultdict(int)
    order_timestamps = db.scalars(
        select(Order.created_at).where(
            Order.created_at >= range_start_dt,
            Order.created_at < range_end_exclusive_dt,
        )
    ).all()
    for created_at in order_timestamps:
        daily_order_counts[_to_utc_date(created_at)] += 1

    daily_payment_totals: dict[date, Decimal] = defaultdict(lambda: Decimal("0.00"))
    payment_rows = db.execute(
        select(Payment.updated_at, Payment.amount).where(
            Payment.status == PaymentStatus.SUCCEEDED,
            Payment.currency == _REPORTING_CURRENCY,
            Payment.updated_at >= range_start_dt,
            Payment.updated_at < range_end_exclusive_dt,
        )
    ).all()
    for updated_at, amount in payment_rows:
        day = _to_utc_date(updated_at)
        daily_payment_totals[day] += Decimal(amount)

    daily_trends: list[AdminDashboardDailyTrendResponse] = []
    cursor_day = resolved_start
    while cursor_day <= resolved_end:
        daily_trends.append(
            AdminDashboardDailyTrendResponse(
                date=cursor_day,
                order_count=daily_order_counts.get(cursor_day, 0),
                successful_payment_total=_quantize_money(
                    daily_payment_totals.get(cursor_day, Decimal("0.00"))
                ),
            )
        )
        cursor_day += timedelta(days=1)

    return AdminDashboardResponse(
        start_date=resolved_start,
        end_date=resolved_end,
        overview=AdminDashboardOverviewResponse(
            total_customers=total_customers,
            total_products=total_products,
            active_products=active_products,
            inactive_products=inactive_products,
            total_orders=total_orders,
        ),
        order_analytics=AdminDashboardOrderAnalyticsResponse(
            counts_by_status=status_counts,
        ),
        revenue_analytics=AdminDashboardRevenueAnalyticsResponse(
            gross_successful_payments=gross_successful_payments,
            completed_refunds=completed_refunds,
            net_revenue=net_revenue,
        ),
        top_rented_products=top_rented_products,
        inventory_analytics=AdminDashboardInventoryAnalyticsResponse(
            total_quantity=inv_total,
            reserved_quantity=inv_reserved,
            available_quantity=inv_available,
        ),
        daily_trends=daily_trends,
    )