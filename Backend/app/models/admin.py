from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    String,
    Table,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from app.database.base import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin

admin_user_roles = Table(
    "admin_user_roles",
    Base.metadata,
    Column(
        "admin_user_id",
        String(36),
        ForeignKey("admin_users.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "admin_role_id",
        String(36),
        ForeignKey("admin_roles.id", ondelete="CASCADE"),
        primary_key=True,
    ),
)


class AdminRole(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Role definition for administrator accounts."""

    __tablename__ = "admin_roles"
    __table_args__ = (
        CheckConstraint("name <> ''", name="ck_admin_roles_name_not_empty"),
    )

    name: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        unique=True,
    )
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)

    admin_users: Mapped[list["AdminUser"]] = relationship(
        "AdminUser",
        secondary=admin_user_roles,
        back_populates="roles",
        lazy="selectin",
    )

    @validates("name")
    def _normalize_name(self, _key: str, value: str) -> str:
        if not isinstance(value, str):
            raise ValueError("Role name must be a string.")
        normalized = value.strip()
        if not normalized:
            raise ValueError("Role name cannot be empty.")
        return normalized


class AdminUser(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Administrator account model, separate from customer accounts."""

    __tablename__ = "admin_users"
    __table_args__ = (
        CheckConstraint("full_name <> ''", name="ck_admin_users_full_name_not_empty"),
        CheckConstraint("email <> ''", name="ck_admin_users_email_not_empty"),
        CheckConstraint(
            "password_hash <> ''",
            name="ck_admin_users_password_hash_not_empty",
        ),
    )

    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    email: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        unique=True,
    )
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        server_default=text("1"),
        nullable=False,
    )
    last_login_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    roles: Mapped[list["AdminRole"]] = relationship(
        "AdminRole",
        secondary=admin_user_roles,
        back_populates="admin_users",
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