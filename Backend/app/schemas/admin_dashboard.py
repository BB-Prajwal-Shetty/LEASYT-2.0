from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.order import OrderStatus

_MONEY_QUANTUM = Decimal("0.01")


def _quantize_money(value: Decimal) -> Decimal:
    return value.quantize(_MONEY_QUANTUM, rounding=ROUND_HALF_UP)


class AdminDashboardOverviewResponse(BaseModel):
    """High-level platform counts and period order count."""

    model_config = ConfigDict(from_attributes=True)

    total_customers: int
    total_products: int
    active_products: int
    inactive_products: int
    total_orders: int


class AdminDashboardOrderAnalyticsResponse(BaseModel):
    """Order counts across all OrderStatus enum values for the selected date range."""

    model_config = ConfigDict(from_attributes=True)

    counts_by_status: dict[OrderStatus, int]


class AdminDashboardRevenueAnalyticsResponse(BaseModel):
    """Actual INR payment and refund metrics recorded during the selected date range."""

    model_config = ConfigDict(from_attributes=True)

    currency: str = "INR"
    gross_successful_payments: Decimal
    completed_refunds: Decimal
    net_revenue: Decimal

    @field_validator(
        "gross_successful_payments",
        "completed_refunds",
        "net_revenue",
    )
    @classmethod
    def _quantize_revenue_fields(cls, value: Decimal) -> Decimal:
        return _quantize_money(value)


class AdminDashboardTopProductResponse(BaseModel):
    """Aggregated rental volume summary for a top-rented product."""

    model_config = ConfigDict(from_attributes=True)

    product_id: str | None = None
    product_name: str
    total_quantity_rented: int


class AdminDashboardInventoryAnalyticsResponse(BaseModel):
    """Aggregate inventory totals across all warehouse inventory records."""

    model_config = ConfigDict(from_attributes=True)

    total_quantity: int
    reserved_quantity: int
    available_quantity: int


class AdminDashboardDailyTrendResponse(BaseModel):
    """Daily order creation count and successful INR payment total."""

    model_config = ConfigDict(from_attributes=True)

    date: date
    order_count: int
    successful_payment_total: Decimal

    @field_validator("successful_payment_total")
    @classmethod
    def _quantize_payment_total(cls, value: Decimal) -> Decimal:
        return _quantize_money(value)


class AdminDashboardResponse(BaseModel):
    """Complete admin dashboard analytics payload."""

    model_config = ConfigDict(from_attributes=True)

    start_date: date
    end_date: date
    overview: AdminDashboardOverviewResponse
    order_analytics: AdminDashboardOrderAnalyticsResponse
    revenue_analytics: AdminDashboardRevenueAnalyticsResponse
    top_rented_products: list[AdminDashboardTopProductResponse] = Field(
        default_factory=list
    )
    inventory_analytics: AdminDashboardInventoryAnalyticsResponse
    daily_trends: list[AdminDashboardDailyTrendResponse] = Field(default_factory=list)