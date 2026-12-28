from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Iterable, Optional, Sequence

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.models.category import Category
from app.models.inventory import Inventory
from app.models.order import Order, OrderStatus
from app.models.order_item import OrderItem
from app.models.product import Product
from app.models.warehouse import Warehouse
from app.schemas.forecasting import ForecastInterval, HistoricalDemandPoint
from app.services.ml.similarity_engine import is_valid_product_id


class ForecastError(Exception):
    """Base exception for demand forecasting operations."""


class ForecastValidationError(ForecastError, ValueError):
    """Raised when forecasting inputs or demand observations are invalid."""


class ForecastTargetNotFoundError(ForecastError):
    """Raised when a requested product or category does not exist."""


# Valid rental demand includes confirmed/in-progress/completed orders and excludes
# unconfirmed PENDING checkouts, CANCELLATION_REQUESTED, and CANCELLED orders.
DEFAULT_VALID_DEMAND_STATUSES: frozenset[OrderStatus] = frozenset(
    {
        OrderStatus.CONFIRMED,
        OrderStatus.PROCESSING,
        OrderStatus.READY_FOR_DELIVERY,
        OrderStatus.OUT_FOR_DELIVERY,
        OrderStatus.DELIVERED,
        OrderStatus.RETURN_REQUESTED,
        OrderStatus.RETURNED,
        OrderStatus.COMPLETED,
    }
)


@dataclass(frozen=True)
class DemandObservation:
    """Validated rental line-item observation used to build continuous demand series."""

    order_item_id: str
    order_id: str
    rental_start_date: date
    quantity: int

    def __post_init__(self) -> None:
        if not isinstance(self.order_item_id, str) or not self.order_item_id.strip():
            raise ForecastValidationError("order_item_id must be a non-empty string.")
        if not isinstance(self.order_id, str) or not self.order_id.strip():
            raise ForecastValidationError("order_id must be a non-empty string.")
        if isinstance(self.rental_start_date, datetime) or not isinstance(
            self.rental_start_date, date
        ):
            raise ForecastValidationError("rental_start_date must be a date instance.")
        if (
            isinstance(self.quantity, bool)
            or not isinstance(self.quantity, int)
            or self.quantity <= 0
        ):
            raise ForecastValidationError("quantity must be a positive integer.")


def get_default_as_of_date() -> date:
    """Return the current UTC date used as the anti-leakage cutoff when none is supplied."""
    return datetime.now(timezone.utc).date()


def validate_as_of_date(as_of_date: Optional[date]) -> date:
    """Validate and resolve the historical cutoff date."""
    if as_of_date is None:
        return get_default_as_of_date()
    if isinstance(as_of_date, datetime) or not isinstance(as_of_date, date):
        raise ForecastValidationError("as_of_date must be a date instance or None.")
    if as_of_date > get_default_as_of_date():
        raise ForecastValidationError("as_of_date cannot be in the future.")
    return as_of_date


def validate_valid_statuses(
    valid_statuses: Optional[Iterable[OrderStatus]],
) -> tuple[OrderStatus, ...]:
    """Validate and deterministically order qualifying order statuses."""
    if valid_statuses is None:
        resolved = DEFAULT_VALID_DEMAND_STATUSES
    else:
        if isinstance(valid_statuses, (str, bytes)):
            raise ForecastValidationError("valid_statuses must be an iterable of OrderStatus.")
        collected: set[OrderStatus] = set()
        for item in valid_statuses:
            if not isinstance(item, OrderStatus):
                raise ForecastValidationError("Each status in valid_statuses must be an OrderStatus.")
            collected.add(item)
        if not collected:
            raise ForecastValidationError("valid_statuses cannot be empty.")
        resolved = frozenset(collected)

    return tuple(sorted(resolved, key=lambda member: member.value))


