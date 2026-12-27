from datetime import datetime

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictStr,
    field_validator,
    model_validator,
)

_NON_NULLABLE_UPDATE_FIELDS = (
    "full_name",
    "phone",
    "address_line_1",
    "locality",
    "city",
    "state",
    "postal_code",
    "is_default",
)


def _normalize_required_str(value: object) -> object:
    if not isinstance(value, str):
        return value
    stripped = value.strip()
    if not stripped:
        raise ValueError("Field must not be empty or whitespace")
    return stripped


def _normalize_optional_str(value: object) -> object:
    if value is None:
        return None
    if not isinstance(value, str):
        return value
    stripped = value.strip()
    return stripped or None


class AddressCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: StrictStr = Field(..., min_length=1, max_length=150)
    phone: StrictStr = Field(..., min_length=1, max_length=20)
    address_line_1: StrictStr = Field(..., min_length=1, max_length=255)
    address_line_2: StrictStr | None = Field(default=None, max_length=255)
    locality: StrictStr = Field(..., min_length=1, max_length=150)
    landmark: StrictStr | None = Field(default=None, max_length=150)
    city: StrictStr = Field(..., min_length=1, max_length=100)
    state: StrictStr = Field(..., min_length=1, max_length=100)
    postal_code: StrictStr = Field(
        ...,
        min_length=6,
        max_length=6,
        pattern=r"^[0-9]{6}$",
    )
    is_default: StrictBool = False

    @field_validator(
        "full_name",
        "phone",
        "address_line_1",
        "locality",
        "city",
        "state",
        "postal_code",
        mode="before",
    )
    @classmethod
    def _validate_required_strings(cls, value: object) -> object:
        return _normalize_required_str(value)

    @field_validator("address_line_2", "landmark", mode="before")
    @classmethod
    def _validate_optional_strings(cls, value: object) -> object:
        return _normalize_optional_str(value)


class AddressUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: StrictStr | None = Field(default=None, min_length=1, max_length=150)
    phone: StrictStr | None = Field(default=None, min_length=1, max_length=20)
    address_line_1: StrictStr | None = Field(default=None, min_length=1, max_length=255)
    address_line_2: StrictStr | None = Field(default=None, max_length=255)
    locality: StrictStr | None = Field(default=None, min_length=1, max_length=150)
    landmark: StrictStr | None = Field(default=None, max_length=150)
    city: StrictStr | None = Field(default=None, min_length=1, max_length=100)
    state: StrictStr | None = Field(default=None, min_length=1, max_length=100)
    postal_code: StrictStr | None = Field(
        default=None,
        min_length=6,
        max_length=6,
        pattern=r"^[0-9]{6}$",
    )
    is_default: StrictBool | None = None

    @model_validator(mode="before")
    @classmethod
    def _reject_empty_or_invalid_nulls(cls, data: object) -> object:
        if isinstance(data, dict):
            if not data:
                raise ValueError("At least one field must be provided for update")
            for field_name in _NON_NULLABLE_UPDATE_FIELDS:
                if field_name in data and data[field_name] is None:
                    raise ValueError(f"{field_name} cannot be null")
        return data

    @field_validator(
        "full_name",
        "phone",
        "address_line_1",
        "locality",
        "city",
        "state",
        "postal_code",
        mode="before",
    )
    @classmethod
    def _validate_required_strings(cls, value: object) -> object:
        if value is None:
            return None
        return _normalize_required_str(value)

    @field_validator("address_line_2", "landmark", mode="before")
    @classmethod
    def _validate_optional_strings(cls, value: object) -> object:
        return _normalize_optional_str(value)


class AddressResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    full_name: str
    phone: str
    address_line_1: str
    address_line_2: str | None = None
    locality: str
    landmark: str | None = None
    city: str
    state: str
    postal_code: str
    is_default: bool
    created_at: datetime
    updated_at: datetime