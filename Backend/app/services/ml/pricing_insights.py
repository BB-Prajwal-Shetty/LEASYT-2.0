from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Iterable, Optional, Sequence

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.category import Category
from app.models.inventory import Inventory
from app.models.order import OrderStatus
from app.models.product import Product
from app.models.warehouse import Warehouse
from app.schemas.forecasting import (
    ForecastInterval,
    ForecastStatus,
    ProductDemandForecast,
)
from app.schemas.pricing_insights import (
    PricingFactor,
    PricingInsightConfig,
    PricingInsightType,
    ProductPricingInsight,
)
from app.services.ml.demand_aggregation import (
    ForecastTargetNotFoundError,
    ForecastValidationError,
    get_active_warehouse_available_stock,
    validate_as_of_date,
)
from app.services.ml.demand_forecasting import DemandForecastingService
from app.services.ml.similarity_engine import is_valid_product_id

_MONEY_QUANTUM = Decimal("0.01")
_HUNDRED = Decimal("100")
_ADVISORY_NOTE = (
    "Advisory insight only. Rental prices are never modified automatically, suggested prices "
    "are not guaranteed optimal market prices, and current_available_stock reflects net "
    "unreserved active-warehouse stock rather than date-specific rental availability."
)

_INSIGHT_PRIORITY: dict[PricingInsightType, int] = {
    PricingInsightType.PRICE_REVIEW_UPWARD: 0,
    PricingInsightType.PRICE_REVIEW_DOWNWARD: 1,
    PricingInsightType.PRICE_MAINTAIN: 2,
    PricingInsightType.INSUFFICIENT_DATA: 3,
}


def _quantize_decimal(value: Decimal) -> Decimal:
    return value.quantize(_MONEY_QUANTUM, rounding=ROUND_HALF_UP)


def _normalize_valid_price(price: object) -> Decimal | None:
    if isinstance(price, bool) or price is None or not isinstance(price, (Decimal, int, str)):
        return None
    try:
        parsed = price if isinstance(price, Decimal) else Decimal(str(price))
    except InvalidOperation:
        return None
    if not parsed.is_finite() or parsed <= Decimal("0.00"):
        return None
    return _quantize_decimal(parsed)


def _resolve_pricing_config(
    *,
    config: Optional[PricingInsightConfig],
    interval: ForecastInterval,
    horizon_periods: Optional[int],
    lookback_periods: Optional[int],
) -> PricingInsightConfig:
    if config is not None and not isinstance(config, PricingInsightConfig):
        raise ForecastValidationError("config must be a PricingInsightConfig instance or None.")

    if config is not None:
        data = config.model_dump()
    else:
        data = {
            "forecast_interval": interval,
            "horizon_periods": 7 if interval == ForecastInterval.DAILY else 4,
            "lookback_periods": 28 if interval == ForecastInterval.DAILY else 8,
        }

    if horizon_periods is not None:
        data["horizon_periods"] = horizon_periods
    if lookback_periods is not None:
        data["lookback_periods"] = lookback_periods
    if config is None:
        data["forecast_interval"] = interval

    try:
        return PricingInsightConfig(**data)
    except ValidationError as exc:
        raise ForecastValidationError(str(exc)) from exc


