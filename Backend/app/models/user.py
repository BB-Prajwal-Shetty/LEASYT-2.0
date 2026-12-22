from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Index, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from app.database.base import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class User(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Customer account model."""

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("full_name <> ''", name="ck_users_full_name_not_empty"),
        CheckConstraint("email <> ''", name="ck_users_email_not_empty"),
        CheckConstraint("password_hash <> ''", name="ck_users_password_hash_not_empty"),
    )

    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    email: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        unique=True,
    )
    phone: Mapped[str | None] = mapped_column(
        String(20),
        nullable=True,
        index=True,
    )
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        server_default=text("1"),
        nullable=False,
    )
    email_verified: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default=text("0"),
        nullable=False,
    )

    addresses: Mapped[list["UserAddress"]] = relationship(
        "UserAddress",
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy="selectin",
    )

    @validates("email")
    def _normalize_email(self, _key: str, value: str) -> str:
        if not isinstance(value, str):
            raise ValueError("Email must be a string.")
        normalized = value.strip().lower()
        if not normalized or "@" not in normalized:
            raise ValueError("Invalid email address.")
        return normalized


class UserAddress(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Saved delivery/pickup address for a customer."""

    __tablename__ = "user_addresses"
    __table_args__ = (
        Index("ix_user_addresses_user_id_is_default", "user_id", "is_default"),
        CheckConstraint("full_name <> ''", name="ck_user_addresses_full_name_not_empty"),
        CheckConstraint("phone <> ''", name="ck_user_addresses_phone_not_empty"),
        CheckConstraint(
            "address_line_1 <> ''",
            name="ck_user_addresses_line1_not_empty",
        ),
        CheckConstraint("city <> ''", name="ck_user_addresses_city_not_empty"),
        CheckConstraint("state <> ''", name="ck_user_addresses_state_not_empty"),
        CheckConstraint(
            "postal_code <> ''",
            name="ck_user_addresses_postal_code_not_empty",
        ),
    )

    user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    phone: Mapped[str] = mapped_column(String(20), nullable=False)
    address_line_1: Mapped[str] = mapped_column(String(255), nullable=False)
    address_line_2: Mapped[str | None] = mapped_column(String(255), nullable=True)
    locality: Mapped[str] = mapped_column(String(150), nullable=False)
    landmark: Mapped[str | None] = mapped_column(String(150), nullable=True)
    city: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    state: Mapped[str] = mapped_column(String(100), nullable=False)
    postal_code: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    is_default: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default=text("0"),
        nullable=False,
    )

    user: Mapped["User"] = relationship(
        "User",
        back_populates="addresses",
    )