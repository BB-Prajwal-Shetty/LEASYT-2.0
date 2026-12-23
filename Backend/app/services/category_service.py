from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.category import Category


def list_active_categories(db: Session) -> list[Category]:
    """Return all active categories ordered by display_order ascending, then name ascending."""
    stmt = (
        select(Category)
        .where(Category.is_active.is_(True))
        .order_by(Category.display_order.asc(), Category.name.asc())
    )
    return list(db.scalars(stmt).all())


def get_active_category_by_slug(db: Session, slug: str) -> Category | None:
    """Return an active category matching the normalized slug, or None if not found."""
    normalized_slug = slug.strip().lower()
    if not normalized_slug:
        return None
    stmt = select(Category).where(
        Category.slug == normalized_slug,
        Category.is_active.is_(True),
    )
    return db.scalar(stmt)