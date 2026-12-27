from typing import TYPE_CHECKING

from sqlalchemy import Boolean, CheckConstraint, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from app.database.base import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.inventory import Inventory
    from app.models.warehouse_service_area import WarehouseServiceArea


class Warehouse(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Fulfillment warehouse model supporting single or multiple locations."""

    __tablename__ = "warehouses"
    __table_args__ = (
        CheckConstraint("length(trim(name)) > 0", name="ck_warehouses_name_not_empty"),
        CheckConstraint("length(trim(code)) > 0", name="ck_warehouses_code_not_empty"),
        CheckConstraint("length(trim(address)) > 0", name="ck_warehouses_address_not_empty"),
        CheckConstraint("length(trim(locality)) > 0", name="ck_warehouses_locality_not_empty"),
        CheckConstraint("length(trim(city)) > 0", name="ck_warehouses_city_not_empty"),
        CheckConstraint("length(trim(state)) > 0", name="ck_warehouses_state_not_empty"),
        CheckConstraint("length(trim(postal_code)) > 0", name="ck_warehouses_postal_code_not_empty"),
    )

    name: Mapped[str] = mapped_column(String(150), nullable=False)
    code: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    address: Mapped[str] = mapped_column(String(255), nullable=False)
    locality: Mapped[str] = mapped_column(String(150), nullable=False)
    city: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    state: Mapped[str] = mapped_column(String(100), nullable=False)
    postal_code: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        server_default=text("1"),
        nullable=False,
        index=True,
    )

    inventory_records: Mapped[list["Inventory"]] = relationship(
        "Inventory",
        back_populates="warehouse",
        lazy="selectin",
    )

    service_areas: Mapped[list["WarehouseServiceArea"]] = relationship(
        "WarehouseServiceArea",
        back_populates="warehouse",
        lazy="selectin",
    )

    @validates("code")
    def _normalize_code(self, _key: str, value: str) -> str:
        if not isinstance(value, str):
            raise ValueError("Warehouse code must be a string.")
        normalized = value.strip().upper()
        if not normalized:
            raise ValueError("Warehouse code cannot be empty.")
        return normalized