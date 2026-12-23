
from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.user import User, UserAddress
from app.schemas.address import AddressCreateRequest, AddressUpdateRequest

def _lock_customer(db: Session, user_id: str) -> None:
    """Serialize address mutations for a customer on databases supporting row locks."""
    customer = db.scalar(
        select(User)
        .where(User.id == user_id)
        .with_for_update()
    )
    if customer is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Customer not found.",
        )

def _get_owned_address(db: Session, user_id: str, address_id: str) -> UserAddress:
    address = db.scalar(
        select(UserAddress).where(
            UserAddress.id == address_id,
            UserAddress.user_id == user_id,
        )
    )
    if address is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Address not found.",
        )
    return address

def _clear_default_addresses(
    db: Session,
    user_id: str,
    *,
    exclude_address_id: str | None = None,
) -> None:
    stmt = (
        update(UserAddress)
        .where(
            UserAddress.user_id == user_id,
            UserAddress.is_default.is_(True),
        )
        .values(is_default=False)
    )
    if exclude_address_id is not None:
        stmt = stmt.where(UserAddress.id != exclude_address_id)
    db.execute(stmt)

def list_addresses(db: Session, user: User) -> list[UserAddress]:
    """Return the customer's addresses with the default address first."""
    stmt = (
        select(UserAddress)
        .where(UserAddress.user_id == user.id)
        .order_by(
            UserAddress.is_default.desc(),
            UserAddress.created_at.asc(),
            UserAddress.id.asc(),
        )
    )
    return list(db.scalars(stmt).all())

def get_address(db: Session, user: User, address_id: str) -> UserAddress:
    """Return one address owned by the authenticated customer."""
    return _get_owned_address(db, user.id, address_id)

def create_address(
    db: Session,
    user: User,
    data: AddressCreateRequest,
) -> UserAddress:
    """Create an address and maintain the customer's default address."""
    try:
        _lock_customer(db, user.id)

        has_existing = (
            db.scalar(
                select(UserAddress.id)
                .where(UserAddress.user_id == user.id)
                .limit(1)
            )
            is not None
        )
        make_default = not has_existing or data.is_default

        if make_default and has_existing:
            _clear_default_addresses(db, user.id)

        address = UserAddress(
            user_id=user.id,
            full_name=data.full_name,
            phone=data.phone,
            address_line_1=data.address_line_1,
            address_line_2=data.address_line_2,
            locality=data.locality,
            landmark=data.landmark,
            city=data.city,
            state=data.state,
            postal_code=data.postal_code,
            is_default=make_default,
        )
        db.add(address)
        db.commit()
        db.refresh(address)
        return address
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while creating address.",
        ) from exc
    except Exception:
        db.rollback()
        raise

def update_address(
    db: Session,
    user: User,
    address_id: str,
    data: AddressUpdateRequest,
) -> UserAddress:
    """Partially update an address without resetting omitted fields."""
    try:
        _lock_customer(db, user.id)
        address = _get_owned_address(db, user.id, address_id)
        updates = data.model_dump(exclude_unset=True)

        if updates.get("is_default") is False and address.is_default:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Set another address as default before changing this address.",
            )

        if not updates:
            return address

        has_changes = any(
            getattr(address, field) != value
            for field, value in updates.items()
        )
        if not has_changes:
            return address

        if updates.get("is_default") is True and not address.is_default:
            _clear_default_addresses(
                db,
                user.id,
                exclude_address_id=address.id,
            )

        for field, value in updates.items():
            setattr(address, field, value)

        db.commit()
        db.refresh(address)
        return address
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while updating address.",
        ) from exc
    except Exception:
        db.rollback()
        raise

def set_default_address(
    db: Session,
    user: User,
    address_id: str,
) -> UserAddress:
    """Set the selected address as the customer's only default."""
    try:
        _lock_customer(db, user.id)
        address = _get_owned_address(db, user.id, address_id)

        if address.is_default:
            return address

        _clear_default_addresses(
            db,
            user.id,
            exclude_address_id=address.id,
        )
        address.is_default = True
        db.commit()
        db.refresh(address)
        return address
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while setting default address.",
        ) from exc
    except Exception:
        db.rollback()
        raise

def delete_address(
    db: Session,
    user: User,
    address_id: str,
) -> None:
    """Delete an address and promote the oldest remaining address if necessary."""
    try:
        _lock_customer(db, user.id)
        address = _get_owned_address(db, user.id, address_id)
        was_default = address.is_default

        db.delete(address)
        db.flush()

        if was_default:
            next_default = db.scalar(
                select(UserAddress)
                .where(UserAddress.user_id == user.id)
                .order_by(
                    UserAddress.created_at.asc(),
                    UserAddress.id.asc(),
                )
                .limit(1)
            )
            if next_default is not None:
                next_default.is_default = True

        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while deleting address.",
        ) from exc
    except Exception:
        db.rollback()
        raise
