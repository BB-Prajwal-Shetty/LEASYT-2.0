from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.v1.admin_auth import require_admin_roles
from app.database.connection import get_db
from app.schemas.forecasting import (
    AdminCategoryForecastListResponse,
    AdminProductForecastListResponse,
    CategoryDemandForecast,
    ForecastInterval,
    ProductDemandForecast,
)
from app.services.ml.demand_aggregation import (
    ForecastTargetNotFoundError,
    ForecastValidationError,
    validate_as_of_date,
)
from app.services.ml.demand_forecasting import DemandForecastingService
from app.services.ml.similarity_engine import is_valid_product_id

router = APIRouter(prefix="/admin/forecasting", tags=["Admin Demand Forecasting"])

_require_forecasting_role = require_admin_roles("super_admin")


def get_demand_forecasting_service() -> DemandForecastingService:
    """Provide the read-only demand forecasting service."""
    return DemandForecastingService()


def _resolve_as_of_date(value: date | None) -> date:
    try:
        return validate_as_of_date(value)
    except ForecastValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


def _resolve_effective_horizon(
    interval: ForecastInterval,
    horizon_periods: int | None,
) -> int:
    if horizon_periods is not None:
        return horizon_periods
    return 7 if interval == ForecastInterval.DAILY else 4


@router.get(
    "/products",
    response_model=AdminProductForecastListResponse,
    dependencies=[Depends(_require_forecasting_role)],
)
def list_product_demand_forecasts(
    active_only: bool = Query(default=True),
    as_of_date: date | None = Query(default=None),
    interval: ForecastInterval = Query(default=ForecastInterval.DAILY),
    horizon_periods: int | None = Query(default=None, ge=1, le=90),
    lookback_periods: int | None = Query(default=None, ge=1, le=365),
    db: Session = Depends(get_db),
    forecasting_service: DemandForecastingService = Depends(get_demand_forecasting_service),
) -> AdminProductForecastListResponse:
    """Return read-only product demand forecasts across catalogue items (super_admin only)."""
    resolved_as_of = _resolve_as_of_date(as_of_date)
    try:
        items = forecasting_service.forecast_all_products(
            db,
            active_only=active_only,
            as_of_date=resolved_as_of,
            interval=interval,
            horizon_periods=horizon_periods,
            lookback_periods=lookback_periods,
        )
    except ForecastValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc

    return AdminProductForecastListResponse(
        items=items,
        total=len(items),
        as_of_date=resolved_as_of,
        interval=interval,
        horizon_periods=_resolve_effective_horizon(interval, horizon_periods),
    )


@router.get(
    "/products/{product_id}",
    response_model=ProductDemandForecast,
    dependencies=[Depends(_require_forecasting_role)],
)
def get_product_demand_forecast(
    product_id: str,
    as_of_date: date | None = Query(default=None),
    interval: ForecastInterval = Query(default=ForecastInterval.DAILY),
    horizon_periods: int | None = Query(default=None, ge=1, le=90),
    lookback_periods: int | None = Query(default=None, ge=1, le=365),
    db: Session = Depends(get_db),
    forecasting_service: DemandForecastingService = Depends(get_demand_forecasting_service),
) -> ProductDemandForecast:
    """Return a read-only historical demand summary and forecast for one product (super_admin only)."""
    if not is_valid_product_id(product_id):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Invalid product_id. Must be a canonical lowercase UUID.",
        )

    resolved_as_of = _resolve_as_of_date(as_of_date)
    try:
        return forecasting_service.forecast_product_demand(
            db,
            product_id,
            as_of_date=resolved_as_of,
            interval=interval,
            horizon_periods=horizon_periods,
            lookback_periods=lookback_periods,
        )
    except ForecastTargetNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Product not found.",
        ) from exc
    except ForecastValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


@router.get(
    "/categories",
    response_model=AdminCategoryForecastListResponse,
    dependencies=[Depends(_require_forecasting_role)],
)
def list_category_demand_forecasts(
    active_only: bool = Query(default=True),
    as_of_date: date | None = Query(default=None),
    interval: ForecastInterval = Query(default=ForecastInterval.DAILY),
    horizon_periods: int | None = Query(default=None, ge=1, le=90),
    lookback_periods: int | None = Query(default=None, ge=1, le=365),
    db: Session = Depends(get_db),
    forecasting_service: DemandForecastingService = Depends(get_demand_forecasting_service),
) -> AdminCategoryForecastListResponse:
    """Return read-only category demand forecasts across categories (super_admin only)."""
    resolved_as_of = _resolve_as_of_date(as_of_date)
    try:
        items = forecasting_service.forecast_all_categories(
            db,
            active_only=active_only,
            as_of_date=resolved_as_of,
            interval=interval,
            horizon_periods=horizon_periods,
            lookback_periods=lookback_periods,
        )
    except ForecastValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc

    return AdminCategoryForecastListResponse(
        items=items,
        total=len(items),
        as_of_date=resolved_as_of,
        interval=interval,
        horizon_periods=_resolve_effective_horizon(interval, horizon_periods),
    )


@router.get(
    "/categories/{category_id}",
    response_model=CategoryDemandForecast,
    dependencies=[Depends(_require_forecasting_role)],
)
def get_category_demand_forecast(
    category_id: str,
    as_of_date: date | None = Query(default=None),
    interval: ForecastInterval = Query(default=ForecastInterval.DAILY),
    horizon_periods: int | None = Query(default=None, ge=1, le=90),
    lookback_periods: int | None = Query(default=None, ge=1, le=365),
    db: Session = Depends(get_db),
    forecasting_service: DemandForecastingService = Depends(get_demand_forecasting_service),
) -> CategoryDemandForecast:
    """Return a read-only historical demand summary and forecast for one category (super_admin only)."""
    if not is_valid_product_id(category_id):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Invalid category_id. Must be a canonical lowercase UUID.",
        )

    resolved_as_of = _resolve_as_of_date(as_of_date)
    try:
        return forecasting_service.forecast_category_demand(
            db,
            category_id,
            as_of_date=resolved_as_of,
            interval=interval,
            horizon_periods=horizon_periods,
            lookback_periods=lookback_periods,
        )
    except ForecastTargetNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Category not found.",
        ) from exc
    except ForecastValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc