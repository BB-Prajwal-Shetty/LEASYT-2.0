from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from pydantic import BaseModel, ConfigDict, Field, StrictInt, field_validator, model_validator

from app.models.cart import CartStatus

_MONEY_QUANTUM = Decimal("0.01")


class CartItemCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: str = Field(..., min_length=1)
    rental_start_date: date
    rental_duration_days: StrictInt = Field(..., ge=1, le=30)
    quantity: StrictInt = Field(default=1, ge=1, le=10)

    @field_validator("product_id")
    @classmethod
    def _validate_product_id(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("product_id must not be empty or whitespace")
        return stripped


class CartItemUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    quantity: StrictInt | None = Field(default=None, ge=1, le=10)
    rental_start_date: date | None = None
    rental_duration_days: StrictInt | None = Field(default=None, ge=1, le=30)

    @model_validator(mode="before")
    @classmethod
    def _reject_empty_or_null_fields(cls, data: object) -> object:
        if isinstance(data, dict):
            if not data:
                raise ValueError("At least one field must be provided for update")
            for field_name in ("quantity", "rental_start_date", "rental_duration_days"):
                if field_name in data and data[field_name] is None:
                    raise ValueError(f"{field_name} cannot be null")
        return data


class CartProductSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    slug: str
    daily_rental_price: Decimal
    security_deposit: Decimal

    @field_validator("daily_rental_price", "security_deposit")
    @classmethod
    def _quantize_money(cls, value: Decimal) -> Decimal:
        return value.quantize(_MONEY_QUANTUM, rounding=ROUND_HALF_UP)


class CartItemResponse(BaseModel):
    id: str
    product: CartProductSummary
    rental_start_date: date
    rental_duration_days: int
    quantity: int
    rental_subtotal: Decimal
    security_deposit_total: Decimal
    estimated_total: Decimal


class CartResponse(BaseModel):
    id: str
    status: CartStatus
    items: list[CartItemResponse]
    item_count: int
    rental_subtotal: Decimal
    security_deposit_total: Decimal
    estimated_total: Decimal