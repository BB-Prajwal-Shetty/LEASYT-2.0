from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Iterable, Optional, Sequence

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.category import Category
from app.models.order import OrderStatus
from app.models.product import Product
from app.schemas.forecasting import (
    CategoryDemandForecast,
    ForecastConfig,
    ForecastDataSource,
    ForecastInterval,
    ForecastMethod,
    ForecastPeriodPoint,
    ForecastStatus,
    HistoricalDemandPoint,
    InventoryPlanningSignal,
    ProductDemandForecast,
)
from app.services.ml.demand_aggregation import (
    ForecastValidationError,
    aggregate_category_demand_history,
    aggregate_product_demand_history,
    get_active_warehouse_available_stock,
    validate_as_of_date,
    validate_valid_statuses,
)


@dataclass(frozen=True)
class SeriesForecastResult:
    """Pure statistical forecast result independent of database models or HTTP layers."""

    status: ForecastStatus
    method: ForecastMethod
    is_sufficient_data: bool
    insufficiency_reason: str | None
    history_periods: int
    non_zero_periods: int
    total_units_demanded: int
    total_orders: int
    historical_mean_per_period: float
    total_predicted_demand: float | None
    average_predicted_demand_per_period: float | None
    forecast_periods: tuple[ForecastPeriodPoint, ...]


def _resolve_config(
    *,
    config: Optional[ForecastConfig],
    interval: ForecastInterval,
    horizon_periods: Optional[int],
    lookback_periods: Optional[int],
) -> ForecastConfig:
    if config is not None and not isinstance(config, ForecastConfig):
        raise ForecastValidationError("config must be a ForecastConfig instance or None.")

    if config is not None:
        base_data = config.model_dump()
    else:
        default_horizon = 7 if interval == ForecastInterval.DAILY else 4
        default_lookback = 28 if interval == ForecastInterval.DAILY else 8
        default_min_history = 14 if interval == ForecastInterval.DAILY else 4
        base_data = {
            "interval": interval,
            "horizon_periods": default_horizon,
            "lookback_periods": default_lookback,
            "moving_average_window": 7 if interval == ForecastInterval.DAILY else 4,
            "min_history_periods": default_min_history,
            "min_non_zero_periods": 3,
            "min_total_units": 3,
        }

    if horizon_periods is not None:
        base_data["horizon_periods"] = horizon_periods
    if lookback_periods is not None:
        base_data["lookback_periods"] = lookback_periods
    if config is None:
        base_data["interval"] = interval

    try:
        resolved = ForecastConfig(**base_data)
    except ValidationError as exc:
        raise ForecastValidationError(str(exc)) from exc

    if resolved.interval == ForecastInterval.WEEKLY and resolved.lookback_periods > 52:
        raise ForecastValidationError("Weekly lookback_periods cannot exceed 52.")
    if resolved.interval == ForecastInterval.WEEKLY and resolved.horizon_periods > 26:
        raise ForecastValidationError("Weekly horizon_periods cannot exceed 26.")
    return resolved


def _resolve_planning_signal(
    *,
    status: ForecastStatus,
    total_predicted_demand: float | None,
    current_available_stock: int | None,
) -> InventoryPlanningSignal:
    if status != ForecastStatus.OK or total_predicted_demand is None:
        return InventoryPlanningSignal.INSUFFICIENT_DATA
    if current_available_stock is None:
        return InventoryPlanningSignal.UNKNOWN_STOCK
    if total_predicted_demand > float(current_available_stock):
        return InventoryPlanningSignal.PLAN_ADDITIONAL_STOCK
    return InventoryPlanningSignal.SUFFICIENT_CURRENT_STOCK


