
from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.database.connection import get_db
from app.models import User
from app.schemas.address import (
    AddressCreateRequest,
    AddressResponse,
    AddressUpdateRequest,
)
from app.services.address_service import (
    create_address,
    delete_address,
    get_address,
    list_addresses,
    set_default_address,
    update_address,
)

router = APIRouter(prefix="/addresses", tags=["Addresses"])

@router.get("", response_model=list[AddressResponse])
def get_customer_addresses(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[AddressResponse]:
    return list_addresses(db=db, user=current_user)

@router.post(
    "",
    response_model=AddressResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_customer_address(
    payload: AddressCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AddressResponse:
    return create_address(db=db, user=current_user, data=payload)

@router.get("/{address_id}", response_model=AddressResponse)
def get_customer_address(
    address_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AddressResponse:
    return get_address(db=db, user=current_user, address_id=address_id)

@router.put("/{address_id}", response_model=AddressResponse)
def update_customer_address(
    address_id: str,
    payload: AddressUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AddressResponse:
    return update_address(
        db=db,
        user=current_user,
        address_id=address_id,
        data=payload,
    )

@router.patch("/{address_id}/default", response_model=AddressResponse)
def make_customer_address_default(
    address_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AddressResponse:
    return set_default_address(
        db=db,
        user=current_user,
        address_id=address_id,
    )

@router.delete(
    "/{address_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def remove_customer_address(
    address_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    delete_address(db=db, user=current_user, address_id=address_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)