def resolve_history_window(
    *,
    as_of_date: date,
    interval: ForecastInterval,
    lookback_periods: int,
) -> tuple[date, date]:
    """Resolve inclusive (history_start, history_end) dates aligned to the interval."""
    as_of_date = validate_as_of_date(as_of_date)
    if isinstance(lookback_periods, bool) or not isinstance(lookback_periods, int) or lookback_periods < 1:
        raise ForecastValidationError("lookback_periods must be a positive integer.")
    if not isinstance(interval, ForecastInterval):
        raise ForecastValidationError("interval must be a valid ForecastInterval.")

    days_per_period = 1 if interval == ForecastInterval.DAILY else 7
    total_days = lookback_periods * days_per_period
    history_start = as_of_date - timedelta(days=total_days - 1)
    return history_start, as_of_date


def build_continuous_demand_series(
    observations: Sequence[DemandObservation],
    *,
    history_start: date,
    history_end: date,
    interval: ForecastInterval,
) -> list[HistoricalDemandPoint]:
    """Aggregate deduplicated observations into gap-free zero-filled daily or weekly buckets."""
    if isinstance(history_start, datetime) or not isinstance(history_start, date):
        raise ForecastValidationError("history_start must be a date instance.")
    if isinstance(history_end, datetime) or not isinstance(history_end, date):
        raise ForecastValidationError("history_end must be a date instance.")
    if history_start > history_end:
        raise ForecastValidationError("history_start cannot be later than history_end.")
    if not isinstance(interval, ForecastInterval):
        raise ForecastValidationError("interval must be a valid ForecastInterval.")

    bucket_days = 1 if interval == ForecastInterval.DAILY else 7
    span_days = (history_end - history_start).days + 1
    if interval == ForecastInterval.WEEKLY and span_days % 7 != 0:
        raise ForecastValidationError(
            "Weekly history window length must be an exact multiple of 7 days."
        )

    bucket_count = span_days // bucket_days
    units_by_bucket: list[int] = [0] * bucket_count
    orders_by_bucket: list[set[str]] = [set() for _ in range(bucket_count)]

    seen_order_item_ids: set[str] = set()
    for obs in observations:
        if not isinstance(obs, DemandObservation):
            raise ForecastValidationError("Each observation must be a DemandObservation instance.")
        if obs.order_item_id in seen_order_item_ids:
            continue
        seen_order_item_ids.add(obs.order_item_id)

        # Prevent data leakage from future-dated rentals and ignore out-of-window rows.
        if obs.rental_start_date < history_start or obs.rental_start_date > history_end:
            continue

        bucket_idx = (obs.rental_start_date - history_start).days // bucket_days
        units_by_bucket[bucket_idx] += obs.quantity
        orders_by_bucket[bucket_idx].add(obs.order_id)

    series: list[HistoricalDemandPoint] = []
    for idx in range(bucket_count):
        bucket_start = history_start + timedelta(days=idx * bucket_days)
        bucket_end = bucket_start + timedelta(days=bucket_days - 1)
        series.append(
            HistoricalDemandPoint(
                period_start=bucket_start,
                period_end=bucket_end,
                units_demanded=units_by_bucket[idx],
                order_count=len(orders_by_bucket[idx]),
            )
        )
    return series


def _rows_to_observations(rows: Sequence[tuple[str, str, date, int]]) -> list[DemandObservation]:
    observations: list[DemandObservation] = []
    for order_item_id, order_id, rental_start_date, quantity in rows:
        observations.append(
            DemandObservation(
                order_item_id=order_item_id,
                order_id=order_id,
                rental_start_date=rental_start_date,
                quantity=int(quantity),
            )
        )
    return observations