class DemandForecastingEngine:
    """Deterministic, explainable statistical baseline engine for rental demand."""

    MIN_DAILY_SEASONAL_HISTORY_DAYS: int = 28
    MIN_DAILY_SEASONAL_NON_ZERO_DAYS: int = 4

    def forecast_series(
        self,
        historical_series: Sequence[HistoricalDemandPoint],
        *,
        as_of_date: date,
        config: ForecastConfig,
        total_orders: int | None = None,
    ) -> SeriesForecastResult:
        """Forecast future buckets strictly from historical buckets at or before as_of_date."""
        if isinstance(as_of_date, datetime) or not isinstance(as_of_date, date):
            raise ForecastValidationError("as_of_date must be a date instance.")
        if not isinstance(config, ForecastConfig):
            raise ForecastValidationError("config must be a ForecastConfig instance.")
        if total_orders is not None and (
            isinstance(total_orders, bool)
            or not isinstance(total_orders, int)
            or total_orders < 0
        ):
            raise ForecastValidationError("total_orders must be a non-negative integer or None.")
        if historical_series is None or isinstance(historical_series, (str, bytes)):
            raise ForecastValidationError("historical_series must be a sequence of HistoricalDemandPoint.")

        validated_series: list[HistoricalDemandPoint] = []
        previous_end: date | None = None
        for point in historical_series:
            if not isinstance(point, HistoricalDemandPoint):
                raise ForecastValidationError(
                    "Each historical entry must be a HistoricalDemandPoint instance."
                )
            if point.period_start > point.period_end:
                raise ForecastValidationError("Historical bucket period_start cannot exceed period_end.")
            if point.period_end > as_of_date:
                raise ForecastValidationError(
                    "Data leakage detected: historical series includes periods after as_of_date."
                )
            if previous_end is not None and point.period_start <= previous_end:
                raise ForecastValidationError(
                    "Historical series must be strictly ordered and non-overlapping."
                )
            previous_end = point.period_end
            validated_series.append(point)

        history_periods = len(validated_series)
        total_units_demanded = sum(point.units_demanded for point in validated_series)
        resolved_total_orders = (
            sum(point.order_count for point in validated_series)
            if total_orders is None
            else total_orders
        )
        non_zero_periods = sum(1 for point in validated_series if point.units_demanded > 0)
        historical_mean = (
            round(total_units_demanded / history_periods, 4) if history_periods > 0 else 0.0
        )

        insufficiency_reason = self._check_sufficiency(
            history_periods=history_periods,
            non_zero_periods=non_zero_periods,
            total_units_demanded=total_units_demanded,
            config=config,
        )
        if insufficiency_reason is not None:
            return SeriesForecastResult(
                status=ForecastStatus.INSUFFICIENT_DATA,
                method=ForecastMethod.INSUFFICIENT_DATA,
                is_sufficient_data=False,
                insufficiency_reason=insufficiency_reason,
                history_periods=history_periods,
                non_zero_periods=non_zero_periods,
                total_units_demanded=total_units_demanded,
                total_orders=resolved_total_orders,
                historical_mean_per_period=historical_mean,
                total_predicted_demand=None,
                average_predicted_demand_per_period=None,
                forecast_periods=(),
            )

        future_buckets = self._build_future_buckets(
            as_of_date=as_of_date,
            interval=config.interval,
            horizon_periods=config.horizon_periods,
        )

        if (
            config.interval == ForecastInterval.DAILY
            and history_periods >= self.MIN_DAILY_SEASONAL_HISTORY_DAYS
            and non_zero_periods >= self.MIN_DAILY_SEASONAL_NON_ZERO_DAYS
        ):
            method = ForecastMethod.SEASONAL_NAIVE_WEEKLY
            predicted_points = self._forecast_weekly_seasonal_average(
                validated_series,
                future_buckets,
            )
        else:
            method = ForecastMethod.TRAILING_MOVING_AVERAGE
            predicted_points = self._forecast_trailing_moving_average(
                validated_series,
                future_buckets,
                window_size=config.moving_average_window,
            )

        total_predicted = round(sum(item.predicted_demand for item in predicted_points), 4)
        avg_predicted = round(total_predicted / len(predicted_points), 4)

        return SeriesForecastResult(
            status=ForecastStatus.OK,
            method=method,
            is_sufficient_data=True,
            insufficiency_reason=None,
            history_periods=history_periods,
            non_zero_periods=non_zero_periods,
            total_units_demanded=total_units_demanded,
            total_orders=resolved_total_orders,
            historical_mean_per_period=historical_mean,
            total_predicted_demand=total_predicted,
            average_predicted_demand_per_period=avg_predicted,
            forecast_periods=tuple(predicted_points),
        )

    @staticmethod
    def _check_sufficiency(
        *,
        history_periods: int,
        non_zero_periods: int,
        total_units_demanded: int,
        config: ForecastConfig,
    ) -> str | None:
        if history_periods == 0 or total_units_demanded == 0:
            return "No qualifying historical rental demand found in the lookback window."
        if history_periods < config.min_history_periods:
            return (
                f"Only {history_periods} historical periods available; "
                f"at least {config.min_history_periods} periods are required."
            )
        if non_zero_periods < config.min_non_zero_periods:
            return (
                f"Only {non_zero_periods} non-zero demand period(s) found; "
                f"at least {config.min_non_zero_periods} are required."
            )
        if total_units_demanded < config.min_total_units:
            return (
                f"Only {total_units_demanded} total unit(s) rented; "
                f"at least {config.min_total_units} are required."
            )
        return None

    @staticmethod
    def _build_future_buckets(
        *,
        as_of_date: date,
        interval: ForecastInterval,
        horizon_periods: int,
    ) -> list[tuple[date, date]]:
        bucket_days = 1 if interval == ForecastInterval.DAILY else 7
        buckets: list[tuple[date, date]] = []
        for idx in range(horizon_periods):
            start = as_of_date + timedelta(days=1 + idx * bucket_days)
            end = start + timedelta(days=bucket_days - 1)
            buckets.append((start, end))
        return buckets

    @staticmethod
    def _forecast_trailing_moving_average(
        series: Sequence[HistoricalDemandPoint],
        future_buckets: Sequence[tuple[date, date]],
        *,
        window_size: int,
    ) -> list[ForecastPeriodPoint]:
        window = series[-min(window_size, len(series)):]
        mean_value = max(0.0, round(sum(p.units_demanded for p in window) / len(window), 4))
        return [
            ForecastPeriodPoint(
                period_start=start,
                period_end=end,
                predicted_demand=mean_value,
            )
            for start, end in future_buckets
        ]

    @staticmethod
    def _forecast_weekly_seasonal_average(
        series: Sequence[HistoricalDemandPoint],
        future_buckets: Sequence[tuple[date, date]],
    ) -> list[ForecastPeriodPoint]:
        by_weekday: dict[int, list[int]] = {wd: [] for wd in range(7)}
        for point in series:
            by_weekday[point.period_start.weekday()].append(point.units_demanded)

        overall_mean = sum(p.units_demanded for p in series) / len(series)
        weekday_averages: dict[int, float] = {}
        for weekday, values in by_weekday.items():
            raw = sum(values) / len(values) if values else overall_mean
            weekday_averages[weekday] = max(0.0, round(raw, 4))

        return [
            ForecastPeriodPoint(
                period_start=start,
                period_end=end,
                predicted_demand=weekday_averages[start.weekday()],
            )
            for start, end in future_buckets
        ]


class DemandForecastingService:
    """Read-only database-backed rental demand forecasting service."""

    def __init__(self, engine: Optional[DemandForecastingEngine] = None) -> None:
        if engine is not None and not isinstance(engine, DemandForecastingEngine):
            raise ForecastValidationError("engine must be a DemandForecastingEngine instance or None.")
        self._engine = engine or DemandForecastingEngine()

    def forecast_product_demand(
        self,
        db: Session,
        product_id: str,
        *,
        as_of_date: Optional[date] = None,
        interval: ForecastInterval = ForecastInterval.DAILY,
        horizon_periods: Optional[int] = None,
        lookback_periods: Optional[int] = None,
        config: Optional[ForecastConfig] = None,
        valid_statuses: Optional[Iterable[OrderStatus]] = None,
    ) -> ProductDemandForecast:
        """Compute historical demand and baseline forecast for a single product."""
        resolved_as_of = validate_as_of_date(as_of_date)
        resolved_config = _resolve_config(
            config=config,
            interval=interval,
            horizon_periods=horizon_periods,
            lookback_periods=lookback_periods,
        )
        resolved_statuses = validate_valid_statuses(valid_statuses)

        product, series, total_orders = aggregate_product_demand_history(
            db,
            product_id,
            as_of_date=resolved_as_of,
            interval=resolved_config.interval,
            lookback_periods=resolved_config.lookback_periods,
            valid_statuses=resolved_statuses,
        )
        stock_map = get_active_warehouse_available_stock(db, [product.id])
        current_stock = stock_map.get(product.id, 0)

        return self._build_product_forecast(
            product=product,
            series=series,
            total_orders=total_orders,
            as_of_date=resolved_as_of,
            config=resolved_config,
            current_stock=current_stock,
        )

    def forecast_category_demand(
        self,
        db: Session,
        category_id: str,
        *,
        as_of_date: Optional[date] = None,
        interval: ForecastInterval = ForecastInterval.DAILY,
        horizon_periods: Optional[int] = None,
        lookback_periods: Optional[int] = None,
        config: Optional[ForecastConfig] = None,
        valid_statuses: Optional[Iterable[OrderStatus]] = None,
    ) -> CategoryDemandForecast:
        """Compute historical demand and baseline forecast for a single category."""
        resolved_as_of = validate_as_of_date(as_of_date)
        resolved_config = _resolve_config(
            config=config,
            interval=interval,
            horizon_periods=horizon_periods,
            lookback_periods=lookback_periods,
        )
        resolved_statuses = validate_valid_statuses(valid_statuses)

        category, series, total_orders = aggregate_category_demand_history(
            db,
            category_id,
            as_of_date=resolved_as_of,
            interval=resolved_config.interval,
            lookback_periods=resolved_config.lookback_periods,
            valid_statuses=resolved_statuses,
        )
        return self._build_category_forecast(
            category=category,
            series=series,
            total_orders=total_orders,
            as_of_date=resolved_as_of,
            config=resolved_config,
        )

    def forecast_all_products(
        self,
        db: Session,
        *,
        active_only: bool = True,
        as_of_date: Optional[date] = None,
        interval: ForecastInterval = ForecastInterval.DAILY,
        horizon_periods: Optional[int] = None,
        lookback_periods: Optional[int] = None,
        config: Optional[ForecastConfig] = None,
        valid_statuses: Optional[Iterable[OrderStatus]] = None,
    ) -> list[ProductDemandForecast]:
        """Forecast demand across catalogue products in deterministic priority order."""
        if db is None:
            raise ForecastValidationError("A valid SQLAlchemy Session is required.")
        if not isinstance(active_only, bool):
            raise ForecastValidationError("active_only must be a boolean.")

        resolved_as_of = validate_as_of_date(as_of_date)
        resolved_config = _resolve_config(
            config=config,
            interval=interval,
            horizon_periods=horizon_periods,
            lookback_periods=lookback_periods,
        )
        resolved_statuses = validate_valid_statuses(valid_statuses)

        stmt = select(Product).options(selectinload(Product.category))
        if active_only:
            stmt = stmt.join(Product.category).where(
                Product.is_active.is_(True),
                Category.is_active.is_(True),
            )
        products = list(db.scalars(stmt.order_by(Product.name.asc(), Product.id.asc())).all())
        if not products:
            return []

        stock_map = get_active_warehouse_available_stock(db, [product.id for product in products])
        forecasts: list[ProductDemandForecast] = []
        for product in products:
            _, series, total_orders = aggregate_product_demand_history(
                db,
                product.id,
                as_of_date=resolved_as_of,
                interval=resolved_config.interval,
                lookback_periods=resolved_config.lookback_periods,
                valid_statuses=resolved_statuses,
            )
            forecasts.append(
                self._build_product_forecast(
                    product=product,
                    series=series,
                    total_orders=total_orders,
                    as_of_date=resolved_as_of,
                    config=resolved_config,
                    current_stock=stock_map.get(product.id, 0),
                )
            )

        forecasts.sort(
            key=lambda item: (
                -(item.total_predicted_demand if item.total_predicted_demand is not None else -1.0),
                -item.total_units_demanded,
                item.product_name.lower(),
                item.product_id,
            )
        )
        return forecasts

    def forecast_all_categories(
        self,
        db: Session,
        *,
        active_only: bool = True,
        as_of_date: Optional[date] = None,
        interval: ForecastInterval = ForecastInterval.DAILY,
        horizon_periods: Optional[int] = None,
        lookback_periods: Optional[int] = None,
        config: Optional[ForecastConfig] = None,
        valid_statuses: Optional[Iterable[OrderStatus]] = None,
    ) -> list[CategoryDemandForecast]:
        """Forecast demand across categories in deterministic priority order."""
        if db is None:
            raise ForecastValidationError("A valid SQLAlchemy Session is required.")
        if not isinstance(active_only, bool):
            raise ForecastValidationError("active_only must be a boolean.")

        resolved_as_of = validate_as_of_date(as_of_date)
        resolved_config = _resolve_config(
            config=config,
            interval=interval,
            horizon_periods=horizon_periods,
            lookback_periods=lookback_periods,
        )
        resolved_statuses = validate_valid_statuses(valid_statuses)

        stmt = select(Category)
        if active_only:
            stmt = stmt.where(Category.is_active.is_(True))
        categories = list(db.scalars(stmt.order_by(Category.name.asc(), Category.id.asc())).all())
        if not categories:
            return []

        forecasts: list[CategoryDemandForecast] = []
        for category in categories:
            _, series, total_orders = aggregate_category_demand_history(
                db,
                category.id,
                as_of_date=resolved_as_of,
                interval=resolved_config.interval,
                lookback_periods=resolved_config.lookback_periods,
                valid_statuses=resolved_statuses,
            )
            forecasts.append(
                self._build_category_forecast(
                    category=category,
                    series=series,
                    total_orders=total_orders,
                    as_of_date=resolved_as_of,
                    config=resolved_config,
                )
            )

        forecasts.sort(
            key=lambda item: (
                -(item.total_predicted_demand if item.total_predicted_demand is not None else -1.0),
                -item.total_units_demanded,
                item.category_name.lower(),
                item.category_id,
            )
        )
        return forecasts

    def _build_product_forecast(
        self,
        *,
        product: Product,
        series: list[HistoricalDemandPoint],
        total_orders: int,
        as_of_date: date,
        config: ForecastConfig,
        current_stock: int | None,
    ) -> ProductDemandForecast:
        result = self._engine.forecast_series(
            series,
            as_of_date=as_of_date,
            config=config,
            total_orders=total_orders,
        )
        history_start = series[0].period_start if series else as_of_date
        history_end = series[-1].period_end if series else as_of_date
        planning_signal = _resolve_planning_signal(
            status=result.status,
            total_predicted_demand=result.total_predicted_demand,
            current_available_stock=current_stock,
        )

        return ProductDemandForecast(
            product_id=product.id,
            product_name=product.name,
            category_id=product.category_id,
            category_name=product.category.name,
            is_active=product.is_active,
            as_of_date=as_of_date,
            history_start_date=history_start,
            history_end_date=history_end,
            interval=config.interval,
            horizon_periods=config.horizon_periods,
            status=result.status,
            method=result.method,
            data_source=ForecastDataSource.DATABASE_HISTORY,
            is_simulated=False,
            is_sufficient_data=result.is_sufficient_data,
            insufficiency_reason=result.insufficiency_reason,
            history_periods=result.history_periods,
            non_zero_periods=result.non_zero_periods,
            total_units_demanded=result.total_units_demanded,
            total_orders=result.total_orders,
            historical_mean_per_period=result.historical_mean_per_period,
            total_predicted_demand=result.total_predicted_demand,
            average_predicted_demand_per_period=result.average_predicted_demand_per_period,
            current_available_stock=current_stock,
            planning_signal=planning_signal,
            historical_series=list(series),
            forecast_periods=list(result.forecast_periods),
        )

    def _build_category_forecast(
        self,
        *,
        category: Category,
        series: list[HistoricalDemandPoint],
        total_orders: int,
        as_of_date: date,
        config: ForecastConfig,
    ) -> CategoryDemandForecast:
        result = self._engine.forecast_series(
            series,
            as_of_date=as_of_date,
            config=config,
            total_orders=total_orders,
        )
        history_start = series[0].period_start if series else as_of_date
        history_end = series[-1].period_end if series else as_of_date

        return CategoryDemandForecast(
            category_id=category.id,
            category_name=category.name,
            category_slug=category.slug,
            is_active=category.is_active,
            as_of_date=as_of_date,
            history_start_date=history_start,
            history_end_date=history_end,
            interval=config.interval,
            horizon_periods=config.horizon_periods,
            status=result.status,
            method=result.method,
            data_source=ForecastDataSource.DATABASE_HISTORY,
            is_simulated=False,
            is_sufficient_data=result.is_sufficient_data,
            insufficiency_reason=result.insufficiency_reason,
            history_periods=result.history_periods,
            non_zero_periods=result.non_zero_periods,
            total_units_demanded=result.total_units_demanded,
            total_orders=result.total_orders,
            historical_mean_per_period=result.historical_mean_per_period,
            total_predicted_demand=result.total_predicted_demand,
            average_predicted_demand_per_period=result.average_predicted_demand_per_period,
            historical_series=list(series),
            forecast_periods=list(result.forecast_periods),
        )