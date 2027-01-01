
from collections.abc import Generator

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
from app.models import UserAddress

TEST_JWT_SECRET = "test-only-jwt-secret-key-for-leasyt-auth-tests-32bytes"
DEFAULT_PASSWORD = "CustomerStrongPassword123!"


@pytest.fixture(autouse=True)
def override_jwt_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = type(
        "Settings",
        (),
        {
            "JWT_SECRET_KEY": TEST_JWT_SECRET,
            "JWT_ALGORITHM": "HS256",
            "ACCESS_TOKEN_EXPIRE_MINUTES": 30,
        },
    )()
    monkeypatch.setattr(security, "get_settings", lambda: settings)


@pytest.fixture()
def db_session_factory() -> Generator[sessionmaker[Session], None, None]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _enable_foreign_keys(connection, _record) -> None:
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine, autocommit=False, autoflush=False)

    try:
        yield factory
    finally:
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def client(
    db_session_factory: sessionmaker[Session],
) -> Generator[TestClient, None, None]:
    def override_get_db() -> Generator[Session, None, None]:
        session = db_session_factory()
        try:
            yield session
        finally:
            session.close()

    previous = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        if previous is not None:
            app.dependency_overrides[get_db] = previous
        else:
            app.dependency_overrides.pop(get_db, None)


@pytest.fixture()
def db_session(
    db_session_factory: sessionmaker[Session],
) -> Generator[Session, None, None]:
    session = db_session_factory()
    try:
        yield session
    finally:
        session.close()


def _login_customer(
    client: TestClient,
    email: str = "address.customer@leasyt.example",
) -> dict[str, str]:
    password = DEFAULT_PASSWORD

    register = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Address Customer",
            "email": email,
            "password": password,
        },
    )
    assert register.status_code in (200, 201)

    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert login.status_code == 200

    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def _address_payload(**overrides) -> dict:
    payload = {
        "full_name": "Aarav Sharma",
        "phone": "9876543210",
        "address_line_1": "12 Main Road",
        "address_line_2": "Flat 2A",
        "locality": "Koramangala",
        "landmark": "Near Metro Station",
        "city": "Bengaluru",
        "state": "Karnataka",
        "postal_code": "560034",
    }
    payload.update(overrides)
    return payload


def test_address_endpoints_require_authentication(client: TestClient) -> None:
    response = client.get("/api/v1/addresses")
    assert response.status_code == 401


def test_first_address_is_automatically_default(client: TestClient) -> None:
    headers = _login_customer(client)

    response = client.post(
        "/api/v1/addresses",
        json=_address_payload(is_default=False),
        headers=headers,
    )

    assert response.status_code == 201
    assert response.json()["is_default"] is True


def test_second_address_does_not_replace_default_by_default(
    client: TestClient,
) -> None:
    headers = _login_customer(client)

    first = client.post(
        "/api/v1/addresses",
        json=_address_payload(),
        headers=headers,
    )
    second = client.post(
        "/api/v1/addresses",
        json=_address_payload(
            address_line_1="45 Second Road",
            is_default=False,
        ),
        headers=headers,
    )

    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["is_default"] is True
    assert second.json()["is_default"] is False


def test_customer_can_list_and_get_own_addresses(
    client: TestClient,
) -> None:
    headers = _login_customer(client)

    created = client.post(
        "/api/v1/addresses",
        json=_address_payload(),
        headers=headers,
    )
    address_id = created.json()["id"]

    listing = client.get("/api/v1/addresses", headers=headers)
    detail = client.get(
        f"/api/v1/addresses/{address_id}",
        headers=headers,
    )

    assert listing.status_code == 200
    assert len(listing.json()) == 1
    assert detail.status_code == 200
    assert detail.json()["id"] == address_id


