from decimal import Decimal
import re
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Integer, Numeric, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from app.database.base import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.admin import AdminUser
    from app.models.category import Category

_EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class StoreSettings(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Singleton storefront identity and customer support contact settings."""

    __tablename__ = "store_settings"
    __table_args__ = (
        CheckConstraint("singleton_key = 1", name="ck_store_settings_singleton"),
        CheckConstraint("store_name <> ''", name="ck_store_settings_name_not_empty"),
        CheckConstraint(
            "support_email <> ''",
            name="ck_store_settings_email_not_empty",
        ),
        CheckConstraint(
            "support_phone <> ''",
            name="ck_store_settings_phone_not_empty",
        ),
        CheckConstraint("location <> ''", name="ck_store_settings_location_not_empty"),
    )

    singleton_key: Mapped[int] = mapped_column(
        Integer,
        default=1,
        server_default=text("1"),
        nullable=False,
        unique=True,
    )
    store_name: Mapped[str] = mapped_column(String(150), nullable=False)
    support_email: Mapped[str] = mapped_column(String(255), nullable=False)
    support_phone: Mapped[str] = mapped_column(String(20), nullable=False)
    location: Mapped[str] = mapped_column(String(255), nullable=False)

    @validates("store_name", "support_phone", "location")
    def _normalize_non_empty_text(self, key: str, value: str) -> str:
        if not isinstance(value, str):
            raise ValueError(f"{key} must be a string.")
        normalized = value.strip()
        if not normalized:
            raise ValueError(f"{key} cannot be empty.")
        return normalized

    @validates("support_email")
    def _normalize_support_email(self, _key: str, value: str) -> str:
        if not isinstance(value, str):
            raise ValueError("Support email must be a string.")
        normalized = value.strip().lower()
        if not normalized or not _EMAIL_PATTERN.match(normalized):
            raise ValueError("Invalid support email address.")
        return normalized


class DeliverySettings(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Singleton delivery fee, free-delivery threshold, and Bengaluru service area settings."""

    __tablename__ = "delivery_settings"
    __table_args__ = (
        CheckConstraint("singleton_key = 1", name="ck_delivery_settings_singleton"),
        CheckConstraint(
            "service_area <> ''",
            name="ck_delivery_settings_service_area_not_empty",
        ),
        CheckConstraint(
            "estimated_delivery_days >= 1 AND estimated_delivery_days <= 30",
            name="ck_delivery_settings_estimated_days_range",
        ),
        CheckConstraint(
            "delivery_fee >= 0",
            name="ck_delivery_settings_fee_non_negative",
        ),
        CheckConstraint(
            "free_delivery_threshold >= 0",
            name="ck_delivery_settings_threshold_non_negative",
        ),
    )

    singleton_key: Mapped[int] = mapped_column(
        Integer,
        default=1,
        server_default=text("1"),
        nullable=False,
        unique=True,
    )
    service_area: Mapped[str] = mapped_column(String(150), nullable=False)
    estimated_delivery_days: Mapped[int] = mapped_column(
        Integer,
        default=1,
        server_default=text("1"),
        nullable=False,
    )
    delivery_fee: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        default=Decimal("0.00"),
        server_default=text("0.00"),
        nullable=False,
    )
    free_delivery_threshold: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        default=Decimal("0.00"),
        server_default=text("0.00"),
        nullable=False,
    )

    @validates("service_area")
    def _normalize_service_area(self, _key: str, value: str) -> str:
        if not isinstance(value, str):
            raise ValueError("service_area must be a string.")
        normalized = value.strip()
        if not normalized:
            raise ValueError("service_area cannot be empty.")
        return normalized


class RentalSettings(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Singleton global minimum and maximum rental duration configuration."""

    __tablename__ = "rental_settings"
    __table_args__ = (
        CheckConstraint("singleton_key = 1", name="ck_rental_settings_singleton"),
        CheckConstraint(
            "min_rental_days >= 1",
            name="ck_rental_settings_min_days_positive",
        ),
        CheckConstraint(
            "max_rental_days >= min_rental_days AND max_rental_days <= 30",
            name="ck_rental_settings_max_days_range",
        ),
    )

    singleton_key: Mapped[int] = mapped_column(
        Integer,
        default=1,
        server_default=text("1"),
        nullable=False,
        unique=True,
    )
    min_rental_days: Mapped[int] = mapped_column(
        Integer,
        default=1,
        server_default=text("1"),
        nullable=False,
    )
    max_rental_days: Mapped[int] = mapped_column(
        Integer,
        default=30,
        server_default=text("30"),
        nullable=False,
    )


class CategoryDepositSetting(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Configurable prototype security deposit estimate per product category."""

    __tablename__ = "category_deposit_settings"
    __table_args__ = (
        CheckConstraint(
            "security_deposit >= 0",
            name="ck_category_deposit_settings_non_negative",
        ),
    )

    category_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("categories.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    security_deposit: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        default=Decimal("0.00"),
        server_default=text("0.00"),
        nullable=False,
    )

    category: Mapped["Category"] = relationship("Category")


class NotificationPreference(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Per-administrator notification preferences for order and request alerts."""

    __tablename__ = "notification_preferences"

    admin_user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("admin_users.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    notify_new_orders: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        server_default=text("1"),
        nullable=False,
    )
    notify_customer_requests: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        server_default=text("1"),
        nullable=False,
    )

    admin_user: Mapped["AdminUser"] = relationship("AdminUser")