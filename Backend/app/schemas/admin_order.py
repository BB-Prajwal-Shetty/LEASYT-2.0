from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP

from pydantic import BaseModel, ConfigDict, Field, StrictStr, field_validator

from app.models.order import OrderStatus, PaymentMethod
from app.models.payment import PaymentStatus, RefundStatus
from app.schemas.order import (
    OrderAddressResponse,
    OrderItemResponse,
    OrderStatusHistoryResponse,
)

_MONEY_QUANTUM = Decimal("0.01")


class AdminOrderCustomerSummary(BaseModel):
    """Non-sensitive customer summary nested in admin order responses."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    full_name: str
    email: str
    phone: str | None = None
    is_active: bool


class AdminOrderPaymentResponse(BaseModel):
    """Admin-safe payment representation excluding provider and gateway references."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    payment_method: PaymentMethod
    status: PaymentStatus
    amount: Decimal
    currency: str
    created_at: datetime
    updated_at: datetime

    @field_validator("amount")
    @classmethod
    def _quantize_amount(cls, value: Decimal) -> Decimal:
        return value.quantize(_MONEY_QUANTUM, rounding=ROUND_HALF_UP)


class AdminOrderRefundResponse(BaseModel):
    """Admin-safe refund representation excluding external gateway references."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    payment_id: str | None = None
    amount: Decimal
    status: RefundStatus
    reason: str
    created_at: datetime
    updated_at: datetime

    @field_validator("amount")
    @classmethod
    def _quantize_amount(cls, value: Decimal) -> Decimal:
        return value.quantize(_MONEY_QUANTUM, rounding=ROUND_HALF_UP)


class AdminOrderSummaryResponse(BaseModel):
    """Paginated admin order summary."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    order_reference: str
    status: OrderStatus
    payment_method: PaymentMethod
    rental_subtotal: Decimal
    discount_amount: Decimal
    delivery_fee: Decimal
    security_deposit: Decimal
    estimated_total: Decimal
    coupon_code_snapshot: str | None = None
    created_at: datetime
    updated_at: datetime
    item_count: int
    customer: AdminOrderCustomerSummary

    @field_validator(
        "rental_subtotal",
        "discount_amount",
        "delivery_fee",
        "security_deposit",
        "estimated_total",
    )
    @classmethod
    def _quantize_money(cls, value: Decimal) -> Decimal:
        return value.quantize(_MONEY_QUANTUM, rounding=ROUND_HALF_UP)


class AdminOrderListResponse(BaseModel):
    """Paginated response envelope for admin order listings."""

    items: list[AdminOrderSummaryResponse]
    total: int
    offset: int
    limit: int


class AdminOrderDetailResponse(BaseModel):
    """Full admin order detail including customer, items, address, payments, refunds, and history."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    order_reference: str
    status: OrderStatus
    payment_method: PaymentMethod
    rental_subtotal: Decimal
    discount_amount: Decimal
    delivery_fee: Decimal
    security_deposit: Decimal
    estimated_total: Decimal
    coupon_code_snapshot: str | None = None
    created_at: datetime
    updated_at: datetime
    customer: AdminOrderCustomerSummary
    items: list[OrderItemResponse]
    address: OrderAddressResponse | None = None
    status_history: list[OrderStatusHistoryResponse]
    payments: list[AdminOrderPaymentResponse]
    refunds: list[AdminOrderRefundResponse] = Field(default_factory=list)

    @field_validator(
        "rental_subtotal",
        "discount_amount",
        "delivery_fee",
        "security_deposit",
        "estimated_total",
    )
    @classmethod
    def _quantize_money(cls, value: Decimal) -> Decimal:
        return value.quantize(_MONEY_QUANTUM, rounding=ROUND_HALF_UP)


class AdminOrderStatusUpdateRequest(BaseModel):
    """Request schema for authorized admin order status transitions."""

    model_config = ConfigDict(extra="forbid")

    status: OrderStatus
    note: StrictStr | None = Field(default=None, max_length=1000)

    @field_validator("note")
    @classmethod
    def _normalize_note(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None