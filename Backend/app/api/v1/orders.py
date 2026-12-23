from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.database.connection import get_db
from app.models import User
from app.schemas.order import OrderCreateRequest, OrderCreateResponse
from app.services.order_service import create_order

router = APIRouter(prefix="/orders", tags=["Orders"])


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=OrderCreateResponse,
)
def place_order(
    payload: OrderCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderCreateResponse:
    return create_order(
        db=db,
        user=current_user,
        request=payload,
    )