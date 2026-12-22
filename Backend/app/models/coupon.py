from datetime import datetime
from decimal import Decimal
from enum import Enum

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum as SAEnum,
    Integer,
    Numeric,
    String,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, validates

from app.database.base import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class DiscountType(str, Enum):
    """Supported coupon discount calculation types."""

    PERCENTAGE = "percentage"
    FIXED_AMOUNT = "fixed_amount"


class Coupon(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Promotional discount coupon model."""

    __tablename__ = "coupons"
    __table_args__ = (
        CheckConstraint("code <> ''", name="ck_coupons_code_not_empty"),
        CheckConstraint(
            "discount_type IN ('percentage', 'fixed_amount')",
            name="ck_coupons_discount_type_valid",
        ),
        CheckConstraint(
            "discount_value > 0",
            name="ck_coupons_discount_value_positive",
        ),
        CheckConstraint(
            "(discount_type <> 'percentage') OR (discount_value > 0 AND discount_value <= 100)",
            name="ck_coupons_percentage_range",
        ),
        CheckConstraint(
            "min_rental_subtotal IS NULL OR min_rental_subtotal >= 0",
            name="ck_coupons_min_subtotal_non_negative",
        ),
        CheckConstraint(
            "max_discount_amount IS NULL OR max_discount_amount >= 0",
            name="ck_coupons_max_discount_non_negative",
        ),
        CheckConstraint(
            "usage_limit IS NULL OR usage_limit >= 1",
            name="ck_coupons_usage_limit_positive",
        ),
        CheckConstraint(
            "per_customer_limit IS NULL OR per_customer_limit >= 1",
            name="ck_coupons_per_customer_limit_positive",
        ),
        CheckConstraint(
            "starts_at IS NULL OR expires_at IS NULL OR expires_at > starts_at",
            name="ck_coupons_valid_date_window",
        ),
    )

    code: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    discount_type: Mapped[DiscountType] = mapped_column(
        SAEnum(
            DiscountType,
            name="discount_type",
            native_enum=False,
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        nullable=False,
    )
    discount_value: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        nullable=False,
    )
    min_rental_subtotal: Mapped[Decimal | None] = mapped_column(
        Numeric(10, 2),
        nullable=True,
    )
    max_discount_amount: Mapped[Decimal | None] = mapped_column(
        Numeric(10, 2),
        nullable=True,
    )
    starts_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        index=True,
    )
    expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        index=True,
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        server_default=text("1"),
        nullable=False,
        index=True,
    )
    usage_limit: Mapped[int | None] = mapped_column(Integer, nullable=True)
    per_customer_limit: Mapped[int | None] = mapped_column(Integer, nullable=True)

    @validates("code")
    def _normalize_code(self, _key: str, value: str) -> str:
        if not isinstance(value, str):
            raise ValueError("Coupon code must be a string.")
        normalized = value.strip().upper()
        if not normalized:
            raise ValueError("Coupon code cannot be empty.")
        return normalized