import re
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

_EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _normalize_and_validate_email(value: object) -> str:
    """Strip, lowercase, and validate basic email format."""
    if not isinstance(value, str):
        raise ValueError("Email must be a string.")
    normalized = value.strip().lower()
    if not normalized or len(normalized) > 255 or not _EMAIL_PATTERN.match(normalized):
        raise ValueError("Invalid email address.")
    return normalized


class RegisterRequest(BaseModel):
    """Request schema for customer registration."""

    full_name: str = Field(..., min_length=1, max_length=150)
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=8, max_length=128)
    phone: str | None = Field(default=None, max_length=20)

    @field_validator("full_name", mode="before")
    @classmethod
    def validate_full_name(cls, value: object) -> str:
        if not isinstance(value, str):
            raise ValueError("Full name must be a string.")
        normalized = value.strip()
        if not normalized:
            raise ValueError("Full name cannot be empty.")
        if len(normalized) > 150:
            raise ValueError("Full name must not exceed 150 characters.")
        return normalized

    @field_validator("email", mode="before")
    @classmethod
    def validate_email(cls, value: object) -> str:
        return _normalize_and_validate_email(value)

    @field_validator("phone", mode="before")
    @classmethod
    def validate_phone(cls, value: object) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("Phone must be a string.")
        normalized = value.strip()
        if not normalized:
            raise ValueError("Phone cannot be empty when provided.")
        if len(normalized) > 20:
            raise ValueError("Phone must not exceed 20 characters.")
        return normalized


class LoginRequest(BaseModel):
    """Request schema for account login."""

    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=1, max_length=128)

    @field_validator("email", mode="before")
    @classmethod
    def validate_email(cls, value: object) -> str:
        return _normalize_and_validate_email(value)


class UserResponse(BaseModel):
    """Public representation of a customer account."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    full_name: str
    email: str
    phone: str | None = None
    is_active: bool
    email_verified: bool
    created_at: datetime


class TokenResponse(BaseModel):
    """Access token response payload."""

    access_token: str
    token_type: str = "bearer"