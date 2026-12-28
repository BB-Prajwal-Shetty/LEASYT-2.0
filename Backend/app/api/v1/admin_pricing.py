from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.v1.admin_auth import require_admin_roles
from app.database.connection import get_db
from app.schemas.forecasting import ForecastInterval
from app.schemas.pricing_insights import (
    AdminPricingInsightListResponse,
    PricingInsightConfig,
    ProductPricingInsight,
)
from app.services.ml.demand_aggregation import (
    ForecastTargetNotFoundError,
    ForecastValidationError,
    validate_as_of_date,
)
from app.services.ml.pricing_insights import PricingInsightsService
from app.services.ml.similarity_engine import is_valid_product_id

router = APIRouter(prefix="/admin/pricing-insights", tags=["Admin Pricing Insights"])

_require_pricing_role = require_admin_roles("super_admin")


def get_pricing_insights_service() -> PricingInsightsService:
    """Provide the read-only dynamic pricing insights service."""
    return PricingInsightsService()

def _resolve_as_of_date(value: date | None) -> date:
    try:
        return validate_as_of_date(value)
    except ForecastValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc


def _build_config(
    *,
    interval: ForecastInterval,
    horizon_periods: int | None,
    lookback_periods: int | None,
    upward_adjustment_pct: Decimal | None,
    downward_adjustment_pct: Decimal | None,
    high_utilization_ratio: Decimal | None,
    low_utilization_ratio: Decimal | None,
) -> PricingInsightConfig:
    params: dict[str, object] = {
        "forecast_interval": interval,
        "horizon_periods": horizon_periods
        if horizon_periods is not None
        else (7 if interval == ForecastInterval.DAILY else 4),
        "lookback_periods": lookback_periods
        if lookback_periods is not None
        else (28 if interval == ForecastInterval.DAILY else 8),
    }
    if upward_adjustment_pct is not None:
        params["upward_adjustment_pct"] = upward_adjustment_pct
    if downward_adjustment_pct is not None:
        params["downward_adjustment_pct"] = downward_adjustment_pct
    if high_utilization_ratio is not None:
        params["high_utilization_ratio"] = high_utilization_ratio
    if low_utilization_ratio is not None:
        params["low_utilization_ratio"] = low_utilization_ratio
    try:
        return PricingInsightConfig(**params)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc


@router.get(
    "/products",
    response_model=AdminPricingInsightListResponse,
    dependencies=[Depends(_require_pricing_role)],
)
def list_product_pricing_insights(
    active_only: bool = Query(default=True),
    as_of_date: date | None = Query(default=None),
    interval: ForecastInterval = Query(default=ForecastInterval.DAILY),
    horizon_periods: int | None = Query(default=None, ge=1, le=90),
    lookback_periods: int | None = Query(default=None, ge=1, le=365),
    upward_adjustment_pct: Decimal | None = Query(default=None, gt=0, le=50),
    downward_adjustment_pct: Decimal | None = Query(default=None, gt=0, le=50),
    high_utilization_ratio: Decimal | None = Query(default=None, gt=0, le=100),
    low_utilization_ratio: Decimal | None = Query(default=None, ge=0, le=100),
    db: Session = Depends(get_db),
    pricing_service: PricingInsightsService = Depends(get_pricing_insights_service),
) -> AdminPricingInsightListResponse:
    """Return read-only dynamic pricing insights across catalogue products (super_admin only)."""
    resolved_as_of = _resolve_as_of_date(as_of_date)
    config = _build_config(
        interval=interval,
        horizon_periods=horizon_periods,
        lookback_periods=lookback_periods,
        upward_adjustment_pct=upward_adjustment_pct,
        downward_adjustment_pct=downward_adjustment_pct,
        high_utilization_ratio=high_utilization_ratio,
        low_utilization_ratio=low_utilization_ratio,
    )
    try:
        items = pricing_service.analyze_all_products(
            db,
            active_only=active_only,
            as_of_date=resolved_as_of,
            config=config,
        )
    except ForecastValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    return AdminPricingInsightListResponse(
        items=items,
        total=len(items),
        as_of_date=resolved_as_of,
        interval=config.forecast_interval,
        horizon_periods=config.horizon_periods,
    )


@router.get(
    "/products/{product_id}",
    response_model=ProductPricingInsight,
    dependencies=[Depends(_require_pricing_role)],
)
def get_product_pricing_insight(
    product_id: str,
    as_of_date: date | None = Query(default=None),
    interval: ForecastInterval = Query(default=ForecastInterval.DAILY),
    horizon_periods: int | None = Query(default=None, ge=1, le=90),
    lookback_periods: int | None = Query(default=None, ge=1, le=365),
    upward_adjustment_pct: Decimal | None = Query(default=None, gt=0, le=50),
    downward_adjustment_pct: Decimal | None = Query(default=None, gt=0, le=50),
    high_utilization_ratio: Decimal | None = Query(default=None, gt=0, le=100),
    low_utilization_ratio: Decimal | None = Query(default=None, ge=0, le=100),
    db: Session = Depends(get_db),
    pricing_service: PricingInsightsService = Depends(get_pricing_insights_service),
) -> ProductPricingInsight:
    """Return a read-only dynamic pricing insight for one product (super_admin only)."""
    if not is_valid_product_id(product_id):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Invalid product_id. Must be a canonical lowercase UUID.",
        )

    resolved_as_of = _resolve_as_of_date(as_of_date)
    config = _build_config(
        interval=interval,
        horizon_periods=horizon_periods,
        lookback_periods=lookback_periods,
        upward_adjustment_pct=upward_adjustment_pct,
        downward_adjustment_pct=downward_adjustment_pct,
        high_utilization_ratio=high_utilization_ratio,
        low_utilization_ratio=low_utilization_ratio,
    )
    try:
        return pricing_service.analyze_product(
            db,
            product_id,
            as_of_date=resolved_as_of,
            config=config,
        )
    except ForecastTargetNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Product not found.",
        ) from exc
    except ForecastValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
