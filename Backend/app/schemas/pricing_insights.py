from __future__ import annotations

from datetime import date
from decimal import Decimal, InvalidOperation
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.forecasting import (
    ForecastInterval,
    ForecastMethod,
    ForecastStatus,
    _validate_strict_int,
)


class PricingInsightType(str, Enum):
    """Advisory rental price review classification."""

    PRICE_REVIEW_UPWARD = "PRICE_REVIEW_UPWARD"
    PRICE_REVIEW_DOWNWARD = "PRICE_REVIEW_DOWNWARD"
    PRICE_MAINTAIN = "PRICE_MAINTAIN"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"


def _validate_strict_decimal(
    value: Any,
    *,
    field_name: str,
    minimum: Decimal,
    maximum: Decimal,
    strictly_greater_than_min: bool = False,
) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (int, float, str, Decimal)):
        raise ValueError(f"{field_name} must be a valid numeric value.")
    try:
        parsed = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"{field_name} must be a valid finite decimal.") from exc

    if not parsed.is_finite():
        raise ValueError(f"{field_name} must be a finite decimal.")
    if strictly_greater_than_min:
        if parsed <= minimum or parsed > maximum:
            raise ValueError(f"{field_name} must be > {minimum} and <= {maximum}.")
    else:
        if parsed < minimum or parsed > maximum:
            raise ValueError(f"{field_name} must be between {minimum} and {maximum}.")
    return parsed


class PricingInsightConfig(BaseModel):
    """Validated configuration governing demand-to-stock thresholds and adjustment caps."""

    forecast_interval: ForecastInterval = ForecastInterval.DAILY
    horizon_periods: int = 7
    lookback_periods: int = 28
    # Trigger upward review when forecasted horizon demand >= 100% of current unreserved stock.
    high_utilization_ratio: Decimal = Decimal("1.00")
    # Trigger downward review when forecasted horizon demand <= 25% of current unreserved stock.
    low_utilization_ratio: Decimal = Decimal("0.25")
    # Minimum forecasted units required before recommending an upward review (avoids sparse noise).
    min_upward_demand_units: Decimal = Decimal("3.00")
    # Require at least 2 unreserved units before treating stock as excess for downward review.
    downward_min_available_stock: int = 2
    # Conservative default review suggestion (+/-10%) bounded by configurable safety caps.
    upward_adjustment_pct: Decimal = Decimal("10.00")
    max_upward_adjustment_pct: Decimal = Decimal("15.00")
    downward_adjustment_pct: Decimal = Decimal("10.00")
    max_downward_adjustment_pct: Decimal = Decimal("20.00")
    min_suggested_price: Decimal = Decimal("1.00")

    @field_validator("horizon_periods", mode="before")
    @classmethod
    def validate_horizon_periods(cls, value: Any) -> int:
        return _validate_strict_int(value, field_name="horizon_periods", minimum=1, maximum=90)

    @field_validator("lookback_periods", mode="before")
    @classmethod
    def validate_lookback_periods(cls, value: Any) -> int:
        return _validate_strict_int(value, field_name="lookback_periods", minimum=1, maximum=365)

    @field_validator("downward_min_available_stock", mode="before")
    @classmethod
    def validate_downward_min_available_stock(cls, value: Any) -> int:
        return _validate_strict_int(
            value, field_name="downward_min_available_stock", minimum=1, maximum=10000
        )

    @field_validator("high_utilization_ratio", mode="before")
    @classmethod
    def validate_high_utilization_ratio(cls, value: Any) -> Decimal:
        return _validate_strict_decimal(
            value,
            field_name="high_utilization_ratio",
            minimum=Decimal("0.00"),
            maximum=Decimal("100.00"),
            strictly_greater_than_min=True,
        )

    @field_validator("low_utilization_ratio", mode="before")
    @classmethod
    def validate_low_utilization_ratio(cls, value: Any) -> Decimal:
        return _validate_strict_decimal(
            value,
            field_name="low_utilization_ratio",
            minimum=Decimal("0.00"),
            maximum=Decimal("100.00"),
        )

    @field_validator("min_upward_demand_units", mode="before")
    @classmethod
    def validate_min_upward_demand_units(cls, value: Any) -> Decimal:
        return _validate_strict_decimal(
            value,
            field_name="min_upward_demand_units",
            minimum=Decimal("0.00"),
            maximum=Decimal("100000.00"),
            strictly_greater_than_min=True,
        )

    @field_validator(
        "upward_adjustment_pct",
        "max_upward_adjustment_pct",
        "downward_adjustment_pct",
        "max_downward_adjustment_pct",
        mode="before",
    )
    @classmethod
    def validate_adjustment_percentages(cls, value: Any, info: Any) -> Decimal:
        return _validate_strict_decimal(
            value,
            field_name=info.field_name,
            minimum=Decimal("0.00"),
            maximum=Decimal("50.00"),
            strictly_greater_than_min=True,
        )

    @field_validator("min_suggested_price", mode="before")
    @classmethod
    def validate_min_suggested_price(cls, value: Any) -> Decimal:
        return _validate_strict_decimal(
            value,
            field_name="min_suggested_price",
            minimum=Decimal("0.00"),
            maximum=Decimal("1000000.00"),
        )

    @model_validator(mode="after")
    def validate_threshold_relationships(self) -> "PricingInsightConfig":
        if self.low_utilization_ratio >= self.high_utilization_ratio:
            raise ValueError("low_utilization_ratio must be less than high_utilization_ratio.")
        if self.upward_adjustment_pct > self.max_upward_adjustment_pct:
            raise ValueError("upward_adjustment_pct cannot exceed max_upward_adjustment_pct.")
        if self.downward_adjustment_pct > self.max_downward_adjustment_pct:
            raise ValueError("downward_adjustment_pct cannot exceed max_downward_adjustment_pct.")
        return self


