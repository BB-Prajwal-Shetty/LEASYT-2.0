from datetime import datetime
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    StrictInt,
    StrictStr,
    field_validator,
    model_validator,
)

from app.models.customer_request import (
    CustomerRequestStatus,
    CustomerRequestType,
)


class CustomerRequestCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_type: CustomerRequestType
    reason: StrictStr
    requested_extension_days: StrictInt | None = None

    @field_validator("reason")
    @classmethod
    def validate_reason(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Reason cannot be empty.")
        if len(normalized) > 2000:
            raise ValueError("Reason cannot exceed 2000 characters.")
        return normalized

    @model_validator(mode="after")
    def validate_extension_days(self):
        if self.request_type == CustomerRequestType.EXTENSION:
            if self.requested_extension_days is None:
                raise ValueError(
                    "Extension requests must include requested_extension_days."
                )
            if not 1 <= self.requested_extension_days <= 30:
                raise ValueError(
                    "Requested extension days must be between 1 and 30."
                )
        elif self.requested_extension_days is not None:
            raise ValueError(
                "Extension days are only allowed for extension requests."
            )

        return self


class CustomerRequestReview(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["approved", "rejected"]
    admin_response: StrictStr | None = None

    @field_validator("admin_response")
    @classmethod
    def validate_admin_response(cls, value: str | None) -> str | None:
        if value is None:
            return None

        normalized = value.strip()
        if not normalized:
            return None
        if len(normalized) > 2000:
            raise ValueError("Admin response cannot exceed 2000 characters.")

        return normalized

    @model_validator(mode="after")
    def require_rejection_explanation(self):
        if self.decision == "rejected" and not self.admin_response:
            raise ValueError(
                "An explanation is required when rejecting a request."
            )
        return self


class CustomerRequestResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    order_id: str
    request_type: CustomerRequestType
    status: CustomerRequestStatus
    reason: str
    requested_extension_days: int | None = None
    admin_response: str | None = None
    reviewed_by_admin_id: str | None = None
    reviewed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class CustomerRequestListResponse(BaseModel):
    items: list[CustomerRequestResponse]
    total: int
    offset: int
    limit: int