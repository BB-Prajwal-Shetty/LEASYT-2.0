from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.order import Order


class OrderAddress(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Immutable delivery address snapshot captured at order placement."""

    __tablename__ = "order_addresses"
    __table_args__ = (
        CheckConstraint(
            "recipient_name <> ''",
            name="ck_order_addresses_recipient_name_not_empty",
        ),
        CheckConstraint("phone <> ''", name="ck_order_addresses_phone_not_empty"),
        CheckConstraint(
            "address_line_1 <> ''",
            name="ck_order_addresses_line1_not_empty",
        ),
        CheckConstraint("locality <> ''", name="ck_order_addresses_locality_not_empty"),
        CheckConstraint(
            "postal_code <> ''",
            name="ck_order_addresses_postal_code_not_empty",
        ),
        CheckConstraint("city <> ''", name="ck_order_addresses_city_not_empty"),
        CheckConstraint("state <> ''", name="ck_order_addresses_state_not_empty"),
    )

    order_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("orders.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    recipient_name: Mapped[str] = mapped_column(String(150), nullable=False)
    phone: Mapped[str] = mapped_column(String(20), nullable=False)
    address_line_1: Mapped[str] = mapped_column(String(255), nullable=False)
    address_line_2: Mapped[str | None] = mapped_column(String(255), nullable=True)
    locality: Mapped[str] = mapped_column(String(150), nullable=False)
    landmark: Mapped[str | None] = mapped_column(String(150), nullable=True)
    postal_code: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    city: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    state: Mapped[str] = mapped_column(String(100), nullable=False)

    order: Mapped["Order"] = relationship("Order", back_populates="address")
