import logging
from collections.abc import Callable

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import InvalidTokenError
from sqlalchemy.orm import Session

from app.core.rate_limit import (
    acquire_login_rate_limit,
    clear_failed_login,
    mark_login_failed,
    release_login_lease,
)
from app.core.security import SecurityConfigurationError, decode_access_token
from app.database.connection import get_db
from app.models.admin import AdminUser
from app.schemas.admin_auth import (
    AdminLoginRequest,
    AdminTokenResponse,
    AdminUserResponse,
)
from app.services.admin_auth_service import (
    ADMIN_ACCESS_TOKEN_TYPE,
    authenticate_admin,
    create_admin_access_token,
    get_admin_by_id,
    get_admin_role_names,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin/auth", tags=["Admin Authentication"])

_bearer_scheme = HTTPBearer(auto_error=False)
_UNAUTHORIZED_HEADERS = {"WWW-Authenticate": "Bearer"}


def _unauthorized_exception(detail: str) -> HTTPException:
    """Build a standardized 401 HTTPException with a Bearer challenge header."""
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers=_UNAUTHORIZED_HEADERS,
    )


def _auth_service_unavailable_exception() -> HTTPException:
    """Build a safe 500 HTTPException without exposing configuration details."""
    return HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail="Authentication service is temporarily unavailable.",
    )


def get_current_admin(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> AdminUser:
    """Validate an admin Bearer token, load current DB state, and verify active status."""
    if (
        credentials is None
        or credentials.scheme.lower() != "bearer"
        or not credentials.credentials.strip()
    ):
        raise _unauthorized_exception("Not authenticated.")

    try:
        payload = decode_access_token(
            credentials.credentials,
            expected_type=ADMIN_ACCESS_TOKEN_TYPE,
        )
    except SecurityConfigurationError as exc:
        logger.error("JWT configuration error during admin token validation.")
        raise _auth_service_unavailable_exception() from exc
    except InvalidTokenError as exc:
        raise _unauthorized_exception("Invalid or expired admin access token.") from exc

    admin_id = payload.get("sub")
    if not isinstance(admin_id, str) or not admin_id.strip() or admin_id != admin_id.strip():
        raise _unauthorized_exception("Invalid or expired admin access token.")

    admin = get_admin_by_id(db, admin_id)
    if admin is None:
        raise _unauthorized_exception("Invalid or expired admin access token.")

    if not admin.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin account is inactive.",
        )

    return admin


def require_admin_roles(*role_names: str) -> Callable[[AdminUser], AdminUser]:
    """Return a dependency requiring the authenticated admin to hold at least one role."""
    cleaned_roles: list[str] = []
    for role_name in role_names:
        if not isinstance(role_name, str) or not role_name.strip():
            raise ValueError("Role names must be non-empty strings.")
        cleaned_roles.append(role_name.strip())

    if not cleaned_roles:
        raise ValueError("At least one role name must be provided.")

    required_roles = frozenset(cleaned_roles)

    def _role_checker(
        current_admin: AdminUser = Depends(get_current_admin),
    ) -> AdminUser:
        admin_roles = get_admin_role_names(current_admin)
        if not admin_roles.intersection(required_roles):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient admin permissions.",
            )
        return current_admin

    return _role_checker


@router.post("/login", response_model=AdminTokenResponse)
def admin_login(
    data: AdminLoginRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> AdminTokenResponse:
    """Authenticate an administrator and issue an admin_access Bearer token."""
    lease = acquire_login_rate_limit(request, data.email, is_admin=True)
    try:
        admin = authenticate_admin(db, data.email, data.password)
        access_token = create_admin_access_token(admin)
    except HTTPException as exc:
        if exc.status_code == status.HTTP_401_UNAUTHORIZED:
            mark_login_failed(lease)
        else:
            release_login_lease(lease)
        raise
    except SecurityConfigurationError as exc:
        release_login_lease(lease)
        logger.error("JWT configuration error during admin login.")
        raise _auth_service_unavailable_exception() from exc
    except Exception:
        release_login_lease(lease)
        raise

    clear_failed_login(lease)
    return AdminTokenResponse(access_token=access_token)


@router.get("/me", response_model=AdminUserResponse)
def read_current_admin(
    current_admin: AdminUser = Depends(get_current_admin),
) -> AdminUser:
    """Return the authenticated administrator's profile and current role names."""
    return current_admin