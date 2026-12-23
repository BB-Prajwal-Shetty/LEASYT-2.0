from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.models.category import Category
from app.schemas.category import CategoryResponse
from app.services.category_service import (
    get_active_category_by_slug,
    list_active_categories,
)

router = APIRouter(prefix="/categories", tags=["Categories"])


@router.get("", response_model=list[CategoryResponse])
def list_categories(
    db: Session = Depends(get_db),
) -> list[Category]:
    """Return all active categories ordered for public browsing."""
    return list_active_categories(db)


@router.get("/{slug}", response_model=CategoryResponse)
def get_category(
    slug: str,
    db: Session = Depends(get_db),
) -> Category:
    """Return a single active category by its slug."""
    category = get_active_category_by_slug(db, slug)
    if category is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Category not found.",
        )
    return category