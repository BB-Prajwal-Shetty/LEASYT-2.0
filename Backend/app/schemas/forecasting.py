from __future__ import annotations

from datetime import date
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator


class ForecastInterval(str, Enum):
    """Supported aggregation and forecasting time bucket intervals."""

    DAILY = "daily"
    WEEKLY = "weekly"


class ForecastStatus(str, Enum):
    """Outcome status of a demand forecast calculation."""

    OK = "ok"
    INSUFFICIENT_DATA = "insufficient_data"


class ForecastMethod(str, Enum):
    """Forecasting baseline method used for a prediction."""

    TRAILING_MOVING_AVERAGE = "trailing_moving_average"
    SEASONAL_NAIVE_WEEKLY = "seasonal_naive_weekly"
    INSUFFICIENT_DATA = "insufficient_data"


class ForecastDataSource(str, Enum):
    """Origin of the demand history used to produce a forecast."""

    DATABASE_HISTORY = "database_history"


class InventoryPlanningSignal(str, Enum):
    """Read-only advisory indicator comparing forecasted demand to current net stock."""

    PLAN_ADDITIONAL_STOCK = "plan_additional_stock"
    SUFFICIENT_CURRENT_STOCK = "sufficient_current_stock"
    INSUFFICIENT_DATA = "insufficient_data"
    UNKNOWN_STOCK = "unknown_stock"


def _validate_strict_int(value: Any, *, field_name: str, minimum: int, maximum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{field_name} must be an integer.")
    if value < minimum or value > maximum:
        raise ValueError(f"{field_name} must be between {minimum} and {maximum}.")
    return value


class ForecastConfig(BaseModel):
    """Validated configuration controlling lookback, horizon, and sufficiency rules."""

    interval: ForecastInterval = ForecastInterval.DAILY
    horizon_periods: int = 7
    lookback_periods: int = 28
    moving_average_window: int = 7
    min_history_periods: int = 14
    min_non_zero_periods: int = 3
    min_total_units: int = 3

    @field_validator("horizon_periods", mode="before")
    @classmethod
    def validate_horizon_periods(cls, value: Any) -> int:
        return _validate_strict_int(value, field_name="horizon_periods", minimum=1, maximum=90)

    @field_validator("lookback_periods", mode="before")
    @classmethod
    def validate_lookback_periods(cls, value: Any) -> int:
        return _validate_strict_int(value, field_name="lookback_periods", minimum=1, maximum=365)

    @field_validator("moving_average_window", mode="before")
    @classmethod
    def validate_moving_average_window(cls, value: Any) -> int:
        return _validate_strict_int(
            value, field_name="moving_average_window", minimum=1, maximum=365
        )

    @field_validator("min_history_periods", mode="before")
    @classmethod
    def validate_min_history_periods(cls, value: Any) -> int:
        return _validate_strict_int(
            value, field_name="min_history_periods", minimum=1, maximum=365
        )

    @field_validator("min_non_zero_periods", mode="before")
    @classmethod
    def validate_min_non_zero_periods(cls, value: Any) -> int:
        return _validate_strict_int(
            value, field_name="min_non_zero_periods", minimum=1, maximum=365
        )

    @field_validator("min_total_units", mode="before")
    @classmethod
    def validate_min_total_units(cls, value: Any) -> int:
        return _validate_strict_int(value, field_name="min_total_units", minimum=1, maximum=100000)

    @model_validator(mode="after")
    def validate_configuration(self) -> "ForecastConfig":
        if self.moving_average_window > self.lookback_periods:
            raise ValueError(
                "moving_average_window cannot exceed lookback_periods."
            )

        if self.min_history_periods > self.lookback_periods:
            raise ValueError(
                "min_history_periods cannot exceed lookback_periods."
            )

        if self.min_non_zero_periods > self.lookback_periods:
            raise ValueError(
                "min_non_zero_periods cannot exceed lookback_periods."
            )

        return self


class HistoricalDemandPoint(BaseModel):
    """Aggregated historical demand for one continuous daily or weekly bucket."""

    period_start: date
    period_end: date
    units_demanded: int = Field(ge=0)
    order_count: int = Field(ge=0)


class ForecastPeriodPoint(BaseModel):
    """Forecasted rental demand for one future daily or weekly bucket."""

    period_start: date
    period_end: date
    predicted_demand: float = Field(ge=0.0)


class ProductDemandForecast(BaseModel):
    """Product-level historical demand summary and baseline forecast."""

    product_id: str
    product_name: str
    category_id: str
    category_name: str
    is_active: bool
    as_of_date: date
    history_start_date: date
    history_end_date: date
    interval: ForecastInterval
    horizon_periods: int = Field(ge=1)
    status: ForecastStatus
    method: ForecastMethod
    data_source: ForecastDataSource = ForecastDataSource.DATABASE_HISTORY
    is_simulated: bool = False
    is_sufficient_data: bool
    insufficiency_reason: str | None = None
    history_periods: int = Field(ge=0)
    non_zero_periods: int = Field(ge=0)
    total_units_demanded: int = Field(ge=0)
    total_orders: int = Field(ge=0)
    historical_mean_per_period: float = Field(ge=0.0)
    total_predicted_demand: float | None = Field(default=None, ge=0.0)
    average_predicted_demand_per_period: float | None = Field(default=None, ge=0.0)
    current_available_stock: int | None = Field(default=None, ge=0)
    planning_signal: InventoryPlanningSignal
    historical_series: list[HistoricalDemandPoint] = Field(default_factory=list)
    forecast_periods: list[ForecastPeriodPoint] = Field(default_factory=list)


class CategoryDemandForecast(BaseModel):
    """Category-level historical demand summary and baseline forecast."""

    category_id: str
    category_name: str
    category_slug: str
    is_active: bool
    as_of_date: date
    history_start_date: date
    history_end_date: date
    interval: ForecastInterval
    horizon_periods: int = Field(ge=1)
    status: ForecastStatus
    method: ForecastMethod
    data_source: ForecastDataSource = ForecastDataSource.DATABASE_HISTORY
    is_simulated: bool = False
    is_sufficient_data: bool
    insufficiency_reason: str | None = None
    history_periods: int = Field(ge=0)
    non_zero_periods: int = Field(ge=0)
    total_units_demanded: int = Field(ge=0)
    total_orders: int = Field(ge=0)
    historical_mean_per_period: float = Field(ge=0.0)
    total_predicted_demand: float | None = Field(default=None, ge=0.0)
    average_predicted_demand_per_period: float | None = Field(default=None, ge=0.0)
    historical_series: list[HistoricalDemandPoint] = Field(default_factory=list)
    forecast_periods: list[ForecastPeriodPoint] = Field(default_factory=list)


class AdminProductForecastListResponse(BaseModel):
    """Admin response envelope listing product demand forecasts."""

    items: list[ProductDemandForecast] = Field(default_factory=list)
    total: int = Field(ge=0)
    as_of_date: date
    interval: ForecastInterval
    horizon_periods: int = Field(ge=1)


class AdminCategoryForecastListResponse(BaseModel):
    """Admin response envelope listing category demand forecasts."""

    items: list[CategoryDemandForecast] = Field(default_factory=list)
    total: int = Field(ge=0)
    as_of_date: date
    interval: ForecastInterval
    horizon_periods: int = Field(ge=1)