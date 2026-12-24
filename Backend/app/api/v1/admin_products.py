from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.v1.admin_auth import require_admin_roles
from app.database.connection import get_db
from app.schemas.admin_product import (
    AdminProductCreateRequest,
    AdminProductListResponse,
    AdminProductResponse,
    AdminProductStatusUpdateRequest,
    AdminProductUpdateRequest,
)
from app.services.admin_product_service import (
    create_admin_product,
    get_admin_product_by_id,
    list_admin_products,
    set_admin_product_status,
    update_admin_product,
)

router = APIRouter(prefix="/admin/products", tags=["Admin Products"])

_require_product_read_role = require_admin_roles(
    "super_admin",
    "warehouse_ops",
)
_require_product_write_role = require_admin_roles("super_admin")


@router.get(
    "",
    response_model=AdminProductListResponse,
    dependencies=[Depends(_require_product_read_role)],
)
def get_admin_products(
    category_id: str | None = Query(default=None),
    search: str | None = Query(default=None),
    is_active: bool | None = Query(default=None),
    featured: bool | None = Query(default=None),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> AdminProductListResponse:
    """List products (active and inactive) for administrators."""
    items, total = list_admin_products(
        db=db,
        category_id=category_id,
        search=search,
        is_active=is_active,
        featured=featured,
        skip=skip,
        limit=limit,
    )
    return AdminProductListResponse(
        items=[AdminProductResponse.model_validate(item) for item in items],
        total=total,
        skip=skip,
        limit=limit,
    )


@router.get(
    "/{product_id}",
    response_model=AdminProductResponse,
    dependencies=[Depends(_require_product_read_role)],
)
def get_admin_product(
    product_id: str,
    db: Session = Depends(get_db),
) -> AdminProductResponse:
    """Retrieve a single product's full admin details by ID."""
    product = get_admin_product_by_id(db=db, product_id=product_id)
    return AdminProductResponse.model_validate(product)


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=AdminProductResponse,
    dependencies=[Depends(_require_product_write_role)],
)
def create_product(
    payload: AdminProductCreateRequest,
    db: Session = Depends(get_db),
) -> AdminProductResponse:
    """Create a new rental product (super_admin only)."""
    product = create_admin_product(db=db, payload=payload)
    return AdminProductResponse.model_validate(product)


@router.patch(
    "/{product_id}",
    response_model=AdminProductResponse,
    dependencies=[Depends(_require_product_write_role)],
)
def update_product(
    product_id: str,
    payload: AdminProductUpdateRequest,
    db: Session = Depends(get_db),
) -> AdminProductResponse:
    """Partially update an existing product (super_admin only)."""
    product = update_admin_product(db=db, product_id=product_id, payload=payload)
    return AdminProductResponse.model_validate(product)


@router.patch(
    "/{product_id}/status",
    response_model=AdminProductResponse,
    dependencies=[Depends(_require_product_write_role)],
)
def update_product_status(
    product_id: str,
    payload: AdminProductStatusUpdateRequest,
    db: Session = Depends(get_db),
) -> AdminProductResponse:
    """Activate or deactivate a product (super_admin only)."""
    product = set_admin_product_status(
        db=db,
        product_id=product_id,
        is_active=payload.is_active,
    )
    return AdminProductResponse.model_validate(product)