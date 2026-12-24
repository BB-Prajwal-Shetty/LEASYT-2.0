from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.v1.admin_auth import require_admin_roles
from app.database.connection import get_db
from app.schemas.admin_customer import (
    AdminCustomerDetailResponse,
    AdminCustomerListResponse,
)
from app.services.admin_customer_service import (
    get_admin_customer_detail,
    list_admin_customers,
)

router = APIRouter(prefix="/admin/customers", tags=["Admin Customers"])

_require_customer_role = require_admin_roles("super_admin", "warehouse_ops")


@router.get(
    "",
    response_model=AdminCustomerListResponse,
    dependencies=[Depends(_require_customer_role)],
)
def get_admin_customers(
    search: str | None = Query(default=None),
    is_active: bool | None = Query(default=None),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=10, ge=1, le=50),
    db: Session = Depends(get_db),
) -> AdminCustomerListResponse:
    """List customers with optional search and active-status filtering."""
    return list_admin_customers(
        db=db,
        search=search,
        is_active=is_active,
        offset=offset,
        limit=limit,
    )


@router.get(
    "/{customer_id}",
    response_model=AdminCustomerDetailResponse,
    dependencies=[Depends(_require_customer_role)],
)
def get_admin_customer(
    customer_id: str,
    db: Session = Depends(get_db),
) -> AdminCustomerDetailResponse:
    """Retrieve a customer's profile, saved addresses, and order summaries."""
    return get_admin_customer_detail(db=db, customer_id=customer_id)
