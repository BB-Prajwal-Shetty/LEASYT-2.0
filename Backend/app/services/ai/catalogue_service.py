"""Customer-safe catalogue query service for the Jinjurli AI assistant."""

from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.models.category import Category
from app.models.inventory import Inventory
from app.models.product import Product, ProductAttribute, ProductImage
from app.models.warehouse import Warehouse


@dataclass(frozen=True)
class CatalogueCategory:
    """Customer-safe representation of an active product category."""

    name: str
    slug: str


@dataclass(frozen=True)
class CatalogueImage:
    """Customer-safe representation of a product image."""

    image_url: str
    alt_text: str | None
    display_order: int
    is_primary: bool


@dataclass(frozen=True)
class CatalogueAttribute:
    """Customer-safe representation of a product attribute."""

    name: str
    value: str


@dataclass(frozen=True)
class CatalogueProduct:
    """Customer-safe representation of an active catalogue product."""

    id: str
    name: str
    slug: str
    description: str | None
    daily_rental_price: Decimal
    security_deposit: Decimal
    category_name: str
    category_slug: str
    images: list[CatalogueImage]
    attributes: list[CatalogueAttribute]
    available_quantity: int


class CatalogueService:
    """Read-only, customer-safe catalogue query service backed by SQLAlchemy."""

    DEFAULT_LIMIT: int = 10
    MAX_LIMIT: int = 20
    _LIKE_ESCAPE_CHAR: str = "\\"

    def __init__(self, db: Session) -> None:
        """Initialize the service with an active SQLAlchemy session."""
        if db is None:
            raise ValueError("A valid SQLAlchemy Session is required.")
        self._db = db

    def get_active_categories(self) -> list[CatalogueCategory]:
        """Return all active categories in deterministic display order."""
        stmt = (
            select(Category.name, Category.slug)
            .where(Category.is_active.is_(True))
            .order_by(
                Category.display_order.asc(),
                Category.name.asc(),
                Category.id.asc(),
            )
        )
        rows = self._db.execute(stmt).all()
        return [CatalogueCategory(name=name, slug=slug) for name, slug in rows]

    def search_products(
        self,
        query: str | None = None,
        category_slug: str | None = None,
        limit: int = DEFAULT_LIMIT,
        min_daily_price: Decimal | int | None = None,
        max_daily_price: Decimal | int | None = None,
        min_available_quantity: int | None = None,
        is_featured: bool | None = None,
    ) -> list[CatalogueProduct]:
        """Discover active products in active categories matching optional DB-level filters."""
        bounded_limit = self._validate_limit(limit)
        validated_min_price = self._validate_price(min_daily_price, "min_daily_price")
        validated_max_price = self._validate_price(max_daily_price, "max_daily_price")
        if (
            validated_min_price is not None
            and validated_max_price is not None
            and validated_min_price > validated_max_price
        ):
            raise ValueError("min_daily_price cannot exceed max_daily_price.")

        validated_min_qty = self._validate_min_available_quantity(min_available_quantity)
        validated_featured = self._validate_is_featured(is_featured)

        stmt, available_col = self._base_active_product_query()

        normalized_category_slug = (
            category_slug.strip().lower() if category_slug is not None else ""
        )
        if normalized_category_slug:
            stmt = stmt.where(func.lower(Category.slug) == normalized_category_slug)

        normalized_query = query.strip() if query is not None else ""
        if normalized_query:
            escaped_query = self._escape_like(normalized_query)
            pattern = f"%{escaped_query}%"
            stmt = stmt.where(
                or_(
                    Product.name.ilike(pattern, escape=self._LIKE_ESCAPE_CHAR),
                    Product.description.ilike(pattern, escape=self._LIKE_ESCAPE_CHAR),
                )
            )

        if validated_min_price is not None:
            stmt = stmt.where(Product.daily_rental_price >= validated_min_price)

        if validated_max_price is not None:
            stmt = stmt.where(Product.daily_rental_price <= validated_max_price)

        if validated_min_qty is not None and validated_min_qty > 0:
            stmt = stmt.where(available_col >= validated_min_qty)

        if validated_featured is not None:
            stmt = stmt.where(Product.is_featured.is_(validated_featured))

        stmt = stmt.order_by(
            Product.is_featured.desc(),
            Product.name.asc(),
            Product.id.asc(),
        ).limit(bounded_limit)

        rows = self._db.execute(stmt).all()
        return [
            self._to_catalogue_product(product, max(0, int(raw_available or 0)))
            for product, raw_available in rows
        ]

    def get_product_by_slug(self, slug: str) -> CatalogueProduct | None:
        """Look up a single active product in an active category by its slug."""
        normalized_slug = slug.strip() if slug is not None else ""
        if not normalized_slug:
            return None

        stmt, _ = self._base_active_product_query()
        stmt = stmt.where(Product.slug == normalized_slug)
        row = self._db.execute(stmt).first()
        if row is None:
            return None

        product, raw_available = row
        return self._to_catalogue_product(product, max(0, int(raw_available or 0)))

    def get_product_by_id(self, product_id: str) -> CatalogueProduct | None:
        """Look up a single active product in an active category by its UUID."""
        normalized_id = product_id.strip() if product_id is not None else ""
        if not normalized_id:
            return None

        stmt, _ = self._base_active_product_query()
        stmt = stmt.where(Product.id == normalized_id)
        row = self._db.execute(stmt).first()
        if row is None:
            return None

        product, raw_available = row
        return self._to_catalogue_product(product, max(0, int(raw_available or 0)))

    def list_active_products(self) -> list[CatalogueProduct]:
        """Return all active products in active categories in deterministic order."""
        stmt, _ = self._base_active_product_query()
        stmt = stmt.order_by(
            Product.name.asc(),
            Product.id.asc(),
        )
        rows = self._db.execute(stmt).all()
        return [
            self._to_catalogue_product(product, max(0, int(raw_available or 0)))
            for product, raw_available in rows
        ]

    @staticmethod
    def _availability_subquery():
        """Build a grouped subquery summing net stock across active warehouses."""
        return (
            select(
                Inventory.product_id.label("product_id"),
                func.coalesce(
                    func.sum(Inventory.total_quantity - Inventory.reserved_quantity),
                    0,
                ).label("available_quantity"),
            )
            .join(Warehouse, Inventory.warehouse_id == Warehouse.id)
            .where(Warehouse.is_active.is_(True))
            .group_by(Inventory.product_id)
            .subquery()
        )

    @classmethod
    def _base_active_product_query(cls):
        """Build the base query for active products, active categories, and availability."""
        availability_subq = cls._availability_subquery()
        available_col = func.coalesce(availability_subq.c.available_quantity, 0)
        stmt = (
            select(Product, available_col)
            .join(Product.category)
            .outerjoin(availability_subq, availability_subq.c.product_id == Product.id)
            .where(
                Product.is_active.is_(True),
                Category.is_active.is_(True),
            )
            .options(
                selectinload(Product.category),
                selectinload(Product.images),
                selectinload(Product.attributes),
            )
        )
        return stmt, available_col

    @classmethod
    def _validate_limit(cls, limit: int) -> int:
        """Validate and clamp the requested result limit."""
        if isinstance(limit, bool) or not isinstance(limit, int):
            raise ValueError("limit must be an integer.")
        if limit < 1:
            raise ValueError("limit must be at least 1.")
        return min(limit, cls.MAX_LIMIT)

    @staticmethod
    def _validate_price(value: Decimal | int | None, field_name: str) -> Decimal | None:
        """Validate a non-negative monetary Decimal filter without accepting floats."""
        if value is None:
            return None
        if isinstance(value, (bool, float)) or not isinstance(value, (Decimal, int)):
            raise ValueError(f"{field_name} must be a Decimal or integer value.")
        decimal_value = value if isinstance(value, Decimal) else Decimal(value)
        if not decimal_value.is_finite():
            raise ValueError(f"{field_name} must be a finite Decimal value.")
        if decimal_value < Decimal("0"):
            raise ValueError(f"{field_name} cannot be negative.")
        return decimal_value

    @staticmethod
    def _validate_min_available_quantity(value: int | None) -> int | None:
        """Validate an optional non-negative minimum available quantity filter."""
        if value is None:
            return None
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError("min_available_quantity must be an integer.")
        if value < 0:
            raise ValueError("min_available_quantity cannot be negative.")
        return value

    @staticmethod
    def _validate_is_featured(value: bool | None) -> bool | None:
        """Validate an optional boolean featured filter."""
        if value is None:
            return None
        if not isinstance(value, bool):
            raise ValueError("is_featured must be a boolean.")
        return value

    @classmethod
    def _escape_like(cls, value: str) -> str:
        """Escape SQL LIKE wildcard and escape characters in user input."""
        esc = cls._LIKE_ESCAPE_CHAR
        return (
            value.replace(esc, f"{esc}{esc}")
            .replace("%", f"{esc}%")
            .replace("_", f"{esc}_")
        )

    @classmethod
    def _to_catalogue_product(
        cls,
        product: Product,
        available_quantity: int,
    ) -> CatalogueProduct:
        """Map an ORM Product and aggregated availability to a customer-safe dataclass."""
        ordered_images = sorted(
            product.images,
            key=lambda image: (image.display_order, not image.is_primary, image.id),
        )
        ordered_attributes = sorted(
            product.attributes,
            key=lambda attribute: (attribute.name.lower(), attribute.id),
        )

        return CatalogueProduct(
            id=product.id,
            name=product.name,
            slug=product.slug,
            description=product.description,
            daily_rental_price=cls._to_decimal(product.daily_rental_price),
            security_deposit=cls._to_decimal(product.security_deposit),
            category_name=product.category.name,
            category_slug=product.category.slug,
            images=[cls._to_catalogue_image(image) for image in ordered_images],
            attributes=[
                cls._to_catalogue_attribute(attribute) for attribute in ordered_attributes
            ],
            available_quantity=max(0, available_quantity),
        )

    @staticmethod
    def _to_catalogue_image(image: ProductImage) -> CatalogueImage:
        """Map an ORM ProductImage to a customer-safe CatalogueImage."""
        return CatalogueImage(
            image_url=image.image_url,
            alt_text=image.alt_text,
            display_order=image.display_order,
            is_primary=bool(image.is_primary),
        )

    @staticmethod
    def _to_catalogue_attribute(attribute: ProductAttribute) -> CatalogueAttribute:
        """Map an ORM ProductAttribute to a customer-safe CatalogueAttribute."""
        return CatalogueAttribute(
            name=attribute.name,
            value=attribute.value,
        )

    @staticmethod
    def _to_decimal(value: Decimal | int | str | None) -> Decimal:
        """Normalize monetary values to Decimal without converting via float."""
        if value is None:
            return Decimal("0.00")
        if isinstance(value, Decimal):
            return value
        return Decimal(str(value))