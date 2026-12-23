
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.database.connection import get_db
from app.schemas.customer_request import (
    CustomerRequestCreate,
    CustomerRequestListResponse,
    CustomerRequestResponse,
)
from app.services.customer_request_service import (
    get_customer_request_detail,
    list_customer_requests,
    submit_customer_request,
)

router = APIRouter(tags=["Customer Requests"])


@router.post(
    "/orders/{order_id}/requests",
    response_model=CustomerRequestResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_customer_request(
    order_id: str,
    payload: CustomerRequestCreate,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return submit_customer_request(
        db=db,
        user=current_user,
        order_id=order_id,
        payload=payload,
    )


@router.get(
    "/requests",
    response_model=CustomerRequestListResponse,
)
def get_customer_requests(
    offset: int = Query(0, ge=0),
    limit: int = Query(10, ge=1, le=50),
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return list_customer_requests(
        db=db,
        user=current_user,
        offset=offset,
        limit=limit,
    )


@router.get(
    "/requests/{request_id}",
    response_model=CustomerRequestResponse,
)
def get_customer_request(
    request_id: str,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_customer_request_detail(
        db=db,
        user=current_user,
        request_id=request_id,
    )
