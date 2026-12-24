from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.address import AddressResponse
from app.schemas.order import OrderSummaryResponse


class AdminCustomerSummaryResponse(BaseModel):
    """Non-sensitive customer summary for admin listings."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    full_name: str
    email: str
    phone: str | None = None
    is_active: bool
    email_verified: bool
    created_at: datetime
    updated_at: datetime
    order_count: int = 0


class AdminCustomerListResponse(BaseModel):
    """Paginated response envelope for admin customer listings."""

    items: list[AdminCustomerSummaryResponse]
    total: int
    offset: int
    limit: int


class AdminCustomerDetailResponse(BaseModel):
    """Detailed admin customer view including saved addresses and recent order summaries."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    full_name: str
    email: str
    phone: str | None = None
    is_active: bool
    email_verified: bool
    created_at: datetime
    updated_at: datetime
    order_count: int = 0
    addresses: list[AddressResponse] = Field(default_factory=list)
    orders: list[OrderSummaryResponse] = Field(default_factory=list)
