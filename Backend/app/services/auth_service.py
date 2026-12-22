from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import create_access_token, hash_password, verify_password
from app.models.user import User
from app.schemas.auth import RegisterRequest


def _normalize_email(email: str) -> str:
    """Normalize an email address for consistent lookup and storage."""
    return email.strip().lower()


def _is_unique_conflict(db: Session, normalized_email: str) -> bool:
    """Check whether an IntegrityError represents a duplicate-email conflict."""
    existing_id = db.scalar(select(User.id).where(User.email == normalized_email))
    return existing_id is not None


def register_user(db: Session, data: RegisterRequest) -> User:
    """Register a new customer account with a hashed password."""
    normalized_email = _normalize_email(data.email)

    existing_user = db.scalar(select(User).where(User.email == normalized_email))
    if existing_user is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    user = User(
        full_name=data.full_name,
        email=normalized_email,
        phone=data.phone,
        password_hash=hash_password(data.password),
        is_active=True,
        email_verified=False,
    )

    try:
        db.add(user)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if _is_unique_conflict(db, normalized_email):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email already exists.",
            ) from exc
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to complete registration.",
        ) from exc

    db.refresh(user)
    return user


def authenticate_user(db: Session, email: str, password: str) -> User:
    """Authenticate a customer by email and password and ensure the account is active."""
    normalized_email = _normalize_email(email)
    user = db.scalar(select(User).where(User.email == normalized_email))

    if user is None or not verify_password(password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is inactive.",
        )

    return user


def create_user_access_token(user: User) -> str:
    """Generate a signed JWT access token for the given customer."""
    return create_access_token(subject=user.id)