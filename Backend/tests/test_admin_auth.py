from collections.abc import Generator
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import jwt
import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.api.v1.admin_auth import require_admin_roles
from app.core import security
from app.database.base import Base
from app.database.connection import get_db
from app.main import app
from app.models.admin import AdminRole, AdminUser
from app.models.user import User
from app.services.admin_auth_service import ADMIN_ACCESS_TOKEN_TYPE

ADMIN_AUTH_PREFIX = "/api/v1/admin/auth"
CUSTOMER_AUTH_PREFIX = "/api/v1/auth"
TEST_JWT_SECRET = "test-only-jwt-secret-key-for-leasyt-admin-auth-32bytes"
TEST_JWT_ALGORITHM = "HS256"
TEST_ACCESS_TOKEN_EXPIRE_MINUTES = 30

DEFAULT_ADMIN_NAME = "Priya Nair"
DEFAULT_ADMIN_EMAIL = "priya.nair@leasyt.example"
DEFAULT_ADMIN_PASSWORD = "AdminStrongPassword123!"

DEFAULT_CUSTOMER_NAME = "Aarav Sharma"
DEFAULT_CUSTOMER_EMAIL = "aarav.sharma@example.com"
DEFAULT_CUSTOMER_PASSWORD = "CustomerPassword123!"


