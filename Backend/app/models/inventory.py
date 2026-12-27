from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, ForeignKey, Integer, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.inventory_reservation import InventoryReservation
    from app.models.product import Product
    from app.models.warehouse import Warehouse


class Inventory(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Per-warehouse stock tracking for a rental product."""

    __tablename__ = "inventory"
    __table_args__ = (
        UniqueConstraint(
            "product_id",
            "warehouse_id",
            name="uq_inventory_product_warehouse",
        ),
        CheckConstraint(
            "total_quantity >= 0",
            name="ck_inventory_total_quantity_non_negative",
        ),
        CheckConstraint(
            "reserved_quantity >= 0",
            name="ck_inventory_reserved_quantity_non_negative",
        ),
        CheckConstraint(
            "reserved_quantity <= total_quantity",
            name="ck_inventory_reserved_lte_total",
        ),
    )

    product_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
    )
    warehouse_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("warehouses.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    total_quantity: Mapped[int] = mapped_column(
        Integer,
        default=0,
        server_default=text("0"),
        nullable=False,
    )
    reserved_quantity: Mapped[int] = mapped_column(
        Integer,
        default=0,
        server_default=text("0"),
        nullable=False,
    )

    product: Mapped["Product"] = relationship(
        "Product",
        back_populates="inventory_records",
    )
    warehouse: Mapped["Warehouse"] = relationship(
        "Warehouse",
        back_populates="inventory_records",
    )
    reservations: Mapped[list["InventoryReservation"]] = relationship(
        "InventoryReservation",
        back_populates="inventory",
    )

    @property
    def available_quantity(self) -> int:
        """Return currently unreserved stock available for rental."""
        return self.total_quantity - self.reserved_quantity