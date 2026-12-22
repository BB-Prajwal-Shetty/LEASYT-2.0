from collections.abc import Generator
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.core import security
from app.database.base import Base
from app.database.connection import get_db
from app.main import app
from app.models.user import User

AUTH_PREFIX = "/api/v1/auth"
TEST_JWT_SECRET = "test-only-jwt-secret-key-for-leasyt-auth-tests-32bytes"
TEST_JWT_ALGORITHM = "HS256"
TEST_ACCESS_TOKEN_EXPIRE_MINUTES = 30

DEFAULT_FULL_NAME = "Aarav Sharma"
DEFAULT_EMAIL = "aarav.sharma@example.com"
DEFAULT_PASSWORD = "StrongPassword123!"
DEFAULT_PHONE = "+919876543210"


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
    """Provide a SQLAlchemy session for direct test assertions and setup."""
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


def _register_customer(
    client: TestClient,
    *,
    full_name: str = DEFAULT_FULL_NAME,
    email: str = DEFAULT_EMAIL,
    password: str = DEFAULT_PASSWORD,
    phone: str | None = DEFAULT_PHONE,
):
    payload: dict[str, object] = {
        "full_name": full_name,
        "email": email,
        "password": password,
    }
    if phone is not None:
        payload["phone"] = phone
    return client.post(f"{AUTH_PREFIX}/register", json=payload)


def _login_customer(
    client: TestClient,
    *,
    email: str = DEFAULT_EMAIL,
    password: str = DEFAULT_PASSWORD,
):
    return client.post(
        f"{AUTH_PREFIX}/login",
        json={"email": email, "password": password},
    )


def _deactivate_user(db_session: Session, email: str = DEFAULT_EMAIL) -> User:
    user = db_session.scalar(select(User).where(User.email == email))
    assert user is not None
    user.is_active = False
    db_session.commit()
    db_session.refresh(user)
    return user


# --- Registration tests ---


def test_register_customer_success(client: TestClient, db_session: Session) -> None:
    response = _register_customer(client)

    assert response.status_code == 201
    data = response.json()

    assert data["id"]
    assert data["full_name"] == DEFAULT_FULL_NAME
    assert data["email"] == DEFAULT_EMAIL
    assert data["phone"] == DEFAULT_PHONE
    assert data["is_active"] is True
    assert data["email_verified"] is False
    assert "created_at" in data
    assert "password" not in data
    assert "password_hash" not in data

    user = db_session.scalar(select(User).where(User.email == DEFAULT_EMAIL))
    assert user is not None
    assert user.id == data["id"]
    assert user.full_name == DEFAULT_FULL_NAME
    assert user.phone == DEFAULT_PHONE
    assert user.is_active is True
    assert user.email_verified is False


def test_register_normalizes_email(client: TestClient, db_session: Session) -> None:
    response = _register_customer(client, email="  Aarav.Sharma@Example.COM  ")

    assert response.status_code == 201
    data = response.json()
    assert data["email"] == DEFAULT_EMAIL

    user = db_session.scalar(select(User).where(User.id == data["id"]))
    assert user is not None
    assert user.email == DEFAULT_EMAIL


def test_register_stores_hashed_password_not_plaintext(
    client: TestClient,
    db_session: Session,
) -> None:
    response = _register_customer(client)
    assert response.status_code == 201

    user = db_session.scalar(select(User).where(User.email == DEFAULT_EMAIL))
    assert user is not None
    assert user.password_hash != DEFAULT_PASSWORD
    assert DEFAULT_PASSWORD not in user.password_hash
    assert user.password_hash.startswith("$argon2id$")


def test_register_password_hash_verifies_correct_password(
    client: TestClient,
    db_session: Session,
) -> None:
    response = _register_customer(client)
    assert response.status_code == 201

    user = db_session.scalar(select(User).where(User.email == DEFAULT_EMAIL))
    assert user is not None
    assert security.verify_password(DEFAULT_PASSWORD, user.password_hash) is True
    assert security.verify_password("WrongPassword123!", user.password_hash) is False


