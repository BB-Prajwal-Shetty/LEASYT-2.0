from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.database.base import Base
from app.database.connection import get_db
from app.main import app
from app.models.category import Category

CATEGORIES_PREFIX = "/api/v1/categories"
EXPECTED_CATEGORY_FIELDS = {"id", "name", "slug", "description", "image_url"}


@pytest.fixture()
def test_engine() -> Generator[Engine, None, None]:
    """Create an isolated in-memory SQLite engine per test."""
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
    try:
        yield engine
    finally:
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def db_session_factory(test_engine: Engine) -> sessionmaker[Session]:
    """Session factory bound to the shared test_engine."""
    return sessionmaker(bind=test_engine, autocommit=False, autoflush=False)


@pytest.fixture()
def db_session(
    db_session_factory: sessionmaker[Session],
) -> Generator[Session, None, None]:
    """Provide a SQLAlchemy session sharing test_engine with TestClient."""
    session = db_session_factory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(
    db_session_factory: sessionmaker[Session],
) -> Generator[TestClient, None, None]:
    """Provide a TestClient wired to the isolated test database."""

    def _override_get_db() -> Generator[Session, None, None]:
        db = db_session_factory()
        try:
            yield db
        finally:
            db.close()

    previous_override = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = _override_get_db
    try:
        yield TestClient(app)
    finally:
        if previous_override is None:
            app.dependency_overrides.pop(get_db, None)
        else:
            app.dependency_overrides[get_db] = previous_override


def _create_category(
    db_session: Session,
    *,
    name: str,
    slug: str,
    description: str | None = None,
    image_url: str | None = None,
    display_order: int = 0,
    is_active: bool = True,
) -> Category:
    category = Category(
        name=name,
        slug=slug,
        description=description,
        image_url=image_url,
        display_order=display_order,
        is_active=is_active,
    )
    db_session.add(category)
    db_session.commit()
    db_session.refresh(category)
    return category


def test_list_categories_returns_active_categories(
    client: TestClient,
    db_session: Session,
) -> None:
    cat_a = _create_category(
        db_session,
        name="Furniture",
        slug="furniture",
        description="Home and office furniture",
        image_url="https://example.com/furniture.jpg",
        display_order=1,
        is_active=True,
    )
    cat_b = _create_category(
        db_session,
        name="Appliances",
        slug="appliances",
        description=None,
        image_url=None,
        display_order=2,
        is_active=True,
    )

    response = client.get(CATEGORIES_PREFIX)

    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)
    assert len(data) == 2
    assert [item["id"] for item in data] == [cat_a.id, cat_b.id]
    assert data[0] == {
        "id": cat_a.id,
        "name": cat_a.name,
        "slug": cat_a.slug,
        "description": cat_a.description,
        "image_url": cat_a.image_url,
    }
    assert data[1] == {
        "id": cat_b.id,
        "name": cat_b.name,
        "slug": cat_b.slug,
        "description": None,
        "image_url": None,
    }


def test_list_categories_ordering_by_display_order_then_name(
    client: TestClient,
    db_session: Session,
) -> None:
    _create_category(db_session, name="Electronics", slug="electronics", display_order=2)
    _create_category(db_session, name="Workstation", slug="workstation", display_order=1)
    _create_category(db_session, name="Appliances", slug="appliances", display_order=1)
    _create_category(db_session, name="Bedroom", slug="bedroom", display_order=0)
    _create_category(db_session, name="Air Purifiers", slug="air-purifiers", display_order=2)

    response = client.get(CATEGORIES_PREFIX)

    assert response.status_code == 200
    data = response.json()
    assert [item["name"] for item in data] == [
        "Bedroom",
        "Appliances",
        "Workstation",
        "Air Purifiers",
        "Electronics",
    ]


def test_list_categories_excludes_inactive_categories(
    client: TestClient,
    db_session: Session,
) -> None:
    active = _create_category(
        db_session,
        name="Living Room",
        slug="living-room",
        display_order=1,
        is_active=True,
    )
    _create_category(
        db_session,
        name="Archived Gear",
        slug="archived-gear",
        display_order=0,
        is_active=False,
    )

    response = client.get(CATEGORIES_PREFIX)

    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["id"] == active.id
    assert data[0]["slug"] == "living-room"


def test_get_category_by_slug_success(
    client: TestClient,
    db_session: Session,
) -> None:
    category = _create_category(
        db_session,
        name="Home Appliances",
        slug="home-appliances",
        description="Fridges, washing machines, and more",
        image_url="https://example.com/appliances.jpg",
        display_order=1,
        is_active=True,
    )

    response = client.get(f"{CATEGORIES_PREFIX}/home-appliances")

    assert response.status_code == 200
    assert response.json() == {
        "id": category.id,
        "name": category.name,
        "slug": category.slug,
        "description": category.description,
        "image_url": category.image_url,
    }


def test_get_missing_category_returns_404(client: TestClient) -> None:
    response = client.get(f"{CATEGORIES_PREFIX}/does-not-exist")

    assert response.status_code == 404
    assert response.json()["detail"] == "Category not found."


def test_get_inactive_category_returns_404(
    client: TestClient,
    db_session: Session,
) -> None:
    _create_category(
        db_session,
        name="Discontinued",
        slug="discontinued",
        display_order=1,
        is_active=False,
    )

    response = client.get(f"{CATEGORIES_PREFIX}/discontinued")

    assert response.status_code == 404
    assert response.json()["detail"] == "Category not found."


def test_category_responses_contain_only_public_fields(
    client: TestClient,
    db_session: Session,
) -> None:
    _create_category(
        db_session,
        name="Office Chairs",
        slug="office-chairs",
        description="Ergonomic chairs",
        image_url="https://example.com/chairs.jpg",
        display_order=3,
        is_active=True,
    )

    list_response = client.get(CATEGORIES_PREFIX)
    assert list_response.status_code == 200
    list_data = list_response.json()
    assert len(list_data) == 1
    assert set(list_data[0].keys()) == EXPECTED_CATEGORY_FIELDS

    detail_response = client.get(f"{CATEGORIES_PREFIX}/office-chairs")
    assert detail_response.status_code == 200
    assert set(detail_response.json().keys()) == EXPECTED_CATEGORY_FIELDS