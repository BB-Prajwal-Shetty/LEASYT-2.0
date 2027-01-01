from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base
from app.models.mixins import UUIDPrimaryKeyMixin


class AdminNotification(UUIDPrimaryKeyMixin, Base):
    """Persistent notification belonging to one administrator."""

    __tablename__ = "admin_notifications"
    __table_args__ = (
        UniqueConstraint(
            "recipient_admin_user_id",
            "order_id",
            "notification_type",
            name="uq_admin_notifications_recipient_order_type",
        ),
        Index(
            "ix_admin_notifications_recipient_created",
            "recipient_admin_user_id",
            "created_at",
        ),
        Index(
            "ix_admin_notifications_recipient_read",
            "recipient_admin_user_id",
            "is_read",
        ),
    )

    recipient_admin_user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("admin_users.id", ondelete="CASCADE"),
        nullable=False,
    )
    order_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("orders.id", ondelete="CASCADE"),
        nullable=False,
    )
    notification_type: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
        default="new_order",
        server_default=text("'new_order'"),
    )
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    message: Mapped[str] = mapped_column(String(255), nullable=False)
    is_read: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("0"),
    )
    read_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
