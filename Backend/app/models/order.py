from decimal import Decimal
from enum import Enum
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    Enum as SAEnum,
    ForeignKey,
    Numeric,
    String,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from app.database.base import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.coupon import Coupon
    from app.models.order_address import OrderAddress
    from app.models.order_item import OrderItem
    from app.models.order_status_history import OrderStatusHistory
    from app.models.user import User


class OrderStatus(str, Enum):
    """Lifecycle statuses for a rental order."""

    PENDING = "pending"
    CONFIRMED = "confirmed"
    PROCESSING = "processing"
    READY_FOR_DELIVERY = "ready_for_delivery"
    OUT_FOR_DELIVERY = "out_for_delivery"
    DELIVERED = "delivered"
    RETURN_REQUESTED = "return_requested"
    RETURNED = "returned"
    CANCELLATION_REQUESTED = "cancellation_requested"
    CANCELLED = "cancelled"
    COMPLETED = "completed"


class PaymentMethod(str, Enum):
    """Customer-selected payment method (selection alone does not imply payment success)."""

    UPI = "upi"
    CARD = "card"
    CASH = "cash"
    PHONEPE = "phonepe"
    GOOGLE_PAY = "google-pay"
    PAYTM = "paytm"


ORDER_STATUS_VALUES = tuple(status.value for status in OrderStatus)
PAYMENT_METHOD_VALUES = tuple(method.value for method in PaymentMethod)


class Order(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Rental order header and monetary snapshot."""

    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint("order_reference <> ''", name="ck_orders_reference_not_empty"),
        CheckConstraint(
            f"status IN {ORDER_STATUS_VALUES}",
            name="ck_orders_status_valid",
        ),
        CheckConstraint(
            f"payment_method IN {PAYMENT_METHOD_VALUES}",
            name="ck_orders_payment_method_valid",
        ),
        CheckConstraint(
            "rental_subtotal >= 0",
            name="ck_orders_rental_subtotal_non_negative",
        ),
        CheckConstraint(
            "discount_amount >= 0",
            name="ck_orders_discount_amount_non_negative",
        ),
        CheckConstraint(
            "delivery_fee >= 0",
            name="ck_orders_delivery_fee_non_negative",
        ),
        CheckConstraint(
            "security_deposit >= 0",
            name="ck_orders_security_deposit_non_negative",
        ),
        CheckConstraint(
            "estimated_total >= 0",
            name="ck_orders_estimated_total_non_negative",
        ),
    )

    order_reference: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        unique=True,
    )
    user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    status: Mapped[OrderStatus] = mapped_column(
        SAEnum(
            OrderStatus,
            name="order_status",
            native_enum=False,
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        default=OrderStatus.PENDING,
        server_default=text("'pending'"),
        nullable=False,
        index=True,
    )
    payment_method: Mapped[PaymentMethod] = mapped_column(
        SAEnum(
            PaymentMethod,
            name="payment_method",
            native_enum=False,
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        nullable=False,
        index=True,
    )
    rental_subtotal: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        default=Decimal("0.00"),
        server_default=text("0.00"),
        nullable=False,
    )
    discount_amount: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        default=Decimal("0.00"),
        server_default=text("0.00"),
        nullable=False,
    )
    delivery_fee: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        default=Decimal("0.00"),
        server_default=text("0.00"),
        nullable=False,
    )
    security_deposit: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        default=Decimal("0.00"),
        server_default=text("0.00"),
        nullable=False,
    )
    estimated_total: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        default=Decimal("0.00"),
        server_default=text("0.00"),
        nullable=False,
    )
    coupon_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("coupons.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    coupon_code_snapshot: Mapped[str | None] = mapped_column(
        String(50),
        nullable=True,
    )

    user: Mapped["User"] = relationship("User")
    coupon: Mapped["Coupon | None"] = relationship("Coupon")
    items: Mapped[list["OrderItem"]] = relationship(
        "OrderItem",
        back_populates="order",
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy="selectin",
    )
    address: Mapped["OrderAddress | None"] = relationship(
        "OrderAddress",
        back_populates="order",
        cascade="all, delete-orphan",
        passive_deletes=True,
        uselist=False,
        lazy="selectin",
    )
    status_history: Mapped[list["OrderStatusHistory"]] = relationship(
        "OrderStatusHistory",
        back_populates="order",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="OrderStatusHistory.created_at",
        lazy="selectin",
    )

    @validates("order_reference")
    def _normalize_order_reference(self, _key: str, value: str) -> str:
        if not isinstance(value, str):
            raise ValueError("Order reference must be a string.")
        normalized = value.strip().upper()
        if not normalized:
            raise ValueError("Order reference cannot be empty.")
        return normalized