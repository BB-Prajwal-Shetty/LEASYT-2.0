from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.auth import _normalize_and_validate_email


class AdminLoginRequest(BaseModel):
    """Request schema for administrator login."""

    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=1, max_length=128)

    @field_validator("email", mode="before")
    @classmethod
    def validate_email(cls, value: object) -> str:
        return _normalize_and_validate_email(value)


class AdminTokenResponse(BaseModel):
    """Access token response payload for administrator authentication."""

    access_token: str
    token_type: str = "bearer"


class AdminUserResponse(BaseModel):
    """Public representation of an authenticated administrator account."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    full_name: str
    email: str
    is_active: bool
    roles: list[str] = Field(default_factory=list)
    last_login_at: datetime | None = None

    @field_validator("roles", mode="before")
    @classmethod
    def extract_role_names(cls, value: object) -> list[str]:
        if value is None:
            return []
        if isinstance(value, (str, bytes)) or not isinstance(
            value,
            (list, tuple, set, frozenset),
        ):
            raise ValueError("Roles must be a sequence of role names or role objects.")

        names: list[str] = []
        for item in value:
            if isinstance(item, str):
                normalized = item.strip()
                if normalized:
                    names.append(normalized)
            elif hasattr(item, "name") and isinstance(item.name, str):
                normalized = item.name.strip()
                if normalized:
                    names.append(normalized)
            else:
                raise ValueError("Invalid role entry.")

        return sorted(set(names))