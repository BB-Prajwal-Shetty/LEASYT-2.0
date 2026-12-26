import logging

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import InvalidTokenError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.rate_limit import (
    acquire_login_rate_limit,
    clear_failed_login,
    enforce_register_rate_limit,
    mark_login_failed,
    release_login_lease,
)
from app.core.security import SecurityConfigurationError, decode_access_token
from app.database.connection import get_db
from app.models.user import User
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse, UserResponse
from app.services.auth_service import (
    authenticate_user,
    create_user_access_token,
    register_user,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["Authentication"])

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


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Validate the Bearer access token and return the active customer account."""
    if (
        credentials is None
        or credentials.scheme.lower() != "bearer"
        or not credentials.credentials.strip()
    ):
        raise _unauthorized_exception("Not authenticated.")

    try:
        payload = decode_access_token(credentials.credentials, expected_type="access")
    except SecurityConfigurationError as exc:
        logger.error("JWT configuration error during customer token validation.")
        raise _auth_service_unavailable_exception() from exc
    except InvalidTokenError as exc:
        raise _unauthorized_exception("Invalid or expired access token.") from exc

    user_id = payload.get("sub")
    if not isinstance(user_id, str) or not user_id.strip() or user_id != user_id.strip():
        raise _unauthorized_exception("Invalid or expired access token.")

    user = db.scalar(select(User).where(User.id == user_id))
    if user is None:
        raise _unauthorized_exception("Invalid or expired access token.")

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is inactive.",
        )

    return user

def get_optional_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> User | None:
    """Return the active customer when credentials are supplied; otherwise None."""
    if "authorization" not in request.headers:
        return None

    return get_current_user(credentials=credentials, db=db)


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
def register(
    data: RegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> User:
    """Register a new customer account."""
    enforce_register_rate_limit(request)
    return register_user(db, data)


@router.post("/login", response_model=TokenResponse)
def login(
    data: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Authenticate a customer and issue a Bearer access token."""
    lease = acquire_login_rate_limit(request, data.email, is_admin=False)
    try:
        user = authenticate_user(db, data.email, data.password)
        access_token = create_user_access_token(user)
    except HTTPException as exc:
        if exc.status_code == status.HTTP_401_UNAUTHORIZED:
            mark_login_failed(lease)
        else:
            release_login_lease(lease)
        raise
    except SecurityConfigurationError as exc:
        release_login_lease(lease)
        logger.error("JWT configuration error during customer login.")
        raise _auth_service_unavailable_exception() from exc
    except Exception:
        release_login_lease(lease)
        raise

    clear_failed_login(lease)
    return TokenResponse(access_token=access_token)


@router.get("/me", response_model=UserResponse)
def read_current_user(
    current_user: User = Depends(get_current_user),
) -> User:
    """Return the authenticated customer's profile."""
    return current_user