class PricingInsightsEngine:
    """Deterministic, explainable dynamic pricing insight rule engine."""

    def analyze_product(
        self,
        *,
        product_id: str,
        product_name: str,
        category_id: str,
        category_name: str,
        is_active: bool,
        current_daily_price: Decimal | None,
        current_available_stock: int | None,
        forecast: ProductDemandForecast | None,
        as_of_date: date,
        config: PricingInsightConfig,
    ) -> ProductPricingInsight:
        """Generate an advisory pricing review insight from genuine product, forecast, and stock inputs."""
        if not is_valid_product_id(product_id):
            raise ForecastValidationError("product_id must be a canonical lowercase UUID string.")
        if not isinstance(config, PricingInsightConfig):
            raise ForecastValidationError("config must be a PricingInsightConfig instance.")
        if isinstance(as_of_date, datetime) or not isinstance(as_of_date, date):
            raise ForecastValidationError("as_of_date must be a date instance.")

        valid_price = _normalize_valid_price(current_daily_price)
        raw_price_display: Decimal | None = None
        if (
            current_daily_price is not None
            and not isinstance(current_daily_price, bool)
            and isinstance(current_daily_price, Decimal)
            and current_daily_price.is_finite()
            and current_daily_price >= Decimal("0.00")
        ):
            raw_price_display = _quantize_decimal(current_daily_price)

        valid_stock = (
            current_available_stock
            if (
                current_available_stock is not None
                and not isinstance(current_available_stock, bool)
                and isinstance(current_available_stock, int)
                and current_available_stock >= 0
            )
            else None
        )

        forecast_status = forecast.status if forecast is not None else None
        forecast_method = forecast.method if forecast is not None else None
        hist_units = forecast.total_units_demanded if forecast is not None else None
        hist_orders = forecast.total_orders if forecast is not None else None
        forecast_units = (
            forecast.total_predicted_demand
            if (forecast is not None and forecast.total_predicted_demand is not None)
            else None
        )

        missing_reasons: list[str] = []
        factors: list[PricingFactor] = []

        if valid_price is None:
            missing_reasons.append(
                "Current daily rental price must be a finite value greater than 0.00."
            )
            factors.append(
                PricingFactor(
                    factor="current_daily_price",
                    observed_value=str(current_daily_price),
                    threshold="> 0.00",
                    impact="Cannot calculate a price suggestion without a positive current price.",
                )
            )
        else:
            factors.append(
                PricingFactor(
                    factor="current_daily_price",
                    observed_value=f"{valid_price:.2f} INR",
                    threshold="> 0.00",
                    impact="Valid baseline rental price available.",
                )
            )

        if (
            forecast is None
            or forecast.status != ForecastStatus.OK
            or not forecast.is_sufficient_data
            or forecast.total_predicted_demand is None
        ):
            reason = (
                forecast.insufficiency_reason
                if (forecast is not None and forecast.insufficiency_reason)
                else "Demand forecast data is missing or insufficient."
            )
            missing_reasons.append(reason)
            factors.append(
                PricingFactor(
                    factor="demand_forecast",
                    observed_value=(
                        forecast.status.value if forecast is not None else "missing"
                    ),
                    threshold="status == ok",
                    impact=reason,
                )
            )
        else:
            factors.append(
                PricingFactor(
                    factor="forecasted_horizon_demand",
                    observed_value=f"{forecast.total_predicted_demand:.2f} units",
                    threshold=f"{config.horizon_periods} {config.forecast_interval.value} period(s)",
                    impact=f"Baseline method: {forecast.method.value}.",
                )
            )

        if valid_stock is None:
            missing_reasons.append(
                "Active warehouse inventory information is missing or invalid for this product."
            )
            factors.append(
                PricingFactor(
                    factor="current_available_stock",
                    observed_value="missing" if current_available_stock is None else str(current_available_stock),
                    threshold=">= 0 in active warehouse",
                    impact="Supply context is unavailable to evaluate utilization.",
                )
            )
        else:
            factors.append(
                PricingFactor(
                    factor="current_available_stock",
                    observed_value=f"{valid_stock} units",
                    threshold=None,
                    impact="Net unreserved stock across active warehouses.",
                )
            )

        if missing_reasons:
            return ProductPricingInsight(
                product_id=product_id,
                product_name=product_name,
                category_id=category_id,
                category_name=category_name,
                is_active=is_active,
                insight=PricingInsightType.INSUFFICIENT_DATA,
                current_daily_price=raw_price_display,
                suggested_daily_price=None,
                suggested_change_pct=None,
                as_of_date=as_of_date,
                forecast_interval=config.forecast_interval,
                forecast_horizon_periods=config.horizon_periods,
                forecast_status=forecast_status,
                forecast_method=forecast_method,
                historical_units_demanded=hist_units,
                historical_orders=hist_orders,
                forecasted_demand_units=forecast_units,
                current_available_stock=valid_stock,
                demand_to_stock_ratio=None,
                influencing_factors=factors,
                explanation="Insufficient reliable data for pricing insight: " + " ".join(missing_reasons),
                advisory_note=_ADVISORY_NOTE,
            )

        assert valid_price is not None
        assert valid_stock is not None
        assert forecast is not None and forecast.total_predicted_demand is not None

        forecast_demand_dec = Decimal(str(forecast.total_predicted_demand))
        raw_ratio: Decimal | None = (
            forecast_demand_dec / Decimal(valid_stock)
            if valid_stock > 0
            else None
        )
        ratio: Decimal | None = (
            _quantize_decimal(raw_ratio) if raw_ratio is not None else None
        )

        # Rule 1: Upward review when expected demand meets minimum units and stock is 0 or tightly utilized.
        is_upward = forecast_demand_dec >= config.min_upward_demand_units and (
            valid_stock == 0 or (raw_ratio is not None and raw_ratio >= config.high_utilization_ratio)
        )
        # Rule 2: Downward review when sufficient excess stock faces low forecasted utilization.
        is_downward = (
            not is_upward
            and valid_stock >= config.downward_min_available_stock
            and valid_price > config.min_suggested_price
            and raw_ratio is not None
            and raw_ratio <= config.low_utilization_ratio
        )

        if is_upward:
            applied_pct = min(config.upward_adjustment_pct, config.max_upward_adjustment_pct)
            raw_suggested = valid_price * (Decimal("1") + applied_pct / _HUNDRED)
            suggested_price = max(Decimal("0.00"), _quantize_decimal(raw_suggested))
            change_pct = _quantize_decimal(
                ((suggested_price - valid_price) / valid_price) * _HUNDRED
            )
            ratio_text = "unbounded (0 active stock)" if ratio is None else f"{ratio:.2f}"
            factors.append(
                PricingFactor(
                    factor="demand_to_stock_utilization",
                    observed_value=ratio_text,
                    threshold=f">= {config.high_utilization_ratio:.2f} (and demand >= {config.min_upward_demand_units:.2f})",
                    impact=f"Supports upward review suggestion capped at +{config.max_upward_adjustment_pct:.2f}%.",
                )
            )
            explanation = (
                f"Forecasted demand ({forecast_demand_dec:.2f} units over {config.horizon_periods} "
                f"{config.forecast_interval.value} period(s)) is high relative to current active-warehouse "
                f"available stock ({valid_stock} units; ratio {ratio_text}). "
                f"Suggest reviewing daily rental price upward by +{change_pct:.2f}% "
                f"(from {valid_price:.2f} to {suggested_price:.2f} INR)."
            )
            insight_type = PricingInsightType.PRICE_REVIEW_UPWARD

        elif is_downward:
            assert ratio is not None
            applied_pct = min(config.downward_adjustment_pct, config.max_downward_adjustment_pct)
            raw_suggested = valid_price * (Decimal("1") - applied_pct / _HUNDRED)
            floor_price = min(valid_price, config.min_suggested_price)
            suggested_price = min(valid_price, max(config.min_suggested_price, _quantize_decimal(raw_suggested)))
            change_pct = _quantize_decimal(
                ((suggested_price - valid_price) / valid_price) * _HUNDRED
            )
            factors.append(
                PricingFactor(
                    factor="demand_to_stock_utilization",
                    observed_value=f"{ratio:.2f}",
                    threshold=f"<= {config.low_utilization_ratio:.2f} (with stock >= {config.downward_min_available_stock})",
                    impact=f"Supports downward review suggestion capped at -{config.max_downward_adjustment_pct:.2f}%.",
                )
            )
            explanation = (
                f"Forecasted demand ({forecast_demand_dec:.2f} units over {config.horizon_periods} "
                f"{config.forecast_interval.value} period(s)) is low relative to current active-warehouse "
                f"available stock ({valid_stock} units; ratio {ratio:.2f}). "
                f"Suggest reviewing daily rental price downward by {change_pct:.2f}% "
                f"(from {valid_price:.2f} to {suggested_price:.2f} INR)."
            )
            insight_type = PricingInsightType.PRICE_REVIEW_DOWNWARD

        else:
            suggested_price = valid_price
            change_pct = Decimal("0.00")
            ratio_text = "N/A (0 active stock)" if ratio is None else f"{ratio:.2f}"
            factors.append(
                PricingFactor(
                    factor="demand_to_stock_utilization",
                    observed_value=ratio_text,
                    threshold=f"{config.low_utilization_ratio:.2f} < ratio < {config.high_utilization_ratio:.2f}",
                    impact="Observed demand and stock fall within balanced operating thresholds.",
                )
            )
            explanation = (
                f"Forecasted demand ({forecast_demand_dec:.2f} units) and current active-warehouse "
                f"available stock ({valid_stock} units; ratio {ratio_text}) do not breach upward "
                f"({config.high_utilization_ratio:.2f}, min demand {config.min_upward_demand_units:.2f}) "
                f"or downward ({config.low_utilization_ratio:.2f}, min stock {config.downward_min_available_stock}) "
                f"thresholds. Maintain current daily rental price ({valid_price:.2f} INR)."
            )
            insight_type = PricingInsightType.PRICE_MAINTAIN

        return ProductPricingInsight(
            product_id=product_id,
            product_name=product_name,
            category_id=category_id,
            category_name=category_name,
            is_active=is_active,
            insight=insight_type,
            current_daily_price=valid_price,
            suggested_daily_price=suggested_price,
            suggested_change_pct=change_pct,
            as_of_date=as_of_date,
            forecast_interval=config.forecast_interval,
            forecast_horizon_periods=config.horizon_periods,
            forecast_status=forecast.status,
            forecast_method=forecast.method,
            historical_units_demanded=forecast.total_units_demanded,
            historical_orders=forecast.total_orders,
            forecasted_demand_units=forecast.total_predicted_demand,
            current_available_stock=valid_stock,
            demand_to_stock_ratio=ratio,
            influencing_factors=factors,
            explanation=explanation,
            advisory_note=_ADVISORY_NOTE,
        )


