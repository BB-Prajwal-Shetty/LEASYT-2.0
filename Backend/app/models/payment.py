from decimal import Decimal
from enum import Enum
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    Enum as SAEnum,
    ForeignKey,
    Numeric,
    String,
    Text,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from app.database.base import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin
from app.models.order import PAYMENT_METHOD_VALUES, PaymentMethod

if TYPE_CHECKING:
    from app.models.order import Order


class PaymentStatus(str, Enum):
    """Lifecycle status of a prototype payment record."""

    INITIATED = "initiated"
    PENDING = "pending"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"


class RefundStatus(str, Enum):
    """Lifecycle status of a refund record."""

    REQUESTED = "requested"
    APPROVED = "approved"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    REJECTED = "rejected"


PAYMENT_STATUS_VALUES = tuple(status.value for status in PaymentStatus)
REFUND_STATUS_VALUES = tuple(status.value for status in RefundStatus)


class Payment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Prototype payment record linked to a rental order."""

    __tablename__ = "payments"
    __table_args__ = (
        CheckConstraint(
            f"payment_method IN {PAYMENT_METHOD_VALUES}",
            name="ck_payments_payment_method_valid",
        ),
        CheckConstraint(
            f"status IN {PAYMENT_STATUS_VALUES}",
            name="ck_payments_status_valid",
        ),
        CheckConstraint("amount > 0", name="ck_payments_amount_positive"),
        CheckConstraint("currency <> ''", name="ck_payments_currency_not_empty"),
        CheckConstraint("length(currency) = 3", name="ck_payments_currency_length"),
    )

    order_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("orders.id", ondelete="CASCADE"),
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
    status: Mapped[PaymentStatus] = mapped_column(
        SAEnum(
            PaymentStatus,
            name="payment_status",
            native_enum=False,
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        default=PaymentStatus.INITIATED,
        server_default=text("'initiated'"),
        nullable=False,
        index=True,
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    currency: Mapped[str] = mapped_column(
        String(3),
        default="INR",
        server_default=text("'INR'"),
        nullable=False,
    )
    provider: Mapped[str | None] = mapped_column(String(50), nullable=True)
    transaction_reference: Mapped[str | None] = mapped_column(
        String(120),
        nullable=True,
        unique=True,
    )

    order: Mapped["Order"] = relationship("Order")
    refunds: Mapped[list["Refund"]] = relationship(
        "Refund",
        back_populates="payment",
        lazy="selectin",
    )

    @validates("currency")
    def _normalize_currency(self, _key: str, value: str) -> str:
        if not isinstance(value, str):
            raise ValueError("Currency must be a string.")
        normalized = value.strip().upper()
        if not normalized:
            raise ValueError("Currency cannot be empty.")
        return normalized

    @validates("transaction_reference")
    def _normalize_transaction_reference(
        self,
        _key: str,
        value: str | None,
    ) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None


class Refund(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Refund record associated with an order and optionally a payment."""

    __tablename__ = "refunds"
    __table_args__ = (
        CheckConstraint(
            f"status IN {REFUND_STATUS_VALUES}",
            name="ck_refunds_status_valid",
        ),
        CheckConstraint("amount > 0", name="ck_refunds_amount_positive"),
        CheckConstraint("reason <> ''", name="ck_refunds_reason_not_empty"),
    )

    order_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("orders.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    payment_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("payments.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    status: Mapped[RefundStatus] = mapped_column(
        SAEnum(
            RefundStatus,
            name="refund_status",
            native_enum=False,
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        default=RefundStatus.REQUESTED,
        server_default=text("'requested'"),
        nullable=False,
        index=True,
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    external_reference: Mapped[str | None] = mapped_column(
        String(120),
        nullable=True,
        unique=True,
    )

    order: Mapped["Order"] = relationship("Order")
    payment: Mapped["Payment | None"] = relationship(
        "Payment",
        back_populates="refunds",
    )

    @validates("reason")
    def _normalize_reason(self, _key: str, value: str) -> str:
        if not isinstance(value, str):
            raise ValueError("Refund reason must be a string.")
        normalized = value.strip()
        if not normalized:
            raise ValueError("Refund reason cannot be empty.")
        return normalized

    @validates("external_reference")
    def _normalize_external_reference(
        self,
        _key: str,
        value: str | None,
    ) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None