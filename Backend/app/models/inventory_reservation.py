from datetime import date
from enum import Enum
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    Date,
    Enum as SAEnum,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.inventory import Inventory
    from app.models.order_item import OrderItem


class ReservationStatus(str, Enum):
    """Lifecycle status of a date-scoped inventory reservation."""

    ACTIVE = "active"
    RELEASED = "released"


class InventoryReservation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Date-scoped stock reservation linking an order item to an inventory record."""

    __tablename__ = "inventory_reservations"
    __table_args__ = (
        UniqueConstraint(
            "order_item_id",
            name="uq_inventory_reservations_order_item_id",
        ),
        CheckConstraint(
            "quantity >= 1",
            name="ck_inventory_reservations_quantity_positive",
        ),
        CheckConstraint(
            "rental_end_date >= rental_start_date",
            name="ck_inventory_reservations_date_order",
        ),
        CheckConstraint(
            "status IN ('active', 'released')",
            name="ck_inventory_reservations_status_valid",
        ),
        Index(
            "ix_inventory_reservations_inv_status_dates",
            "inventory_id",
            "status",
            "rental_start_date",
            "rental_end_date",
        ),
    )

    inventory_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("inventory.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    order_item_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("order_items.id", ondelete="RESTRICT"),
        nullable=False,
    )
    quantity: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )
    rental_start_date: Mapped[date] = mapped_column(
        Date,
        nullable=False,
    )
    rental_end_date: Mapped[date] = mapped_column(
        Date,
        nullable=False,
    )
    status: Mapped[ReservationStatus] = mapped_column(
        SAEnum(
            ReservationStatus,
            name="reservation_status",
            native_enum=False,
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        default=ReservationStatus.ACTIVE,
        server_default=text("'active'"),
        nullable=False,
        index=True,
    )

    inventory: Mapped["Inventory"] = relationship(
        "Inventory",
        back_populates="reservations",
    )
    order_item: Mapped["OrderItem"] = relationship(
        "OrderItem",
        back_populates="reservation",
    )