def _get_products_with_active_inventory_records(
    db: Session,
    product_ids: Sequence[str],
) -> set[str]:
    if not product_ids:
        return set()
    rows = db.scalars(
        select(Inventory.product_id)
        .join(Warehouse, Inventory.warehouse_id == Warehouse.id)
        .where(
            Inventory.product_id.in_(product_ids),
            Warehouse.is_active.is_(True),
        )
        .distinct()
    ).all()
    return set(rows)


class PricingInsightsService:
    """Read-only database-backed dynamic pricing insights service."""

    def __init__(
        self,
        *,
        forecasting_service: Optional[DemandForecastingService] = None,
        engine: Optional[PricingInsightsEngine] = None,
    ) -> None:
        if forecasting_service is not None and not isinstance(
            forecasting_service, DemandForecastingService
        ):
            raise ForecastValidationError(
                "forecasting_service must be a DemandForecastingService instance or None."
            )
        if engine is not None and not isinstance(engine, PricingInsightsEngine):
            raise ForecastValidationError(
                "engine must be a PricingInsightsEngine instance or None."
            )
        self._forecasting_service = forecasting_service or DemandForecastingService()
        self._engine = engine or PricingInsightsEngine()

    def analyze_product(
        self,
        db: Session,
        product_id: str,
        *,
        as_of_date: Optional[date] = None,
        interval: ForecastInterval = ForecastInterval.DAILY,
        horizon_periods: Optional[int] = None,
        lookback_periods: Optional[int] = None,
        config: Optional[PricingInsightConfig] = None,
        valid_statuses: Optional[Iterable[OrderStatus]] = None,
    ) -> ProductPricingInsight:
        """Generate a read-only pricing insight for one product using genuine DB records."""
        if db is None:
            raise ForecastValidationError("A valid SQLAlchemy Session is required.")
        if not is_valid_product_id(product_id):
            raise ForecastValidationError("product_id must be a canonical lowercase UUID string.")

        resolved_as_of = validate_as_of_date(as_of_date)
        resolved_config = _resolve_pricing_config(
            config=config,
            interval=interval,
            horizon_periods=horizon_periods,
            lookback_periods=lookback_periods,
        )

        product = db.scalar(
            select(Product)
            .where(Product.id == product_id)
            .options(selectinload(Product.category))
        )
        if product is None:
            raise ForecastTargetNotFoundError(f"Product {product_id} was not found.")

        forecast = self._forecasting_service.forecast_product_demand(
            db,
            product.id,
            as_of_date=resolved_as_of,
            interval=resolved_config.forecast_interval,
            horizon_periods=resolved_config.horizon_periods,
            lookback_periods=resolved_config.lookback_periods,
            valid_statuses=valid_statuses,
        )

        products_with_inventory = _get_products_with_active_inventory_records(db, [product.id])
        stock_map = get_active_warehouse_available_stock(db, [product.id])
        available_stock = (
            stock_map.get(product.id, 0) if product.id in products_with_inventory else None
        )

        return self._engine.analyze_product(
            product_id=product.id,
            product_name=product.name,
            category_id=product.category_id,
            category_name=product.category.name,
            is_active=product.is_active,
            current_daily_price=product.daily_rental_price,
            current_available_stock=available_stock,
            forecast=forecast,
            as_of_date=resolved_as_of,
            config=resolved_config,
        )

    def analyze_all_products(
        self,
        db: Session,
        *,
        active_only: bool = True,
        as_of_date: Optional[date] = None,
        interval: ForecastInterval = ForecastInterval.DAILY,
        horizon_periods: Optional[int] = None,
        lookback_periods: Optional[int] = None,
        config: Optional[PricingInsightConfig] = None,
        valid_statuses: Optional[Iterable[OrderStatus]] = None,
    ) -> list[ProductPricingInsight]:
        """Generate read-only pricing insights across catalogue products in deterministic order."""
        if db is None:
            raise ForecastValidationError("A valid SQLAlchemy Session is required.")
        if not isinstance(active_only, bool):
            raise ForecastValidationError("active_only must be a boolean.")

        resolved_as_of = validate_as_of_date(as_of_date)
        resolved_config = _resolve_pricing_config(
            config=config,
            interval=interval,
            horizon_periods=horizon_periods,
            lookback_periods=lookback_periods,
        )

        forecasts = self._forecasting_service.forecast_all_products(
            db,
            active_only=active_only,
            as_of_date=resolved_as_of,
            interval=resolved_config.forecast_interval,
            horizon_periods=resolved_config.horizon_periods,
            lookback_periods=resolved_config.lookback_periods,
            valid_statuses=valid_statuses,
        )
        if not forecasts:
            return []

        product_ids = [item.product_id for item in forecasts]
        stmt = select(Product.id, Product.daily_rental_price).where(Product.id.in_(product_ids))
        if active_only:
            stmt = stmt.join(Product.category).where(
                Product.is_active.is_(True),
                Category.is_active.is_(True),
            )
        price_by_id = {pid: price for pid, price in db.execute(stmt).all()}
        products_with_inventory = _get_products_with_active_inventory_records(db, product_ids)
        stock_map = get_active_warehouse_available_stock(db, product_ids)

        insights: list[ProductPricingInsight] = []
        for forecast in forecasts:
            available_stock = (
                stock_map.get(forecast.product_id, 0)
                if forecast.product_id in products_with_inventory
                else None
            )
            insights.append(
                self._engine.analyze_product(
                    product_id=forecast.product_id,
                    product_name=forecast.product_name,
                    category_id=forecast.category_id,
                    category_name=forecast.category_name,
                    is_active=forecast.is_active,
                    current_daily_price=price_by_id.get(forecast.product_id),
                    current_available_stock=available_stock,
                    forecast=forecast,
                    as_of_date=resolved_as_of,
                    config=resolved_config,
                )
            )

        insights.sort(
            key=lambda item: (
                _INSIGHT_PRIORITY[item.insight],
                -(abs(item.suggested_change_pct) if item.suggested_change_pct is not None else Decimal("-1")),
                item.product_name.lower(),
                item.product_id,
            )
        )
        return insights