@pytest.fixture()
def jwt_settings(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """Monkeypatch JWT settings for tests without modifying .env."""
    settings = SimpleNamespace(
        JWT_SECRET_KEY=TEST_JWT_SECRET,
        JWT_ALGORITHM=TEST_JWT_ALGORITHM,
        ACCESS_TOKEN_EXPIRE_MINUTES=TEST_ACCESS_TOKEN_EXPIRE_MINUTES,
    )
    monkeypatch.setattr(security, "get_settings", lambda: settings)
    return settings


@pytest.fixture()
def db_session_factory() -> Generator[sessionmaker[Session], None, None]:
    """Create a fresh in-memory SQLite database with foreign keys enabled per test."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _enable_sqlite_foreign_keys(dbapi_connection: object, _connection_record: object) -> None:
        cursor = dbapi_connection.cursor()  # type: ignore[attr-defined]
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(bind=engine, autocommit=False, autoflush=False)

    try:
        yield session_factory
    finally:
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def db_session(
    db_session_factory: sessionmaker[Session],
) -> Generator[Session, None, None]:
    """Provide a SQLAlchemy session for direct test setup and assertions."""
    session = db_session_factory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(
    db_session_factory: sessionmaker[Session],
    jwt_settings: SimpleNamespace,
) -> Generator[TestClient, None, None]:
    """Provide a TestClient wired to the isolated test database and test JWT config."""
    _ = jwt_settings

    def _override_get_db() -> Generator[Session, None, None]:
        db = db_session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


def _create_role(
    db_session: Session,
    name: str,
    description: str | None = None,
) -> AdminRole:
    role = db_session.scalar(select(AdminRole).where(AdminRole.name == name))
    if role is not None:
        return role
    role = AdminRole(name=name, description=description)
    db_session.add(role)
    db_session.commit()
    db_session.refresh(role)
    return role


def _create_admin(
    db_session: Session,
    *,
    full_name: str = DEFAULT_ADMIN_NAME,
    email: str = DEFAULT_ADMIN_EMAIL,
    password: str = DEFAULT_ADMIN_PASSWORD,
    is_active: bool = True,
    role_names: list[str] | None = None,
) -> AdminUser:
    roles = [_create_role(db_session, name) for name in (role_names or [])]
    admin = AdminUser(
        full_name=full_name,
        email=email,
        password_hash=security.hash_password(password),
        is_active=is_active,
        roles=roles,
    )
    db_session.add(admin)
    db_session.commit()
    db_session.refresh(admin)
    return admin


def _login_admin(
    client: TestClient,
    *,
    email: str = DEFAULT_ADMIN_EMAIL,
    password: str = DEFAULT_ADMIN_PASSWORD,
):
    return client.post(
        f"{ADMIN_AUTH_PREFIX}/login",
        json={"email": email, "password": password},
    )


def _create_rbac_test_client(
    db_session_factory: sessionmaker[Session],
    *required_roles: str,
) -> TestClient:
    """Build an isolated FastAPI app to verify require_admin_roles without altering app.main."""
    rbac_app = FastAPI()

    @rbac_app.get("/protected")
    def protected_route(
        current_admin: AdminUser = Depends(require_admin_roles(*required_roles)),
    ) -> dict[str, str]:
        return {"admin_id": current_admin.id}

    def _override_get_db() -> Generator[Session, None, None]:
        db = db_session_factory()
        try:
            yield db
        finally:
            db.close()

    rbac_app.dependency_overrides[get_db] = _override_get_db
    return TestClient(rbac_app)


# --- Admin login tests ---


def test_admin_login_success_returns_admin_access_token(
    client: TestClient,
    db_session: Session,
) -> None:
    admin = _create_admin(db_session, role_names=["catalog_manager"])

    response = _login_admin(client)

    assert response.status_code == 200
    data = response.json()
    assert data["token_type"] == "bearer"
    assert isinstance(data["access_token"], str)
    assert data["access_token"].strip() != ""

    payload = security.decode_access_token(
        data["access_token"],
        expected_type=ADMIN_ACCESS_TOKEN_TYPE,
    )
    assert payload["sub"] == admin.id
    assert payload["type"] == ADMIN_ACCESS_TOKEN_TYPE
    assert "iat" in payload
    assert "exp" in payload
    assert "roles" not in payload
    assert DEFAULT_ADMIN_PASSWORD not in response.text
    assert admin.password_hash not in response.text


def test_admin_login_normalizes_email(
    client: TestClient,
    db_session: Session,
) -> None:
    _create_admin(db_session, email=DEFAULT_ADMIN_EMAIL)

    response = _login_admin(client, email="  PRIYA.NAIR@Leasyt.EXAMPLE  ")

    assert response.status_code == 200
    assert response.json()["token_type"] == "bearer"


def test_admin_login_invalid_password_returns_401(
    client: TestClient,
    db_session: Session,
) -> None:
    _create_admin(db_session)

    response = _login_admin(client, password="WrongPassword123!")

    assert response.status_code == 401
    assert response.headers.get("www-authenticate") == "Bearer"
    assert response.json()["detail"] == "Invalid email or password."


def test_admin_login_unknown_email_returns_401(client: TestClient) -> None:
    response = _login_admin(client, email="nobody@leasyt.example")

    assert response.status_code == 401
    assert response.headers.get("www-authenticate") == "Bearer"
    assert response.json()["detail"] == "Invalid email or password."


def test_admin_login_inactive_admin_returns_403_without_updating_last_login(
    client: TestClient,
    db_session: Session,
) -> None:
    admin = _create_admin(db_session, is_active=False)
    assert admin.last_login_at is None

    response = _login_admin(client)

    assert response.status_code == 403
    assert response.json()["detail"] == "Admin account is inactive."

    db_session.refresh(admin)
    assert admin.last_login_at is None


def test_admin_login_updates_last_login_at(
    client: TestClient,
    db_session: Session,
) -> None:
    admin = _create_admin(db_session)
    assert admin.last_login_at is None

    before_login = datetime.now(UTC)
    response = _login_admin(client)
    after_login = datetime.now(UTC)

    assert response.status_code == 200

    db_session.expire_all()
    updated = db_session.scalar(select(AdminUser).where(AdminUser.id == admin.id))
    assert updated is not None
    assert updated.last_login_at is not None

    recorded = (
        updated.last_login_at.replace(tzinfo=UTC)
        if updated.last_login_at.tzinfo is None
        else updated.last_login_at.astimezone(UTC)
    )
    assert before_login - timedelta(seconds=1) <= recorded <= after_login + timedelta(seconds=1)


# --- Admin /me & token validation tests ---


def test_admin_me_returns_profile_and_sorted_roles_without_secrets(
    client: TestClient,
    db_session: Session,
) -> None:
    admin = _create_admin(db_session, role_names=["support", "catalog_manager"])

    login_response = _login_admin(client)
    assert login_response.status_code == 200
    token = login_response.json()["access_token"]

    me_response = client.get(
        f"{ADMIN_AUTH_PREFIX}/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert me_response.status_code == 200
    data = me_response.json()
    assert data["id"] == admin.id
    assert data["full_name"] == DEFAULT_ADMIN_NAME
    assert data["email"] == DEFAULT_ADMIN_EMAIL
    assert data["is_active"] is True
    assert data["roles"] == ["catalog_manager", "support"]
    assert data["last_login_at"] is not None
    assert "password" not in data
    assert "password_hash" not in data
    assert DEFAULT_ADMIN_PASSWORD not in me_response.text
    assert admin.password_hash not in me_response.text


def test_admin_me_missing_token_returns_401(client: TestClient) -> None:
    response = client.get(f"{ADMIN_AUTH_PREFIX}/me")

    assert response.status_code == 401
    assert response.headers.get("www-authenticate") == "Bearer"
    assert response.json()["detail"] == "Not authenticated."


def test_admin_me_malformed_token_returns_401(client: TestClient) -> None:
    response = client.get(
        f"{ADMIN_AUTH_PREFIX}/me",
        headers={"Authorization": "Bearer not-a-valid-jwt"},
    )

    assert response.status_code == 401
    assert response.headers.get("www-authenticate") == "Bearer"
    assert response.json()["detail"] == "Invalid or expired admin access token."


def test_admin_me_expired_token_returns_401(
    client: TestClient,
    db_session: Session,
    jwt_settings: SimpleNamespace,
) -> None:
    admin = _create_admin(db_session)

    now = datetime.now(UTC)
    expired_token = jwt.encode(
        {
            "sub": admin.id,
            "iat": now - timedelta(minutes=10),
            "exp": now - timedelta(minutes=5),
            "type": ADMIN_ACCESS_TOKEN_TYPE,
        },
        jwt_settings.JWT_SECRET_KEY,
        algorithm=jwt_settings.JWT_ALGORITHM,
    )

    response = client.get(
        f"{ADMIN_AUTH_PREFIX}/me",
        headers={"Authorization": f"Bearer {expired_token}"},
    )

    assert response.status_code == 401
    assert response.headers.get("www-authenticate") == "Bearer"
    assert response.json()["detail"] == "Invalid or expired admin access token."


def test_customer_token_rejected_by_admin_endpoint(
    client: TestClient,
    db_session: Session,
) -> None:
    register_response = client.post(
        f"{CUSTOMER_AUTH_PREFIX}/register",
        json={
            "full_name": DEFAULT_CUSTOMER_NAME,
            "email": DEFAULT_CUSTOMER_EMAIL,
            "password": DEFAULT_CUSTOMER_PASSWORD,
        },
    )
    assert register_response.status_code == 201

    login_response = client.post(
        f"{CUSTOMER_AUTH_PREFIX}/login",
        json={
            "email": DEFAULT_CUSTOMER_EMAIL,
            "password": DEFAULT_CUSTOMER_PASSWORD,
        },
    )
    assert login_response.status_code == 200
    customer_token = login_response.json()["access_token"]

    # Ensure even if a matching admin row doesn't exist or exists, type isolation blocks access.
    _create_admin(db_session, email=DEFAULT_ADMIN_EMAIL)

    response = client.get(
        f"{ADMIN_AUTH_PREFIX}/me",
        headers={"Authorization": f"Bearer {customer_token}"},
    )

    assert response.status_code == 401
    assert response.headers.get("www-authenticate") == "Bearer"


def test_admin_token_rejected_by_customer_endpoint(
    client: TestClient,
    db_session: Session,
) -> None:
    _create_admin(db_session)

    admin_login_response = _login_admin(client)
    assert admin_login_response.status_code == 200
    admin_token = admin_login_response.json()["access_token"]

    # Also ensure customer table has a record so failure is strictly due to token type.
    customer = User(
        full_name=DEFAULT_CUSTOMER_NAME,
        email=DEFAULT_CUSTOMER_EMAIL,
        password_hash=security.hash_password(DEFAULT_CUSTOMER_PASSWORD),
        is_active=True,
        email_verified=False,
    )
    db_session.add(customer)
    db_session.commit()

    response = client.get(
        f"{CUSTOMER_AUTH_PREFIX}/me",
        headers={"Authorization": f"Bearer {admin_token}"},
    )

    assert response.status_code == 401
    assert response.headers.get("www-authenticate") == "Bearer"


def test_inactive_admin_rejected_with_previously_issued_token(
    client: TestClient,
    db_session: Session,
) -> None:
    admin = _create_admin(db_session, role_names=["super_admin"])

    login_response = _login_admin(client)
    assert login_response.status_code == 200
    token = login_response.json()["access_token"]

    admin.is_active = False
    db_session.commit()

    me_response = client.get(
        f"{ADMIN_AUTH_PREFIX}/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert me_response.status_code == 403
    assert me_response.json()["detail"] == "Admin account is inactive."


# --- RBAC dependency & live role update tests ---


def test_require_admin_roles_allows_authorized_admin(
    client: TestClient,
    db_session: Session,
    db_session_factory: sessionmaker[Session],
) -> None:
    admin = _create_admin(db_session, role_names=["operations"])

    login_response = _login_admin(client)
    assert login_response.status_code == 200
    token = login_response.json()["access_token"]

    rbac_client = _create_rbac_test_client(db_session_factory, "super_admin", "operations")
    response = rbac_client.get(
        "/protected",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert response.json() == {"admin_id": admin.id}


def test_require_admin_roles_forbids_admin_without_required_role(
    client: TestClient,
    db_session: Session,
    db_session_factory: sessionmaker[Session],
) -> None:
    _create_admin(db_session, role_names=["support"])

    login_response = _login_admin(client)
    assert login_response.status_code == 200
    token = login_response.json()["access_token"]

    rbac_client = _create_rbac_test_client(db_session_factory, "super_admin")
    response = rbac_client.get(
        "/protected",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "Insufficient admin permissions."


def test_role_changes_reflected_without_issuing_new_token(
    client: TestClient,
    db_session: Session,
    db_session_factory: sessionmaker[Session],
) -> None:
    admin = _create_admin(db_session, role_names=["support"])

    login_response = _login_admin(client)
    assert login_response.status_code == 200
    token = login_response.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    rbac_client = _create_rbac_test_client(db_session_factory, "finance")

    # Initially lacks the finance role.
    assert rbac_client.get("/protected", headers=headers).status_code == 403
    assert client.get(f"{ADMIN_AUTH_PREFIX}/me", headers=headers).json()["roles"] == ["support"]

    # Grant finance role in DB without issuing a new token.
    finance_role = _create_role(db_session, "finance")
    admin.roles.append(finance_role)
    db_session.commit()

    assert rbac_client.get("/protected", headers=headers).status_code == 200
    assert client.get(f"{ADMIN_AUTH_PREFIX}/me", headers=headers).json()["roles"] == [
        "finance",
        "support",
    ]

    # Revoke finance role in DB without issuing a new token.
    admin.roles = [role for role in admin.roles if role.name != "finance"]
    db_session.commit()

    assert rbac_client.get("/protected", headers=headers).status_code == 403
    assert client.get(f"{ADMIN_AUTH_PREFIX}/me", headers=headers).json()["roles"] == ["support"]


def test_no_public_admin_registration_endpoint(client: TestClient) -> None:
    response = client.post(
        f"{ADMIN_AUTH_PREFIX}/register",
        json={
            "full_name": "Unauthorized Admin",
            "email": "attacker@leasyt.example",
            "password": "StrongPassword123!",
        },
    )

    assert response.status_code in (404, 405)