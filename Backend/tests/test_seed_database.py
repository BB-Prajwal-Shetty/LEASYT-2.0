"""Focused tests for F-04 Batch 2 database seeding and initial admin provisioning."""

from __future__ import annotations

from collections.abc import Iterator
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

settings = get_settings()
from app.core.security import hash_password, verify_password  # Verify verify_password helper
from app.database.base import Base  # Verify exact Base import path
from app.models.admin import AdminRole, AdminUser  # Verify exact model module path
from app.models.category import Category  # Verify exact model module path
from app.models.settings import (  # Verify exact model module path
    DeliverySettings,
    RentalSettings,
    StoreSettings,
)
from app.models.warehouse import Warehouse  # Verify exact model module path
from scripts import seed_database as seed_module
from scripts.seed_database import SeedConfigurationError, seed_database


@pytest.fixture()
def db_session() -> Iterator[Session]:
    """Provide an isolated in-memory SQLite session with foreign keys enforced."""
    engine = create_engine("sqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def _enable_sqlite_fk(dbapi_connection: object, _connection_record: object) -> None:
        cursor = dbapi_connection.cursor()  # type: ignore[attr-defined]
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    testing_session_local = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=engine,
    )
    session = testing_session_local()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture(autouse=True)
def clear_seed_env_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ensure optional seed settings start unset for every test."""
    for field in (
        "INITIAL_ADMIN_FULL_NAME",
        "INITIAL_ADMIN_EMAIL",
        "INITIAL_ADMIN_PASSWORD",
        "INITIAL_WAREHOUSE_NAME",
        "INITIAL_WAREHOUSE_CODE",
        "INITIAL_WAREHOUSE_ADDRESS",
        "INITIAL_WAREHOUSE_LOCALITY",
        "INITIAL_WAREHOUSE_CITY",
        "INITIAL_WAREHOUSE_STATE",
        "INITIAL_WAREHOUSE_POSTAL_CODE",
    ):
        monkeypatch.setattr(settings, field, None)


def _configure_admin(
    monkeypatch: pytest.MonkeyPatch,
    *,
    full_name: str = "Platform Owner",
    email: str = "  Owner@Leasyt.in ",
    password: str = "StrongPass!2026",
) -> None:
    monkeypatch.setattr(settings, "INITIAL_ADMIN_FULL_NAME", full_name)
    monkeypatch.setattr(settings, "INITIAL_ADMIN_EMAIL", email)
    monkeypatch.setattr(settings, "INITIAL_ADMIN_PASSWORD", password)


def _configure_warehouse(
    monkeypatch: pytest.MonkeyPatch,
    *,
    name: str = "Bengaluru Central Hub",
    code: str = " blr-01 ",
    address: str = "42 Residency Road",
    locality: str = "Ashok Nagar",
    city: str = "Bengaluru",
    state: str = "Karnataka",
    postal_code: str = "560025",
) -> None:
    monkeypatch.setattr(settings, "INITIAL_WAREHOUSE_NAME", name)
    monkeypatch.setattr(settings, "INITIAL_WAREHOUSE_CODE", code)
    monkeypatch.setattr(settings, "INITIAL_WAREHOUSE_ADDRESS", address)
    monkeypatch.setattr(settings, "INITIAL_WAREHOUSE_LOCALITY", locality)
    monkeypatch.setattr(settings, "INITIAL_WAREHOUSE_CITY", city)
    monkeypatch.setattr(settings, "INITIAL_WAREHOUSE_STATE", state)
    monkeypatch.setattr(settings, "INITIAL_WAREHOUSE_POSTAL_CODE", postal_code)


def test_seed_creates_initial_roles(db_session: Session) -> None:
    result = seed_database(db_session)

    roles = db_session.scalars(select(AdminRole).order_by(AdminRole.name)).all()
    assert [role.name for role in roles] == ["super_admin", "warehouse_ops"]
    assert set(result.roles_created) == {"super_admin", "warehouse_ops"}


def test_seed_preserves_existing_role_descriptions(db_session: Session) -> None:
    db_session.add(AdminRole(name="super_admin", description="Custom preserved description"))
    db_session.commit()

    result = seed_database(db_session)

    super_admin = db_session.scalar(select(AdminRole).where(AdminRole.name == "super_admin"))
    assert super_admin is not None
    assert super_admin.description == "Custom preserved description"
    assert result.roles_existing == ("super_admin",)
    assert result.roles_created == ("warehouse_ops",)


def test_seed_creates_categories_in_exact_display_order(db_session: Session) -> None:
    seed_database(db_session)

    categories = db_session.scalars(
        select(Category).order_by(Category.display_order.asc())
    ).all()
    assert [
        (cat.display_order, cat.name, cat.slug) for cat in categories
    ] == [
        (1, "Books", "books"),
        (2, "Costumes", "costumes"),
        (3, "Jewellery", "jewellery"),
        (4, "Gadgets", "gadgets"),
        (5, "Accessories", "accessories"),
    ]
    for cat in categories:
        if hasattr(cat, "description"):
            assert cat.description is None
        if hasattr(cat, "image_url"):
            assert cat.image_url is None


def test_seed_preserves_existing_categories_by_slug_and_name(db_session: Session) -> None:
    db_session.add(Category(name="Books Custom", slug="books", display_order=99))
    db_session.add(Category(name="Costumes", slug="costumes-custom", display_order=88))
    db_session.commit()

    seed_database(db_session)

    by_slug = db_session.scalar(select(Category).where(Category.slug == "books"))
    by_name = db_session.scalar(select(Category).where(Category.name == "Costumes"))
    assert by_slug is not None
    assert by_slug.name == "Books Custom"
    assert by_slug.display_order == 99
    assert by_name is not None
    assert by_name.slug == "costumes-custom"
    assert by_name.display_order == 88
    assert db_session.scalar(select(func.count()).select_from(Category)) == 5


def test_seed_initializes_store_delivery_and_rental_settings(db_session: Session) -> None:
    seed_database(db_session)

    store = db_session.scalar(select(StoreSettings))
    delivery = db_session.scalar(select(DeliverySettings))
    rental = db_session.scalar(select(RentalSettings))

    assert store is not None
    assert store.store_name == "LEASYT"
    assert store.support_email == "support@leasyt.in"
    assert store.support_phone == "+918000000000"
    assert store.location == "Bengaluru"

    assert delivery is not None
    assert delivery.service_area == "Bengaluru"
    assert delivery.estimated_delivery_days == 2
    assert Decimal(str(delivery.delivery_fee)) == Decimal("99.00")
    assert Decimal(str(delivery.free_delivery_threshold)) == Decimal("1000.00")

    assert rental is not None
    assert rental.min_rental_days == 1
    assert rental.max_rental_days == 30


def test_seed_preserves_existing_singleton_settings(db_session: Session) -> None:
    db_session.add(
        StoreSettings(
            store_name="Custom Store",
            support_email="custom@leasyt.in",
            support_phone="+919999999999",
            location="Mysuru",
        )
    )
    db_session.add(
        DeliverySettings(
            service_area="Mysuru",
            estimated_delivery_days=4,
            delivery_fee=Decimal("149.00"),
            free_delivery_threshold=Decimal("2000.00"),
        )
    )
    db_session.add(RentalSettings(min_rental_days=5, max_rental_days=21))
    db_session.commit()

    seed_database(db_session)

    store = db_session.scalar(select(StoreSettings))
    delivery = db_session.scalar(select(DeliverySettings))
    rental = db_session.scalar(select(RentalSettings))

    assert store is not None and store.store_name == "Custom Store"
    assert delivery is not None and delivery.service_area == "Mysuru"
    assert rental is not None and rental.min_rental_days == 5 and rental.max_rental_days == 21


def test_seed_creates_initial_admin_with_hashed_password_and_super_admin_role(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    raw_password = "StrongAdminPassword!2026"
    _configure_admin(
        monkeypatch,
        full_name="Initial Super Admin",
        email="  Admin@Leasyt.in ",
        password=raw_password,
    )

    result = seed_database(db_session)

    assert result.admin_status == "created"
    admin = db_session.scalar(select(AdminUser).where(AdminUser.email == "admin@leasyt.in"))
    assert admin is not None
    assert admin.full_name == "Initial Super Admin"
    assert admin.is_active is True
    assert admin.password_hash != raw_password
    assert admin.password_hash.startswith("$argon2id$")
    assert verify_password(raw_password, admin.password_hash)
    assert [role.name for role in admin.roles] == ["super_admin"]


def test_seed_skips_admin_when_all_admin_vars_absent(db_session: Session) -> None:
    result = seed_database(db_session)

    assert result.admin_status == "skipped_unconfigured"
    assert db_session.scalar(select(func.count()).select_from(AdminUser)) == 0
    assert db_session.scalar(select(func.count()).select_from(AdminRole)) == 2


@pytest.mark.parametrize(
    ("full_name", "email", "password"),
    [
        ("Admin One", None, None),
        (None, "admin@leasyt.in", None),
        (None, None, "SecretPass!1"),
        ("Admin One", "admin@leasyt.in", ""),
        ("Admin One", "   ", "SecretPass!1"),
    ],
)
def test_seed_raises_on_partial_admin_config(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
    full_name: str | None,
    email: str | None,
    password: str | None,
) -> None:
    monkeypatch.setattr(settings, "INITIAL_ADMIN_FULL_NAME", full_name)
    monkeypatch.setattr(settings, "INITIAL_ADMIN_EMAIL", email)
    monkeypatch.setattr(settings, "INITIAL_ADMIN_PASSWORD", password)

    with pytest.raises(SeedConfigurationError) as exc_info:
        seed_database(db_session)

    if password and password.strip():
        assert password not in str(exc_info.value)
    assert db_session.scalar(select(func.count()).select_from(AdminUser)) == 0


def test_seed_preserves_existing_admin_credentials_and_roles(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ops_role = AdminRole(name="warehouse_ops", description="Ops")
    db_session.add(ops_role)
    db_session.flush()

    original_hash = hash_password("ExistingAdminPass!1")
    existing_admin = AdminUser(
        full_name="Existing Admin Name",
        email="owner@leasyt.in",
        password_hash=original_hash,
        is_active=False,
    )
    existing_admin.roles.append(ops_role)
    db_session.add(existing_admin)
    db_session.commit()

    _configure_admin(
        monkeypatch,
        full_name="New Attempted Name",
        email="OWNER@LEASYT.IN",
        password="NewAttemptedPassword!2",
    )

    result = seed_database(db_session)

    assert result.admin_status == "skipped_existing"
    db_session.refresh(existing_admin)
    assert existing_admin.full_name == "Existing Admin Name"
    assert existing_admin.password_hash == original_hash
    assert existing_admin.is_active is False
    assert [role.name for role in existing_admin.roles] == ["warehouse_ops"]


def test_seed_creates_initial_warehouse_when_all_vars_configured(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _configure_warehouse(monkeypatch, code=" blr-01 ")

    result = seed_database(db_session)

    assert result.warehouse_status == "created"
    warehouse = db_session.scalar(select(Warehouse))
    assert warehouse is not None
    expected_warehouse = Warehouse(
        name="Bengaluru Central Hub",
        code=" blr-01 ",
        address="42 Residency Road",
        locality="Ashok Nagar",
        city="Bengaluru",
        state="Karnataka",
        postal_code="560025",
    )
    assert warehouse.code == expected_warehouse.code
    assert warehouse.name == "Bengaluru Central Hub"
    assert warehouse.address == "42 Residency Road"
    assert warehouse.locality == "Ashok Nagar"
    assert warehouse.city == "Bengaluru"
    assert warehouse.state == "Karnataka"
    assert warehouse.postal_code == "560025"


def test_seed_skips_warehouse_when_all_vars_absent(db_session: Session) -> None:
    result = seed_database(db_session)

    assert result.warehouse_status == "skipped_unconfigured"
    assert db_session.scalar(select(func.count()).select_from(Warehouse)) == 0


def test_seed_raises_on_partial_warehouse_config(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "INITIAL_WAREHOUSE_NAME", "Bengaluru Central Hub")
    monkeypatch.setattr(settings, "INITIAL_WAREHOUSE_CODE", "BLR-01")
    monkeypatch.setattr(settings, "INITIAL_WAREHOUSE_CITY", "Bengaluru")

    with pytest.raises(SeedConfigurationError):
        seed_database(db_session)

    assert db_session.scalar(select(func.count()).select_from(Warehouse)) == 0


def test_seed_preserves_existing_warehouse(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    existing_warehouse = Warehouse(
        name="Existing Hub",
        code="blr-01",
        address="100 MG Road",
        locality="CBD",
        city="Bengaluru",
        state="Karnataka",
        postal_code="560001",
    )
    db_session.add(existing_warehouse)
    db_session.commit()

    _configure_warehouse(monkeypatch, name="Attempted Overwrite", code=" BLR-01 ")

    result = seed_database(db_session)

    assert result.warehouse_status == "skipped_existing"
    warehouses = db_session.scalars(select(Warehouse)).all()
    assert len(warehouses) == 1
    assert warehouses[0].name == "Existing Hub"
    assert warehouses[0].address == "100 MG Road"


def test_seed_is_idempotent_on_repeated_runs(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _configure_admin(monkeypatch)
    _configure_warehouse(monkeypatch)

    first = seed_database(db_session)
    second = seed_database(db_session)

    assert first.admin_status == "created"
    assert first.warehouse_status == "created"
    assert second.admin_status == "skipped_existing"
    assert second.warehouse_status == "skipped_existing"
    assert second.roles_created == ()
    assert second.categories_created == ()

    assert db_session.scalar(select(func.count()).select_from(AdminRole)) == 2
    assert db_session.scalar(select(func.count()).select_from(Category)) == 5
    assert db_session.scalar(select(func.count()).select_from(StoreSettings)) == 1
    assert db_session.scalar(select(func.count()).select_from(DeliverySettings)) == 1
    assert db_session.scalar(select(func.count()).select_from(RentalSettings)) == 1
    assert db_session.scalar(select(func.count()).select_from(AdminUser)) == 1
    assert db_session.scalar(select(func.count()).select_from(Warehouse)) == 1


def test_seed_rolls_back_entire_transaction_on_failure(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _configure_admin(monkeypatch)

    def _fail_warehouse(_db: Session, _cfg: dict[str, str] | None) -> str:
        raise RuntimeError("Simulated failure after roles, categories, settings, and admin")

    monkeypatch.setattr(seed_module, "_seed_initial_warehouse", _fail_warehouse)

    with pytest.raises(RuntimeError, match="Simulated failure"):
        seed_database(db_session)

    assert db_session.scalar(select(func.count()).select_from(AdminRole)) == 0
    assert db_session.scalar(select(func.count()).select_from(Category)) == 0
    assert db_session.scalar(select(func.count()).select_from(StoreSettings)) == 0
    assert db_session.scalar(select(func.count()).select_from(DeliverySettings)) == 0
    assert db_session.scalar(select(func.count()).select_from(RentalSettings)) == 0
    assert db_session.scalar(select(func.count()).select_from(AdminUser)) == 0
    assert db_session.scalar(select(func.count()).select_from(Warehouse)) == 0