def test_customer_can_partially_update_address(
    client: TestClient,
) -> None:
    headers = _login_customer(client)

    created = client.post(
        "/api/v1/addresses",
        json=_address_payload(),
        headers=headers,
    )
    address_id = created.json()["id"]

    response = client.put(
        f"/api/v1/addresses/{address_id}",
        json={"city": "Mysuru"},
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["city"] == "Mysuru"
    assert response.json()["phone"] == "9876543210"


def test_customer_can_change_default_address(
    client: TestClient,
) -> None:
    headers = _login_customer(client)

    first = client.post(
        "/api/v1/addresses",
        json=_address_payload(),
        headers=headers,
    ).json()

    second = client.post(
        "/api/v1/addresses",
        json=_address_payload(
            address_line_1="45 Second Road",
            is_default=False,
        ),
        headers=headers,
    ).json()

    response = client.patch(
        f"/api/v1/addresses/{second['id']}/default",
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["is_default"] is True

    addresses = client.get(
        "/api/v1/addresses",
        headers=headers,
    ).json()

    defaults = [item for item in addresses if item["is_default"]]
    assert len(defaults) == 1
    assert defaults[0]["id"] == second["id"]


def test_customer_cannot_unset_current_default_address(
    client: TestClient,
) -> None:
    headers = _login_customer(client)

    created = client.post(
        "/api/v1/addresses",
        json=_address_payload(),
        headers=headers,
    ).json()

    response = client.put(
        f"/api/v1/addresses/{created['id']}",
        json={"is_default": False},
        headers=headers,
    )

    assert response.status_code == 400


def test_deleting_default_promotes_oldest_remaining_address(
    client: TestClient,
) -> None:
    headers = _login_customer(client)

    first = client.post(
        "/api/v1/addresses",
        json=_address_payload(),
        headers=headers,
    ).json()

    second = client.post(
        "/api/v1/addresses",
        json=_address_payload(
            address_line_1="45 Second Road",
            is_default=False,
        ),
        headers=headers,
    ).json()

    response = client.delete(
        f"/api/v1/addresses/{first['id']}",
        headers=headers,
    )

    assert response.status_code == 204

    remaining = client.get(
        "/api/v1/addresses",
        headers=headers,
    ).json()

    assert len(remaining) == 1
    assert remaining[0]["id"] == second["id"]
    assert remaining[0]["is_default"] is True


def test_customer_cannot_access_another_customers_address(
    client: TestClient,
) -> None:
    first_headers = _login_customer(client, "first@leasyt.example")

    created = client.post(
        "/api/v1/addresses",
        json=_address_payload(),
        headers=first_headers,
    ).json()

    second_headers = _login_customer(client, "second@leasyt.example")

    response = client.get(
        f"/api/v1/addresses/{created['id']}",
        headers=second_headers,
    )

    assert response.status_code == 404


def test_invalid_address_payload_is_rejected(
    client: TestClient,
) -> None:
    headers = _login_customer(client)

    response = client.post(
        "/api/v1/addresses",
        json=_address_payload(phone="   "),
        headers=headers,
    )

    assert response.status_code == 422

@pytest.mark.parametrize(
    "postal_code",
    [
        "56003",
        "5600345",
        "ABCDEF",
        "5600A4",
    ],
)
def test_address_creation_rejects_invalid_postal_code(
    client: TestClient,
    postal_code: str,
) -> None:
    headers = _login_customer(client)

    response = client.post(
        "/api/v1/addresses",
        json=_address_payload(postal_code=postal_code),
        headers=headers,
    )

    assert response.status_code == 422


def test_address_creation_accepts_valid_postal_code(
    client: TestClient,
) -> None:
    headers = _login_customer(client)

    response = client.post(
        "/api/v1/addresses",
        json=_address_payload(postal_code="560034"),
        headers=headers,
    )

    assert response.status_code == 201
    assert response.json()["postal_code"] == "560034"


def test_address_update_rejects_invalid_postal_code(
    client: TestClient,
) -> None:
    headers = _login_customer(client)

    created = client.post(
        "/api/v1/addresses",
        json=_address_payload(),
        headers=headers,
    )
    address_id = created.json()["id"]

    response = client.put(
        f"/api/v1/addresses/{address_id}",
        json={"postal_code": "5600A4"},
        headers=headers,
    )

    assert response.status_code == 422


def test_empty_address_update_is_rejected(
    client: TestClient,
) -> None:
    headers = _login_customer(client)

    created = client.post(
        "/api/v1/addresses",
        json=_address_payload(),
        headers=headers,
    ).json()

    response = client.put(
        f"/api/v1/addresses/{created['id']}",
        json={},
        headers=headers,
    )

    assert response.status_code == 422


def test_security_headers_are_present(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.headers["strict-transport-security"] == "max-age=31536000"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert response.headers["permissions-policy"] == (
        "camera=(), microphone=(), geolocation=()"
    )
