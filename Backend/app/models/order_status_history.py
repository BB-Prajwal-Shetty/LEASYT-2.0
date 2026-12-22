from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum as SAEnum,
    ForeignKey,
    Index,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.models.mixins import UUIDPrimaryKeyMixin
from app.models.order import ORDER_STATUS_VALUES, OrderStatus

if TYPE_CHECKING:
    from app.models.admin import AdminUser
    from app.models.order import Order


class OrderStatusHistory(UUIDPrimaryKeyMixin, Base):
    """Audit trail of status transitions for an order."""

    __tablename__ = "order_status_history"
    __table_args__ = (
        Index("ix_order_status_history_order_id_created_at", "order_id", "created_at"),
        CheckConstraint(
            f"previous_status IS NULL OR previous_status IN {ORDER_STATUS_VALUES}",
            name="ck_order_status_history_previous_status_valid",
        ),
        CheckConstraint(
            f"new_status IN {ORDER_STATUS_VALUES}",
            name="ck_order_status_history_new_status_valid",
        ),
    )

    order_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("orders.id", ondelete="CASCADE"),
        nullable=False,
    )
    previous_status: Mapped[OrderStatus | None] = mapped_column(
        SAEnum(
            OrderStatus,
            name="order_status",
            native_enum=False,
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        nullable=True,
    )
    new_status: Mapped[OrderStatus] = mapped_column(
        SAEnum(
            OrderStatus,
            name="order_status",
            native_enum=False,
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        nullable=False,
    )
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    changed_by_admin_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("admin_users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )

    order: Mapped["Order"] = relationship("Order", back_populates="status_history")
    changed_by_admin: Mapped["AdminUser | None"] = relationship("AdminUser")