from datetime import UTC, datetime

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from app.core.security import create_access_token, verify_password
from app.models.admin import AdminUser

ADMIN_ACCESS_TOKEN_TYPE = "admin_access"


def _normalize_email(email: str) -> str:
    """Normalize an administrator email address for consistent lookup."""
    return email.strip().lower()


def get_admin_by_id(db: Session, admin_id: str) -> AdminUser | None:
    """Load an administrator by ID along with current database roles."""
    return db.scalar(
        select(AdminUser)
        .options(selectinload(AdminUser.roles))
        .where(AdminUser.id == admin_id)
    )


def get_admin_role_names(admin: AdminUser) -> set[str]:
    """Return the normalized set of currently assigned role names for an admin."""
    return {
        role.name.strip()
        for role in admin.roles
        if isinstance(role.name, str) and role.name.strip()
    }


def authenticate_admin(db: Session, email: str, password: str) -> AdminUser:
    """Authenticate an administrator, verify active status, and update last_login_at."""
    normalized_email = _normalize_email(email)
    admin = db.scalar(
        select(AdminUser)
        .options(selectinload(AdminUser.roles))
        .where(AdminUser.email == normalized_email)
    )

    if admin is None or not verify_password(password, admin.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not admin.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin account is inactive.",
        )

    admin.last_login_at = datetime.now(UTC)
    try:
        db.add(admin)
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to complete login.",
        ) from exc

    db.refresh(admin)
    return admin


def create_admin_access_token(admin: AdminUser) -> str:
    """Generate a signed admin JWT with the distinct admin_access token type."""
    return create_access_token(
        subject=admin.id,
        token_type=ADMIN_ACCESS_TOKEN_TYPE,
    )