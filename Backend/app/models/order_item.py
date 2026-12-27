from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, Date, ForeignKey, Integer, Numeric, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.order import Order
    from app.models.product import Product
    from app.models.inventory_reservation import InventoryReservation


class OrderItem(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Historical rental line item snapshot belonging to an order."""

    __tablename__ = "order_items"
    __table_args__ = (
        CheckConstraint(
            "product_name_snapshot <> ''",
            name="ck_order_items_product_name_not_empty",
        ),
        CheckConstraint(
            "product_sku_snapshot <> ''",
            name="ck_order_items_product_sku_not_empty",
        ),
        CheckConstraint(
            "category_name_snapshot <> ''",
            name="ck_order_items_category_name_not_empty",
        ),
        CheckConstraint(
            "daily_rental_price_snapshot >= 0",
            name="ck_order_items_daily_price_non_negative",
        ),
        CheckConstraint(
            "security_deposit_snapshot >= 0",
            name="ck_order_items_security_deposit_non_negative",
        ),
        CheckConstraint(
            "rental_duration_days >= 1 AND rental_duration_days <= 30",
            name="ck_order_items_duration_range",
        ),
        CheckConstraint(
            "quantity >= 1 AND quantity <= 10",
            name="ck_order_items_quantity_range",
        ),
        CheckConstraint(
            "rental_end_date >= rental_start_date",
            name="ck_order_items_valid_date_range",
        ),
    )

    order_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("orders.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    product_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("products.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    product_name_snapshot: Mapped[str] = mapped_column(String(200), nullable=False)
    product_sku_snapshot: Mapped[str] = mapped_column(String(64), nullable=False)
    category_name_snapshot: Mapped[str] = mapped_column(String(100), nullable=False)
    daily_rental_price_snapshot: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        nullable=False,
    )
    security_deposit_snapshot: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        default=Decimal("0.00"),
        server_default=text("0.00"),
        nullable=False,
    )
    rental_start_date: Mapped[date] = mapped_column(Date, nullable=False)
    rental_duration_days: Mapped[int] = mapped_column(Integer, nullable=False)
    rental_end_date: Mapped[date] = mapped_column(Date, nullable=False)
    quantity: Mapped[int] = mapped_column(
        Integer,
        default=1,
        server_default=text("1"),
        nullable=False,
    )

    order: Mapped["Order"] = relationship("Order", back_populates="items")
    product: Mapped["Product | None"] = relationship("Product")

    reservation: Mapped["InventoryReservation | None"] = relationship(
        "InventoryReservation",
        back_populates="order_item",
        uselist=False,
    )