class PricingFactor(BaseModel):
    """Single factual input factor that influenced a pricing insight."""

    factor: str
    observed_value: str
    threshold: str | None = None
    impact: str


class ProductPricingInsight(BaseModel):
    """Read-only, explainable pricing review insight for one rental product."""

    product_id: str
    product_name: str
    category_id: str
    category_name: str
    is_active: bool
    insight: PricingInsightType
    is_advisory_only: bool = True
    price_modified: bool = False
    current_daily_price: Decimal | None = None
    suggested_daily_price: Decimal | None = None
    suggested_change_pct: Decimal | None = None
    as_of_date: date
    forecast_interval: ForecastInterval
    forecast_horizon_periods: int = Field(ge=1)
    forecast_status: ForecastStatus | None = None
    forecast_method: ForecastMethod | None = None
    historical_units_demanded: int | None = Field(default=None, ge=0)
    historical_orders: int | None = Field(default=None, ge=0)
    forecasted_demand_units: float | None = Field(default=None, ge=0.0)
    current_available_stock: int | None = Field(default=None, ge=0)
    demand_to_stock_ratio: Decimal | None = Field(default=None, ge=Decimal("0.00"))
    influencing_factors: list[PricingFactor] = Field(default_factory=list)
    explanation: str
    advisory_note: str

    @field_validator(
        "current_daily_price",
        "suggested_daily_price",
        "suggested_change_pct",
        "demand_to_stock_ratio",
        mode="after",
    )
    @classmethod
    def quantize_decimal_fields(cls, value: Decimal | None) -> Decimal | None:
        if value is None:
            return None
        return value.quantize(Decimal("0.01"))


class AdminPricingInsightListResponse(BaseModel):
    """Admin response envelope listing pricing insights across products."""

    items: list[ProductPricingInsight] = Field(default_factory=list)
    total: int = Field(ge=0)
    as_of_date: date
    interval: ForecastInterval
    horizon_periods: int = Field(ge=1)