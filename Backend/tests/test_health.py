
from collections.abc import Generator
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.database.connection import get_db
from app.main import app


@pytest.fixture
def client() -> Generator[TestClient, None, None]:
    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()


def test_health_check_returns_ok(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200

    data = response.json()

    assert data["status"] == "ok"
    assert "app" in data
    assert "environment" in data
    assert "version" in data


def test_database_health_check_success(client: TestClient) -> None:
    mock_session = MagicMock()

    def override_get_db() -> Generator[MagicMock, None, None]:
        yield mock_session

    app.dependency_overrides[get_db] = override_get_db

    response = client.get("/api/v1/health/db")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "database": "connected",
    }

    mock_session.execute.assert_called_once()


def test_database_health_check_failure(
    client: TestClient,
) -> None:
    mock_session = MagicMock()

    mock_session.execute.side_effect = OperationalError(
        statement="SELECT 1",
        params={},
        orig=Exception("Sensitive database details"),
    )

    def override_get_db() -> Generator[MagicMock, None, None]:
        yield mock_session

    app.dependency_overrides[get_db] = override_get_db

    response = client.get("/api/v1/health/db")

    assert response.status_code == 503
    assert response.json() == {
        "status": "error",
        "database": "disconnected",
        "detail": "Database connection is unavailable.",
    }

    assert "Sensitive database details" not in response.text
