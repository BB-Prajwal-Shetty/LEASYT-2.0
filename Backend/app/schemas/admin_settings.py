from decimal import Decimal, ROUND_HALF_UP

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    StrictStr,
    field_validator,
    model_validator,
)

from app.schemas.auth import _normalize_and_validate_email

_MONEY_QUANTUM = Decimal("0.01")


def _quantize_money(value: Decimal) -> Decimal:
    return value.quantize(_MONEY_QUANTUM, rounding=ROUND_HALF_UP)


def _strip_required_str(value: object, field_name: str) -> object:
    if not isinstance(value, str):
        return value
    stripped = value.strip()
    if not stripped:
        raise ValueError(f"{field_name} must not be empty or whitespace.")
    return stripped


def _reject_bool_for_decimal(value: object) -> object:
    if isinstance(value, bool):
        raise ValueError("Monetary fields cannot be boolean.")
    return value


class StoreSettingsUpdateRequest(BaseModel):
    """Complete PUT payload for updating singleton store settings."""

    model_config = ConfigDict(extra="forbid")

    store_name: StrictStr = Field(..., min_length=1, max_length=150)
    support_email: StrictStr = Field(..., min_length=3, max_length=255)
    support_phone: StrictStr = Field(..., min_length=1, max_length=20)
    location: StrictStr = Field(..., min_length=1, max_length=150)

    @field_validator("store_name", mode="before")
    @classmethod
    def _validate_store_name(cls, value: object) -> object:
        return _strip_required_str(value, "store_name")

    @field_validator("support_email", mode="before")
    @classmethod
    def _validate_support_email(cls, value: object) -> str:
        return _normalize_and_validate_email(value)

    @field_validator("support_phone", mode="before")
    @classmethod
    def _validate_support_phone(cls, value: object) -> object:
        return _strip_required_str(value, "support_phone")

    @field_validator("location", mode="before")
    @classmethod
    def _validate_location(cls, value: object) -> object:
        return _strip_required_str(value, "location")


class StoreSettingsResponse(BaseModel):
    """Admin representation of store settings without internal singleton keys."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    store_name: str
    support_email: str
    support_phone: str
    location: str


class DeliverySettingsUpdateRequest(BaseModel):
    """Complete PUT payload for updating singleton delivery settings."""

    model_config = ConfigDict(extra="forbid")

    service_area: StrictStr = Field(..., min_length=1, max_length=150)
    estimated_delivery_days: StrictInt = Field(..., ge=1, le=30)
    delivery_fee: Decimal = Field(
        ...,
        ge=Decimal("0.00"),
        max_digits=10,
        decimal_places=2,
    )
    free_delivery_threshold: Decimal = Field(
        ...,
        ge=Decimal("0.00"),
        max_digits=10,
        decimal_places=2,
    )

    @field_validator("service_area", mode="before")
    @classmethod
    def _validate_service_area(cls, value: object) -> object:
        return _strip_required_str(value, "service_area")

    @field_validator("delivery_fee", "free_delivery_threshold", mode="before")
    @classmethod
    def _reject_boolean_money(cls, value: object) -> object:
        return _reject_bool_for_decimal(value)

    @field_validator("delivery_fee", "free_delivery_threshold", mode="after")
    @classmethod
    def _quantize_input_money(cls, value: Decimal) -> Decimal:
        return _quantize_money(value)


class DeliverySettingsResponse(BaseModel):
    """Admin representation of delivery settings without internal singleton keys."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    service_area: str
    estimated_delivery_days: int
    delivery_fee: Decimal
    free_delivery_threshold: Decimal

    @field_validator("delivery_fee", "free_delivery_threshold", mode="after")
    @classmethod
    def _quantize_response_money(cls, value: Decimal) -> Decimal:
        return _quantize_money(value)


class RentalSettingsUpdateRequest(BaseModel):
    """Complete PUT payload for updating singleton rental duration settings."""

    model_config = ConfigDict(extra="forbid")

    min_rental_days: StrictInt = Field(..., ge=1, le=30)
    max_rental_days: StrictInt = Field(..., ge=1, le=30)

    @model_validator(mode="after")
    def _validate_day_bounds(self) -> "RentalSettingsUpdateRequest":
        if self.max_rental_days < self.min_rental_days:
            raise ValueError("max_rental_days cannot be less than min_rental_days.")
        return self


class RentalSettingsResponse(BaseModel):
    """Admin representation of rental settings without internal singleton keys."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    min_rental_days: int
    max_rental_days: int


class CategoryDepositSettingUpdateRequest(BaseModel):
    """PUT payload for creating or updating a category security deposit setting."""

    model_config = ConfigDict(extra="forbid")

    security_deposit: Decimal = Field(
        ...,
        ge=Decimal("0.00"),
        max_digits=10,
        decimal_places=2,
    )

    @field_validator("security_deposit", mode="before")
    @classmethod
    def _reject_boolean_deposit(cls, value: object) -> object:
        return _reject_bool_for_decimal(value)

    @field_validator("security_deposit", mode="after")
    @classmethod
    def _quantize_input_deposit(cls, value: Decimal) -> Decimal:
        return _quantize_money(value)


class CategoryDepositSettingResponse(BaseModel):
    """Admin representation of a category deposit setting."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    category_id: str
    security_deposit: Decimal

    @field_validator("security_deposit", mode="after")
    @classmethod
    def _quantize_response_deposit(cls, value: Decimal) -> Decimal:
        return _quantize_money(value)


class CategoryDepositListResponse(BaseModel):
    """List wrapper for configured category deposit settings."""

    items: list[CategoryDepositSettingResponse]


class NotificationPreferenceUpdateRequest(BaseModel):
    """Complete PUT payload for updating the authenticated admin's preferences."""

    model_config = ConfigDict(extra="forbid")

    notify_new_orders: StrictBool
    notify_customer_requests: StrictBool


class NotificationPreferenceResponse(BaseModel):
    """Admin representation of notification preferences for one administrator."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    admin_user_id: str
    notify_new_orders: bool
    notify_customer_requests: bool