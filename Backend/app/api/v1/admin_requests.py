
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.v1.admin_auth import require_admin_roles
from app.database.connection import get_db
from app.models.customer_request import (
    CustomerRequestStatus,
    CustomerRequestType,
)
from app.schemas.customer_request import (
    CustomerRequestListResponse,
    CustomerRequestResponse,
    CustomerRequestReview,
)
from app.services.customer_request_service import (
    list_admin_customer_requests,
    review_customer_request,
)

router = APIRouter(
    prefix="/admin/requests",
    tags=["Admin Customer Requests"],
)

_require_request_role = require_admin_roles(
    "super_admin",
    "warehouse_ops",
)


@router.get(
    "",
    response_model=CustomerRequestListResponse,
)
def get_admin_customer_requests(
    request_status: CustomerRequestStatus | None = Query(None, alias="status"),
    request_type: CustomerRequestType | None = Query(None, alias="type"),
    offset: int = Query(0, ge=0),
    limit: int = Query(10, ge=1, le=50),
    current_admin=Depends(_require_request_role),
    db: Session = Depends(get_db),
):
    return list_admin_customer_requests(
        db=db,
        request_status=request_status,
        request_type=request_type,
        offset=offset,
        limit=limit,
    )


@router.patch(
    "/{request_id}/review",
    response_model=CustomerRequestResponse,
)
def review_admin_customer_request(
    request_id: str,
    payload: CustomerRequestReview,
    current_admin=Depends(_require_request_role),
    db: Session = Depends(get_db),
):
    return review_customer_request(
        db=db,
        admin=current_admin,
        request_id=request_id,
        payload=payload,
    )
