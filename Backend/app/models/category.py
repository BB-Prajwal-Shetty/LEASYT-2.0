from typing import TYPE_CHECKING

from sqlalchemy import Boolean, CheckConstraint, Integer, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from app.database.base import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.product import Product


class Category(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Product category model (e.g. Books, Costumes, Jewellery, Gadgets, Accessories)."""

    __tablename__ = "categories"
    __table_args__ = (
        CheckConstraint("name <> ''", name="ck_categories_name_not_empty"),
        CheckConstraint("slug <> ''", name="ck_categories_slug_not_empty"),
        CheckConstraint(
            "display_order >= 0",
            name="ck_categories_display_order_non_negative",
        ),
    )

    name: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    slug: Mapped[str] = mapped_column(String(120), nullable=False, unique=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    image_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    display_order: Mapped[int] = mapped_column(
        Integer,
        default=0,
        server_default=text("0"),
        nullable=False,
        index=True,
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        server_default=text("1"),
        nullable=False,
        index=True,
    )

    products: Mapped[list["Product"]] = relationship(
        "Product",
        back_populates="category",
        lazy="selectin",
    )

    @validates("name")
    def _normalize_name(self, _key: str, value: str) -> str:
        if not isinstance(value, str):
            raise ValueError("Category name must be a string.")
        normalized = value.strip()
        if not normalized:
            raise ValueError("Category name cannot be empty.")
        return normalized

    @validates("slug")
    def _normalize_slug(self, _key: str, value: str) -> str:
        if not isinstance(value, str):
            raise ValueError("Category slug must be a string.")
        normalized = value.strip().lower()
        if not normalized:
            raise ValueError("Category slug cannot be empty.")
        return normalized