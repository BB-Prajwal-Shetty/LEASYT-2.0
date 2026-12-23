from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.models.product import Product
from app.schemas.product import ProductListResponse, ProductResponse
from app.services.product_service import (
    get_active_product_by_slug,
    list_active_products,
)

router = APIRouter(prefix="/products", tags=["Products"])


@router.get("", response_model=ProductListResponse)
def list_products(
    category_slug: str | None = Query(default=None),
    search: str | None = Query(default=None),
    featured: bool | None = Query(default=None),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> ProductListResponse:
    """Return a paginated, filtered list of active products in active categories."""
    items, total = list_active_products(
        db,
        category_slug=category_slug,
        search=search,
        featured=featured,
        skip=skip,
        limit=limit,
    )
    return ProductListResponse(
        items=items,
        total=total,
        skip=skip,
        limit=limit,
    )


@router.get("/{slug}", response_model=ProductResponse)
def get_product(
    slug: str,
    db: Session = Depends(get_db),
) -> Product:
    """Return a single active product (in an active category) by its slug."""
    product = get_active_product_by_slug(db, slug)
    if product is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Product not found.",
        )
    return product