def test_register_duplicate_email_returns_409(
    client: TestClient,
    db_session: Session,
) -> None:
    first = _register_customer(client, email=DEFAULT_EMAIL)
    assert first.status_code == 201

    duplicate = _register_customer(client, email="  AARAV.SHARMA@EXAMPLE.COM  ")
    assert duplicate.status_code == 409
    assert duplicate.json()["detail"] == "An account with this email already exists."

    users = db_session.scalars(select(User).where(User.email == DEFAULT_EMAIL)).all()
    assert len(users) == 1


def test_register_short_password_returns_422(
    client: TestClient,
    db_session: Session,
) -> None:
    response = _register_customer(client, password="Short1!")

    assert response.status_code == 422
    assert db_session.scalars(select(User)).all() == []


def test_register_invalid_email_returns_422(
    client: TestClient,
    db_session: Session,
) -> None:
    response = _register_customer(client, email="not-an-email")

    assert response.status_code == 422
    assert db_session.scalars(select(User)).all() == []


# --- Login tests ---


def test_login_success_returns_bearer_token(client: TestClient) -> None:
    register_response = _register_customer(client)
    assert register_response.status_code == 201
    user_id = register_response.json()["id"]

    login_response = _login_customer(client, email="  AARAV.SHARMA@Example.com ")

    assert login_response.status_code == 200
    token_data = login_response.json()
    assert token_data["token_type"] == "bearer"
    assert isinstance(token_data["access_token"], str)
    assert token_data["access_token"].strip() != ""

    payload = security.decode_access_token(token_data["access_token"])
    assert payload["sub"] == user_id
    assert payload["type"] == security.ACCESS_TOKEN_TYPE
    assert "iat" in payload
    assert "exp" in payload


def test_login_wrong_password_returns_401(client: TestClient) -> None:
    register_response = _register_customer(client)
    assert register_response.status_code == 201

    login_response = _login_customer(client, password="WrongPassword123!")

    assert login_response.status_code == 401
    assert login_response.headers.get("www-authenticate") == "Bearer"
    assert login_response.json()["detail"] == "Invalid email or password."


def test_login_unknown_email_returns_401(client: TestClient) -> None:
    login_response = _login_customer(
        client,
        email="unknown@example.com",
        password=DEFAULT_PASSWORD,
    )

    assert login_response.status_code == 401
    assert login_response.headers.get("www-authenticate") == "Bearer"
    assert login_response.json()["detail"] == "Invalid email or password."


def test_login_inactive_account_returns_403(
    client: TestClient,
    db_session: Session,
) -> None:
    register_response = _register_customer(client)
    assert register_response.status_code == 201
    _deactivate_user(db_session)

    login_response = _login_customer(client)

    assert login_response.status_code == 403
    assert login_response.json()["detail"] == "User account is inactive."


# --- Authenticated /me tests ---


def test_me_requires_authentication(client: TestClient) -> None:
    response = client.get(f"{AUTH_PREFIX}/me")

    assert response.status_code == 401
    assert response.headers.get("www-authenticate") == "Bearer"
    assert response.json()["detail"] == "Not authenticated."


def test_me_rejects_non_bearer_scheme(client: TestClient) -> None:
    response = client.get(
        f"{AUTH_PREFIX}/me",
        headers={"Authorization": "Basic dXNlcjpwYXNz"},
    )

    assert response.status_code == 401
    assert response.headers.get("www-authenticate") == "Bearer"
    assert response.json()["detail"] == "Not authenticated."


