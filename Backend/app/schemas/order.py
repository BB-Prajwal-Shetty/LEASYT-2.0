from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, field_validator

from app.models.order import OrderStatus, PaymentMethod
from app.models.payment import PaymentStatus

_MONEY_QUANTUM = Decimal("0.01")


class OrderCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    address_id: str = Field(..., min_length=1)
    payment_method: PaymentMethod
    coupon_code: str | None = Field(default=None, max_length=50)

    @field_validator("address_id")
    @classmethod
    def _validate_address_id(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("address_id must not be empty or whitespace")
        return stripped

    @field_validator("coupon_code", mode="before")
    @classmethod
    def _normalize_coupon_code(cls, value: object) -> object:
        if value is None:
            return None
        if isinstance(value, str):
            normalized = value.strip().upper()
            return normalized or None
        return value


class OrderItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: str
    product_id: str | None = None
    product_name: str = Field(
        validation_alias=AliasChoices("product_name", "product_name_snapshot")
    )
    product_sku: str = Field(
        validation_alias=AliasChoices("product_sku", "product_sku_snapshot")
    )
    category_name: str = Field(
        validation_alias=AliasChoices("category_name", "category_name_snapshot")
    )
    daily_rental_price: Decimal = Field(
        validation_alias=AliasChoices("daily_rental_price", "daily_rental_price_snapshot")
    )
    security_deposit: Decimal = Field(
        validation_alias=AliasChoices("security_deposit", "security_deposit_snapshot")
    )
    rental_start_date: date
    rental_duration_days: int
    rental_end_date: date
    quantity: int
    rental_subtotal: Decimal
    security_deposit_total: Decimal
    estimated_total: Decimal

    @field_validator(
        "daily_rental_price",
        "security_deposit",
        "rental_subtotal",
        "security_deposit_total",
        "estimated_total",
    )
    @classmethod
    def _quantize_money(cls, value: Decimal) -> Decimal:
        return value.quantize(_MONEY_QUANTUM, rounding=ROUND_HALF_UP)


class OrderAddressResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    recipient_name: str
    phone: str
    address_line_1: str
    address_line_2: str | None = None
    locality: str
    landmark: str | None = None
    postal_code: str
    city: str
    state: str


class OrderCreateResponse(BaseModel):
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
    items: list[OrderItemResponse]
    address: OrderAddressResponse
    payment_status: PaymentStatus | None = None
    created_at: datetime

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


class OrderSummaryResponse(BaseModel):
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
    item_count: int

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


class OrderListResponse(BaseModel):
    items: list[OrderSummaryResponse]
    total: int
    offset: int
    limit: int


class OrderStatusHistoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    previous_status: OrderStatus | None = None
    new_status: OrderStatus
    note: str | None = None
    changed_by_admin_id: str | None = None
    created_at: datetime


class OrderPaymentResponse(BaseModel):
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


class OrderDetailResponse(BaseModel):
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
    items: list[OrderItemResponse]
    address: OrderAddressResponse
    status_history: list[OrderStatusHistoryResponse]
    payments: list[OrderPaymentResponse]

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
