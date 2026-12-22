from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from app.database.base import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.category import Category
    from app.models.inventory import Inventory


class Product(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Rental catalogue product model."""

    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint("name <> ''", name="ck_products_name_not_empty"),
        CheckConstraint("slug <> ''", name="ck_products_slug_not_empty"),
        CheckConstraint("sku <> ''", name="ck_products_sku_not_empty"),
        CheckConstraint(
            "daily_rental_price >= 0",
            name="ck_products_daily_rental_price_non_negative",
        ),
        CheckConstraint(
            "security_deposit >= 0",
            name="ck_products_security_deposit_non_negative",
        ),
    )

    category_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("categories.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    slug: Mapped[str] = mapped_column(String(220), nullable=False, unique=True)
    sku: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    daily_rental_price: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        nullable=False,
    )
    # Configurable prototype estimate for the refundable security deposit
    security_deposit: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        default=Decimal("0.00"),
        server_default=text("0.00"),
        nullable=False,
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        server_default=text("1"),
        nullable=False,
        index=True,
    )
    is_featured: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default=text("0"),
        nullable=False,
        index=True,
    )

    category: Mapped["Category"] = relationship(
        "Category",
        back_populates="products",
    )
    images: Mapped[list["ProductImage"]] = relationship(
        "ProductImage",
        back_populates="product",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="ProductImage.display_order",
        lazy="selectin",
    )
    attributes: Mapped[list["ProductAttribute"]] = relationship(
        "ProductAttribute",
        back_populates="product",
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy="selectin",
    )
    inventory_records: Mapped[list["Inventory"]] = relationship(
        "Inventory",
        back_populates="product",
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy="selectin",
    )

    @validates("slug")
    def _normalize_slug(self, _key: str, value: str) -> str:
        if not isinstance(value, str):
            raise ValueError("Product slug must be a string.")
        normalized = value.strip().lower()
        if not normalized:
            raise ValueError("Product slug cannot be empty.")
        return normalized

    @validates("sku")
    def _normalize_sku(self, _key: str, value: str) -> str:
        if not isinstance(value, str):
            raise ValueError("Product SKU must be a string.")
        normalized = value.strip().upper()
        if not normalized:
            raise ValueError("Product SKU cannot be empty.")
        return normalized


class ProductImage(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Image gallery entry for a rental product."""

    __tablename__ = "product_images"
    __table_args__ = (
        Index("ix_product_images_product_id_display_order", "product_id", "display_order"),
        CheckConstraint("image_url <> ''", name="ck_product_images_url_not_empty"),
        CheckConstraint(
            "display_order >= 0",
            name="ck_product_images_display_order_non_negative",
        ),
    )

    product_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
    )
    image_url: Mapped[str] = mapped_column(String(500), nullable=False)
    alt_text: Mapped[str | None] = mapped_column(String(255), nullable=True)
    display_order: Mapped[int] = mapped_column(
        Integer,
        default=0,
        server_default=text("0"),
        nullable=False,
    )
    is_primary: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default=text("0"),
        nullable=False,
    )

    product: Mapped["Product"] = relationship(
        "Product",
        back_populates="images",
    )


class ProductAttribute(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Flexible key-value attribute for a rental product."""

    __tablename__ = "product_attributes"
    __table_args__ = (
        UniqueConstraint(
            "product_id",
            "name",
            name="uq_product_attributes_product_id_name",
        ),
        CheckConstraint("name <> ''", name="ck_product_attributes_name_not_empty"),
        CheckConstraint("value <> ''", name="ck_product_attributes_value_not_empty"),
    )

    product_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    value: Mapped[str] = mapped_column(String(255), nullable=False)

    product: Mapped["Product"] = relationship(
        "Product",
        back_populates="attributes",
    )

    @validates("name")
    def _normalize_name(self, _key: str, value: str) -> str:
        if not isinstance(value, str):
            raise ValueError("Attribute name must be a string.")
        normalized = value.strip().lower()
        if not normalized:
            raise ValueError("Attribute name cannot be empty.")
        return normalized

    @validates("value")
    def _normalize_value(self, _key: str, value: str) -> str:
        if not isinstance(value, str):
            raise ValueError("Attribute value must be a string.")
        normalized = value.strip()
        if not normalized:
            raise ValueError("Attribute value cannot be empty.")
        return normalized