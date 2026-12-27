from datetime import date
from enum import Enum
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    Computed,
    Date,
    Enum as SAEnum,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.product import Product
    from app.models.user import User


class CartStatus(str, Enum):
    """Lifecycle status of a customer's shopping cart."""

    ACTIVE = "active"
    CONVERTED = "converted"


class Cart(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Shopping cart model (at most one active cart per customer)."""

    __tablename__ = "carts"
    __table_args__ = (
        CheckConstraint(
            "status IN ('active', 'converted')",
            name="ck_carts_status_valid",
        ),
        UniqueConstraint(
            "active_user_id",
            name="uq_carts_active_user_id",
        ),
    )

    user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    status: Mapped[CartStatus] = mapped_column(
        SAEnum(
            CartStatus,
            name="cart_status",
            native_enum=False,
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        default=CartStatus.ACTIVE,
        server_default=text("'active'"),
        nullable=False,
        index=True,
    )
    # Database-generated column; never assign in application code.
    active_user_id: Mapped[str | None] = mapped_column(
        String(36),
        Computed("CASE WHEN status = 'active' THEN user_id ELSE NULL END"),
        nullable=True,
    )

    user: Mapped["User"] = relationship("User")
    items: Mapped[list["CartItem"]] = relationship(
        "CartItem",
        back_populates="cart",
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy="selectin",
    )


class CartItem(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Individual rental line item inside a customer's cart."""

    __tablename__ = "cart_items"
    __table_args__ = (
        UniqueConstraint(
            "cart_id",
            "product_id",
            "rental_start_date",
            "rental_duration_days",
            name="uq_cart_items_cart_product_start_duration",
        ),
        CheckConstraint(
            "rental_duration_days >= 1 AND rental_duration_days <= 30",
            name="ck_cart_items_duration_range",
        ),
        CheckConstraint(
            "quantity >= 1 AND quantity <= 10",
            name="ck_cart_items_quantity_range",
        ),
    )

    cart_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("carts.id", ondelete="CASCADE"),
        nullable=False,
    )
    product_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    rental_start_date: Mapped[date] = mapped_column(Date, nullable=False)
    rental_duration_days: Mapped[int] = mapped_column(Integer, nullable=False)
    quantity: Mapped[int] = mapped_column(
        Integer,
        default=1,
        server_default=text("1"),
        nullable=False,
    )

    cart: Mapped["Cart"] = relationship(
        "Cart",
        back_populates="items",
    )
    product: Mapped["Product"] = relationship("Product")