def test_me_returns_authenticated_customer_profile(client: TestClient) -> None:
    register_response = _register_customer(client)
    assert register_response.status_code == 201
    registered = register_response.json()

    login_response = _login_customer(client)
    assert login_response.status_code == 200
    token = login_response.json()["access_token"]

    me_response = client.get(
        f"{AUTH_PREFIX}/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert me_response.status_code == 200
    profile = me_response.json()
    assert profile["id"] == registered["id"]
    assert profile["full_name"] == DEFAULT_FULL_NAME
    assert profile["email"] == DEFAULT_EMAIL
    assert profile["phone"] == DEFAULT_PHONE
    assert profile["is_active"] is True
    assert profile["email_verified"] is False
    assert profile["created_at"] == registered["created_at"]


def test_me_never_exposes_password_or_hash(
    client: TestClient,
    db_session: Session,
) -> None:
    register_response = _register_customer(client)
    assert register_response.status_code == 201

    user = db_session.scalar(select(User).where(User.email == DEFAULT_EMAIL))
    assert user is not None

    login_response = _login_customer(client)
    assert login_response.status_code == 200
    token = login_response.json()["access_token"]

    me_response = client.get(
        f"{AUTH_PREFIX}/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert me_response.status_code == 200
    profile = me_response.json()
    assert "password" not in profile
    assert "password_hash" not in profile
    assert DEFAULT_PASSWORD not in me_response.text
    assert user.password_hash not in me_response.text


def test_me_rejects_malformed_jwt(client: TestClient) -> None:
    response = client.get(
        f"{AUTH_PREFIX}/me",
        headers={"Authorization": "Bearer not-a-valid-jwt"},
    )

    assert response.status_code == 401
    assert response.headers.get("www-authenticate") == "Bearer"
    assert response.json()["detail"] == "Invalid or expired access token."


def test_me_rejects_wrong_token_type(
    client: TestClient,
    jwt_settings: SimpleNamespace,
) -> None:
    register_response = _register_customer(client)
    assert register_response.status_code == 201
    user_id = register_response.json()["id"]

    now = datetime.now(UTC)
    wrong_type_token = jwt.encode(
        {
            "sub": user_id,
            "iat": now,
            "exp": now + timedelta(minutes=15),
            "type": "not-access",
        },
        jwt_settings.JWT_SECRET_KEY,
        algorithm=jwt_settings.JWT_ALGORITHM,
    )

    response = client.get(
        f"{AUTH_PREFIX}/me",
        headers={"Authorization": f"Bearer {wrong_type_token}"},
    )

    assert response.status_code == 401
    assert response.headers.get("www-authenticate") == "Bearer"
    assert response.json()["detail"] == "Invalid or expired access token."


def test_me_rejects_expired_jwt(
    client: TestClient,
    jwt_settings: SimpleNamespace,
) -> None:
    register_response = _register_customer(client)
    assert register_response.status_code == 201
    user_id = register_response.json()["id"]

    now = datetime.now(UTC)
    expired_token = jwt.encode(
        {
            "sub": user_id,
            "iat": now - timedelta(minutes=10),
            "exp": now - timedelta(minutes=5),
            "type": security.ACCESS_TOKEN_TYPE,
        },
        jwt_settings.JWT_SECRET_KEY,
        algorithm=jwt_settings.JWT_ALGORITHM,
    )

    response = client.get(
        f"{AUTH_PREFIX}/me",
        headers={"Authorization": f"Bearer {expired_token}"},
    )

    assert response.status_code == 401
    assert response.headers.get("www-authenticate") == "Bearer"
    assert response.json()["detail"] == "Invalid or expired access token."


def test_me_rejects_inactive_account(
    client: TestClient,
    db_session: Session,
) -> None:
    register_response = _register_customer(client)
    assert register_response.status_code == 201

    login_response = _login_customer(client)
    assert login_response.status_code == 200
    token = login_response.json()["access_token"]

    _deactivate_user(db_session)

    me_response = client.get(
        f"{AUTH_PREFIX}/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert me_response.status_code == 403
    assert me_response.json()["detail"] == "User account is inactive."