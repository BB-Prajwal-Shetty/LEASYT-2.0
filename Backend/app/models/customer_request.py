from datetime import datetime
from enum import Enum
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum as SAEnum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from app.database.base import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.admin import AdminUser
    from app.models.order import Order
    from app.models.user import User


class CustomerRequestType(str, Enum):
    """Types of post-order requests a customer can submit."""

    CANCELLATION = "cancellation"
    EXTENSION = "extension"
    RETURN = "return"


class CustomerRequestStatus(str, Enum):
    """Review lifecycle status for a customer request (separate from OrderStatus)."""

    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    COMPLETED = "completed"


CUSTOMER_REQUEST_TYPE_VALUES = tuple(t.value for t in CustomerRequestType)
CUSTOMER_REQUEST_STATUS_VALUES = tuple(s.value for s in CustomerRequestStatus)


class CustomerRequest(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Customer-submitted cancellation, extension, or return request for an order."""

    __tablename__ = "customer_requests"
    __table_args__ = (
        Index("ix_customer_requests_order_id_status", "order_id", "status"),
        CheckConstraint(
            f"request_type IN {CUSTOMER_REQUEST_TYPE_VALUES}",
            name="ck_customer_requests_type_valid",
        ),
        CheckConstraint(
            f"status IN {CUSTOMER_REQUEST_STATUS_VALUES}",
            name="ck_customer_requests_status_valid",
        ),
        CheckConstraint("reason <> ''", name="ck_customer_requests_reason_not_empty"),
        CheckConstraint(
            "requested_extension_days IS NULL OR "
            "(requested_extension_days >= 1 AND requested_extension_days <= 30)",
            name="ck_customer_requests_extension_days_range",
        ),
    )

    user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    order_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("orders.id", ondelete="CASCADE"),
        nullable=False,
    )
    request_type: Mapped[CustomerRequestType] = mapped_column(
        SAEnum(
            CustomerRequestType,
            name="customer_request_type",
            native_enum=False,
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        nullable=False,
        index=True,
    )
    status: Mapped[CustomerRequestStatus] = mapped_column(
        SAEnum(
            CustomerRequestStatus,
            name="customer_request_status",
            native_enum=False,
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        default=CustomerRequestStatus.PENDING,
        server_default=text("'pending'"),
        nullable=False,
        index=True,
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    requested_extension_days: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )
    admin_response: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_by_admin_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("admin_users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    user: Mapped["User"] = relationship("User")
    order: Mapped["Order"] = relationship("Order")
    reviewed_by_admin: Mapped["AdminUser | None"] = relationship("AdminUser")

    @validates("reason")
    def _normalize_reason(self, _key: str, value: str) -> str:
        if not isinstance(value, str):
            raise ValueError("Request reason must be a string.")
        normalized = value.strip()
        if not normalized:
            raise ValueError("Request reason cannot be empty.")
        return normalized