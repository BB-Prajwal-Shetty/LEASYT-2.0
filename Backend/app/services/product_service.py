from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload
from sqlalchemy.sql.elements import ColumnElement

from app.models.category import Category
from app.models.product import Product


def _escape_like_term(value: str) -> str:
    """Escape SQL LIKE wildcard characters so search input matches literally."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _build_active_product_filters(
    *,
    category_slug: str | None = None,
    search: str | None = None,
    featured: bool | None = None,
) -> list[ColumnElement[bool]]:
    """Build SQLAlchemy WHERE predicates for active public product queries."""
    conditions: list[ColumnElement[bool]] = [
        Product.is_active.is_(True),
        Category.is_active.is_(True),
    ]

    if category_slug is not None:
        normalized_category_slug = category_slug.strip().lower()
        if normalized_category_slug:
            conditions.append(Category.slug == normalized_category_slug)

    if search is not None:
        normalized_search = search.strip()
        if normalized_search:
            pattern = f"%{_escape_like_term(normalized_search)}%"
            conditions.append(
                or_(
                    Product.name.ilike(pattern, escape="\\"),
                    Product.description.ilike(pattern, escape="\\"),
                    Category.name.ilike(pattern, escape="\\"),
                    Category.slug.ilike(pattern, escape="\\"),
                )
            )

    if featured is not None:
        conditions.append(Product.is_featured.is_(featured))

    return conditions


def list_active_products(
    db: Session,
    *,
    category_slug: str | None = None,
    search: str | None = None,
    featured: bool | None = None,
    skip: int = 0,
    limit: int = 20,
) -> tuple[list[Product], int]:
    """Return a paginated list of active products (in active categories) and total count."""
    conditions = _build_active_product_filters(
        category_slug=category_slug,
        search=search,
        featured=featured,
    )

    count_stmt = (
        select(func.count(Product.id))
        .join(Category, Product.category_id == Category.id)
        .where(*conditions)
    )
    total = int(db.scalar(count_stmt) or 0)

    if total == 0 or skip >= total:
        return [], total

    items_stmt = (
        select(Product)
        .join(Category, Product.category_id == Category.id)
        .options(
            selectinload(Product.category),
            selectinload(Product.images),
            selectinload(Product.attributes),
        )
        .where(*conditions)
        .order_by(Product.name.asc())
        .offset(skip)
        .limit(limit)
    )
    items = list(db.scalars(items_stmt).all())
    return items, total


def get_active_product_by_slug(db: Session, slug: str) -> Product | None:
    """Return an active product (with an active category) matching the normalized slug."""
    normalized_slug = slug.strip().lower()
    if not normalized_slug:
        return None

    stmt = (
        select(Product)
        .join(Category, Product.category_id == Category.id)
        .options(
            selectinload(Product.category),
            selectinload(Product.images),
            selectinload(Product.attributes),
        )
        .where(
            Product.slug == normalized_slug,
            Product.is_active.is_(True),
            Category.is_active.is_(True),
        )
    )
    return db.scalar(stmt)