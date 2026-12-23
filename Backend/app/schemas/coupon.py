from decimal import Decimal, ROUND_HALF_UP

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.coupon import DiscountType

_MONEY_QUANTUM = Decimal("0.01")


class CouponValidateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(..., min_length=1, max_length=50)

    @field_validator("code")
    @classmethod
    def _normalize_code(cls, value: str) -> str:
        normalized = value.strip().upper()
        if not normalized:
            raise ValueError("Coupon code must not be empty or whitespace")
        return normalized


class CouponValidateResponse(BaseModel):
    code: str
    discount_type: DiscountType
    discount_value: Decimal
    rental_subtotal: Decimal
    discount_amount: Decimal
    discounted_rental_subtotal: Decimal
    security_deposit_total: Decimal
    estimated_total: Decimal
    message: str

    @field_validator(
        "discount_value",
        "rental_subtotal",
        "discount_amount",
        "discounted_rental_subtotal",
        "security_deposit_total",
        "estimated_total",
    )
    @classmethod
    def _quantize_money(cls, value: Decimal) -> Decimal:
        return value.quantize(_MONEY_QUANTUM, rounding=ROUND_HALF_UP)