from typing import TYPE_CHECKING

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.warehouse import Warehouse


class WarehouseServiceArea(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Mapping of six-digit delivery PIN codes to fulfillment warehouses."""

    __tablename__ = "warehouse_service_areas"
    __table_args__ = (
        UniqueConstraint(
            "postal_code",
            name="uq_warehouse_service_areas_postal_code",
        ),
        CheckConstraint(
            "length(postal_code) = 6 "
            "AND substr(postal_code, 1, 1) BETWEEN '0' AND '9' "
            "AND substr(postal_code, 2, 1) BETWEEN '0' AND '9' "
            "AND substr(postal_code, 3, 1) BETWEEN '0' AND '9' "
            "AND substr(postal_code, 4, 1) BETWEEN '0' AND '9' "
            "AND substr(postal_code, 5, 1) BETWEEN '0' AND '9' "
            "AND substr(postal_code, 6, 1) BETWEEN '0' AND '9'",
            name="ck_warehouse_service_areas_postal_code_six_digits",
        ),
    )

    warehouse_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("warehouses.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    postal_code: Mapped[str] = mapped_column(
        String(6),
        nullable=False,
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        server_default=text("1"),
        nullable=False,
        index=True,
    )

    warehouse: Mapped["Warehouse"] = relationship(
        "Warehouse",
        back_populates="service_areas",
    )