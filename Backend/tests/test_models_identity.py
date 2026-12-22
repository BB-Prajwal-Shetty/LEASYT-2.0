from collections.abc import Generator
import uuid

import pytest
from sqlalchemy import create_engine, event, inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.models import AdminRole, AdminUser, Base, User, UserAddress, admin_user_roles


@pytest.fixture
def db_session() -> Generator[Session, None, None]:
    """Create an isolated in-memory SQLite database with foreign keys enabled."""
    engine = create_engine("sqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(bind=engine, class_=Session, expire_on_commit=False)

    with session_factory() as session:
        yield session

    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def test_identity_tables_created(db_session: Session) -> None:
    inspector = inspect(db_session.get_bind())
    table_names = set(inspector.get_table_names())

    assert {
        "users",
        "user_addresses",
        "admin_roles",
        "admin_users",
        "admin_user_roles",
    }.issubset(table_names)


def test_create_user_timestamps_and_addresses_relationship(
    db_session: Session,
) -> None:
    user = User(
        full_name="Aarav Sharma",
        email="  Aarav.Sharma@Example.COM ",
        phone="+919876543210",
        password_hash="hashed_password_placeholder",
    )
    address_primary = UserAddress(
        user=user,
        full_name="Aarav Sharma",
        phone="+919876543210",
        address_line_1="12 MG Road",
        address_line_2="Apt 4B",
        locality="Indiranagar",
        landmark="Near Metro Station",
        city="Bengaluru",
        state="Karnataka",
        postal_code="560038",
        is_default=True,
    )
    address_secondary = UserAddress(
        user=user,
        full_name="Aarav Sharma",
        phone="+919876543210",
        address_line_1="45 Church Street",
        locality="Shanthala Nagar",
        city="Bengaluru",
        state="Karnataka",
        postal_code="560001",
        is_default=False,
    )

    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    assert uuid.UUID(user.id)
    assert user.email == "aarav.sharma@example.com"
    assert user.is_active is True
    assert user.email_verified is False
    assert user.created_at is not None
    assert user.updated_at is not None
    assert len(user.addresses) == 2
    assert address_primary.user.id == user.id
    assert address_secondary.user_id == user.id
    assert address_primary.created_at is not None
    assert address_primary.updated_at is not None

    user.full_name = "Aarav K. Sharma"
    db_session.commit()
    db_session.refresh(user)
    assert user.updated_at >= user.created_at

    user.addresses.remove(address_secondary)
    db_session.commit()
    assert db_session.query(UserAddress).count() == 1

    db_session.delete(user)
    db_session.commit()
    assert db_session.query(UserAddress).count() == 0


def test_create_admin_user_with_multiple_roles_and_delete_behavior(
    db_session: Session,
) -> None:
    super_admin_role = AdminRole(
        name="super_admin",
        description="Full platform access",
    )
    ops_role = AdminRole(
        name="warehouse_ops",
        description="Bengaluru warehouse operations",
    )
    admin = AdminUser(
        full_name="Priya Nair",
        email="PRIYA.NAIR@LEASYT.IN",
        password_hash="hashed_admin_password",
        roles=[super_admin_role, ops_role],
    )

    db_session.add(admin)
    db_session.commit()
    db_session.refresh(admin)
    db_session.refresh(super_admin_role)
    db_session.refresh(ops_role)

    assert uuid.UUID(admin.id)
    assert admin.email == "priya.nair@leasyt.in"
    assert admin.is_active is True
    assert admin.created_at is not None
    assert admin.updated_at is not None
    assert {role.name for role in admin.roles} == {"super_admin", "warehouse_ops"}
    assert [u.id for u in super_admin_role.admin_users] == [admin.id]
    assert [u.id for u in ops_role.admin_users] == [admin.id]

    db_session.delete(admin)
    db_session.commit()

    assert db_session.query(AdminRole).count() == 2
    assert db_session.execute(select(admin_user_roles)).all() == []


def test_duplicate_user_email_rejected(db_session: Session) -> None:
    first_user = User(
        full_name="User One",
        email="duplicate@example.com",
        password_hash="hash_1",
    )
    db_session.add(first_user)
    db_session.commit()

    second_user = User(
        full_name="User Two",
        email="  DUPLICATE@Example.com ",
        password_hash="hash_2",
    )
    db_session.add(second_user)

    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_duplicate_admin_email_and_role_name_rejected(db_session: Session) -> None:
    first_admin = AdminUser(
        full_name="Admin One",
        email="admin@leasyt.in",
        password_hash="hash_1",
    )
    first_role = AdminRole(name="catalog_manager")
    db_session.add_all([first_admin, first_role])
    db_session.commit()

    second_admin = AdminUser(
        full_name="Admin Two",
        email="ADMIN@LEASYT.IN",
        password_hash="hash_2",
    )
    db_session.add(second_admin)

    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    duplicate_role = AdminRole(name="  catalog_manager ")
    db_session.add(duplicate_role)

    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_customer_and_admin_emails_are_independent(db_session: Session) -> None:
    customer = User(
        full_name="Shared Email Person",
        email="shared@leasyt.in",
        password_hash="customer_hash",
    )
    admin = AdminUser(
        full_name="Shared Email Person",
        email="shared@leasyt.in",
        password_hash="admin_hash",
    )

    db_session.add_all([customer, admin])
    db_session.commit()

    assert customer.id != admin.id
    assert customer.email == admin.email