def aggregate_product_demand_history(
    db: Session,
    product_id: str,
    *,
    as_of_date: date,
    interval: ForecastInterval,
    lookback_periods: int,
    valid_statuses: Sequence[OrderStatus],
) -> tuple[Product, list[HistoricalDemandPoint], int]:
    """Aggregate historical demand for a single product up to as_of_date."""
    valid_statuses = validate_valid_statuses(valid_statuses)
    if db is None:
        raise ForecastValidationError("A valid SQLAlchemy Session is required.")
    if not is_valid_product_id(product_id):
        raise ForecastValidationError("product_id must be a canonical lowercase UUID string.")

    product = db.scalar(
        select(Product)
        .where(Product.id == product_id)
        .options(selectinload(Product.category))
    )
    if product is None:
        raise ForecastTargetNotFoundError(f"Product {product_id} was not found.")

    history_start, history_end = resolve_history_window(
        as_of_date=as_of_date,
        interval=interval,
        lookback_periods=lookback_periods,
    )

    stmt = (
        select(
            OrderItem.id,
            OrderItem.order_id,
            OrderItem.rental_start_date,
            OrderItem.quantity,
        )
        .join(Order, OrderItem.order_id == Order.id)
        .where(
            OrderItem.product_id == product.id,
            Order.status.in_(valid_statuses),
            OrderItem.rental_start_date >= history_start,
            OrderItem.rental_start_date <= history_end,
        )
        .order_by(OrderItem.rental_start_date.asc(), OrderItem.id.asc())
    )
    rows = db.execute(stmt).all()
    observations = _rows_to_observations(rows)
    total_orders = len({obs.order_id for obs in observations})
    series = build_continuous_demand_series(
        observations,
        history_start=history_start,
        history_end=history_end,
        interval=interval,
    )
    return product, series, total_orders


def aggregate_category_demand_history(
    db: Session,
    category_id: str,
    *,
    as_of_date: date,
    interval: ForecastInterval,
    lookback_periods: int,
    valid_statuses: Sequence[OrderStatus],
) -> tuple[Category, list[HistoricalDemandPoint], int]:
    """Aggregate historical demand for a category up to as_of_date."""
    valid_statuses = validate_valid_statuses(valid_statuses)
    if db is None:
        raise ForecastValidationError("A valid SQLAlchemy Session is required.")
    if not is_valid_product_id(category_id):
        raise ForecastValidationError("category_id must be a canonical lowercase UUID string.")

    category = db.scalar(select(Category).where(Category.id == category_id))
    if category is None:
        raise ForecastTargetNotFoundError(f"Category {category_id} was not found.")

    history_start, history_end = resolve_history_window(
        as_of_date=as_of_date,
        interval=interval,
        lookback_periods=lookback_periods,
    )

    stmt = (
        select(
            OrderItem.id,
            OrderItem.order_id,
            OrderItem.rental_start_date,
            OrderItem.quantity,
        )
        .join(Order, OrderItem.order_id == Order.id)
        .outerjoin(Product, OrderItem.product_id == Product.id)
        .where(
            or_(
                Product.category_id == category.id,
                (
                    OrderItem.product_id.is_(None)
                    & (func.lower(OrderItem.category_name_snapshot) == category.name.lower())
                ),
            ),
            Order.status.in_(valid_statuses),
            OrderItem.rental_start_date >= history_start,
            OrderItem.rental_start_date <= history_end,
        )
        .order_by(OrderItem.rental_start_date.asc(), OrderItem.id.asc())
    )
    rows = db.execute(stmt).all()
    observations = _rows_to_observations(rows)
    total_orders = len({obs.order_id for obs in observations})
    series = build_continuous_demand_series(
        observations,
        history_start=history_start,
        history_end=history_end,
        interval=interval,
    )
    return category, series, total_orders


def get_active_warehouse_available_stock(
    db: Session,
    product_ids: Sequence[str],
) -> dict[str, int]:
    """Return read-only net unreserved inventory across active warehouses per product ID."""
    if db is None:
        raise ForecastValidationError("A valid SQLAlchemy Session is required.")
    if not product_ids:
        return {}

    stock_by_product: dict[str, int] = {product_id: 0 for product_id in product_ids}
    rows = db.execute(
        select(
            Inventory.product_id,
            func.coalesce(
                func.sum(Inventory.total_quantity - Inventory.reserved_quantity),
                0,
            ),
        )
        .join(Warehouse, Inventory.warehouse_id == Warehouse.id)
        .where(
            Inventory.product_id.in_(product_ids),
            Warehouse.is_active.is_(True),
        )
        .group_by(Inventory.product_id)
    ).all()

    for product_id, net_qty in rows:
        stock_by_product[product_id] = max(0, int(net_qty or 0))
    return stock_by_product