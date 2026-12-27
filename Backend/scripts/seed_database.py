"""Explicit, idempotent database seeding script for LEASYT.

Run manually via:
    python -m scripts.seed_database
"""

from __future__ import annotations

from decimal import Decimal
from dataclasses import dataclass
import logging
import sys
from typing import Any, TypeVar

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings

settings = get_settings()
from app.core.security import hash_password
from app.database.connection import SessionLocal
from app.models.admin import AdminRole, AdminUser  # Verify exact model module path
from app.models.category import Category  # Verify exact model module path
from app.models.settings import (  # Verify exact model module path
    DeliverySettings,
    RentalSettings,
    StoreSettings,
)
from app.models.warehouse import Warehouse  # Verify exact model module path
from app.services import admin_settings_service

logger = logging.getLogger(__name__)

TSettingsModel = TypeVar(
    "TSettingsModel",
    StoreSettings,
    DeliverySettings,
    RentalSettings,
)

INITIAL_ADMIN_ROLES = ("super_admin", "warehouse_ops")

INITIAL_CATEGORIES: tuple[tuple[int, str, str], ...] = (
    (1, "Books", "books"),
    (2, "Costumes", "costumes"),
    (3, "Jewellery", "jewellery"),
    (4, "Gadgets", "gadgets"),
    (5, "Accessories", "accessories"),
)


class SeedConfigurationError(ValueError):
    """Raised when partial optional seed configuration is provided."""


@dataclass(frozen=True)
class SeedResult:
    """Non-sensitive summary of a database seeding run."""

    roles_created: tuple[str, ...]
    roles_existing: tuple[str, ...]
    categories_created: tuple[str, ...]
    categories_existing: tuple[str, ...]
    settings_initialized: bool
    admin_status: str
    warehouse_status: str


def _collect_required_group(
    group_name: str,
    fields: dict[str, str | None],
    *,
    secret_keys: frozenset[str] = frozenset(),
) -> dict[str, str] | None:
    """Return validated config values when all fields are set, or None if all are empty.

    Raises SeedConfigurationError if only a subset of fields is provided.
    Secret values are preserved without stripping and never included in error messages.
    """
    present: dict[str, str] = {}
    missing: list[str] = []

    for key, raw_value in fields.items():
        if raw_value is None or not raw_value.strip():
            missing.append(key)
        else:
            present[key] = raw_value if key in secret_keys else raw_value.strip()

    if not present:
        return None

    if missing:
        raise SeedConfigurationError(
            f"Incomplete {group_name} configuration. "
            f"Provide all required variables or leave all unset. "
            f"Missing: {', '.join(missing)}"
        )

    return present


def _read_admin_config() -> dict[str, str] | None:
    return _collect_required_group(
        "initial administrator",
        {
            "INITIAL_ADMIN_FULL_NAME": settings.INITIAL_ADMIN_FULL_NAME,
            "INITIAL_ADMIN_EMAIL": settings.INITIAL_ADMIN_EMAIL,
            "INITIAL_ADMIN_PASSWORD": settings.INITIAL_ADMIN_PASSWORD,
        },
        secret_keys=frozenset({"INITIAL_ADMIN_PASSWORD"}),
    )


def _read_warehouse_config() -> dict[str, str] | None:
    return _collect_required_group(
        "initial warehouse",
        {
            "INITIAL_WAREHOUSE_NAME": settings.INITIAL_WAREHOUSE_NAME,
            "INITIAL_WAREHOUSE_CODE": settings.INITIAL_WAREHOUSE_CODE,
            "INITIAL_WAREHOUSE_ADDRESS": settings.INITIAL_WAREHOUSE_ADDRESS,
            "INITIAL_WAREHOUSE_LOCALITY": settings.INITIAL_WAREHOUSE_LOCALITY,
            "INITIAL_WAREHOUSE_CITY": settings.INITIAL_WAREHOUSE_CITY,
            "INITIAL_WAREHOUSE_STATE": settings.INITIAL_WAREHOUSE_STATE,
            "INITIAL_WAREHOUSE_POSTAL_CODE": settings.INITIAL_WAREHOUSE_POSTAL_CODE,
        },
    )


def _seed_roles(db: Session) -> tuple[tuple[str, ...], tuple[str, ...]]:
    created: list[str] = []
    existing: list[str] = []

    for role_name in INITIAL_ADMIN_ROLES:
        role = db.scalar(select(AdminRole).where(AdminRole.name == role_name))
        if role is not None:
            existing.append(role_name)
            continue

        db.add(AdminRole(name=role_name))
        created.append(role_name)

    db.flush()
    return tuple(created), tuple(existing)


def _seed_categories(db: Session) -> tuple[tuple[str, ...], tuple[str, ...]]:
    created: list[str] = []
    existing: list[str] = []

    for display_order, name, slug in INITIAL_CATEGORIES:
        category = db.scalar(
            select(Category).where(
                or_(Category.slug == slug, Category.name == name)
            )
        )
        if category is not None:
            existing.append(category.slug)
            continue

        db.add(
            Category(
                name=name,
                slug=slug,
                display_order=display_order,
            )
        )
        created.append(slug)

    db.flush()
    return tuple(created), tuple(existing)


def _ensure_singleton_setting(
    db: Session,
    model_cls: type[TSettingsModel],
    defaults: dict[str, Any],
) -> None:
    existing = db.scalar(
        select(model_cls).where(model_cls.singleton_key == 1)
    )
    if existing is not None:
        return

    db.add(model_cls(singleton_key=1, **defaults))
    db.flush()


def _seed_settings(db: Session) -> None:
    _ensure_singleton_setting(
        db,
        StoreSettings,
        {
            "store_name": "LEASYT",
            "support_email": "support@leasyt.in",
            "support_phone": "+918000000000",
            "location": "Bengaluru",
        },
    )

    _ensure_singleton_setting(
        db,
        DeliverySettings,
        {
            "service_area": "Bengaluru",
            "estimated_delivery_days": 2,
            "delivery_fee": Decimal("99.00"),
            "free_delivery_threshold": Decimal("1000.00"),
        },
    )

    _ensure_singleton_setting(
        db,
        RentalSettings,
        {
            "min_rental_days": 1,
            "max_rental_days": 30,
        },
    )


def _seed_initial_admin(db: Session, admin_cfg: dict[str, str] | None) -> str:
    if admin_cfg is None:
        return "skipped_unconfigured"

    normalized_email = admin_cfg["INITIAL_ADMIN_EMAIL"].strip().lower()
    existing_admin = db.scalar(
        select(AdminUser).where(AdminUser.email == normalized_email)
    )
    if existing_admin is not None:
        return "skipped_existing"

    super_admin_role = db.scalar(
        select(AdminRole).where(AdminRole.name == "super_admin")
    )
    if super_admin_role is None:
        raise RuntimeError("Required role 'super_admin' was not found during seeding.")

    admin_user = AdminUser(
        full_name=admin_cfg["INITIAL_ADMIN_FULL_NAME"],
        email=normalized_email,
        password_hash=hash_password(admin_cfg["INITIAL_ADMIN_PASSWORD"]),
        is_active=True,
    )
    admin_user.roles.append(super_admin_role)  # Verify relationship name on AdminUser
    db.add(admin_user)
    db.flush()
    return "created"


def _seed_initial_warehouse(db: Session, warehouse_cfg: dict[str, str] | None) -> str:
    if warehouse_cfg is None:
        return "skipped_unconfigured"

    # Construct the complete Warehouse model so its own code validation/normalization runs
    # without instantiating an incomplete Warehouse object.
    # Verify exact Warehouse column names (e.g. address vs address_line1).
    candidate_warehouse = Warehouse(
        name=warehouse_cfg["INITIAL_WAREHOUSE_NAME"],
        code=warehouse_cfg["INITIAL_WAREHOUSE_CODE"],
        address=warehouse_cfg["INITIAL_WAREHOUSE_ADDRESS"],
        locality=warehouse_cfg["INITIAL_WAREHOUSE_LOCALITY"],
        city=warehouse_cfg["INITIAL_WAREHOUSE_CITY"],
        state=warehouse_cfg["INITIAL_WAREHOUSE_STATE"],
        postal_code=warehouse_cfg["INITIAL_WAREHOUSE_POSTAL_CODE"],
    )

    existing_warehouse = db.scalar(
        select(Warehouse).where(Warehouse.code == candidate_warehouse.code)
    )
    if existing_warehouse is not None:
        return "skipped_existing"

    db.add(candidate_warehouse)
    db.flush()
    return "created"


def seed_database(db: Session) -> SeedResult:
    """Execute the full LEASYT database seed inside a single transaction boundary."""
    admin_cfg = _read_admin_config()
    warehouse_cfg = _read_warehouse_config()

    try:
        roles_created, roles_existing = _seed_roles(db)
        categories_created, categories_existing = _seed_categories(db)
        _seed_settings(db)
        admin_status = _seed_initial_admin(db, admin_cfg)
        warehouse_status = _seed_initial_warehouse(db, warehouse_cfg)
        db.commit()
    except Exception:
        db.rollback()
        raise

    return SeedResult(
        roles_created=roles_created,
        roles_existing=roles_existing,
        categories_created=categories_created,
        categories_existing=categories_existing,
        settings_initialized=True,
        admin_status=admin_status,
        warehouse_status=warehouse_status,
    )


def main() -> int:
    """CLI entry point for explicit database seeding."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
    )

    db: Session = SessionLocal()
    try:
        result = seed_database(db)
    except SeedConfigurationError as exc:
        logger.error("Seed configuration error: %s", exc)
        return 1
    except Exception:
        logger.exception("Database seeding failed; transaction rolled back.")
        return 1
    finally:
        db.close()

    logger.info(
        "Database seed completed: roles_created=%s roles_existing=%s "
        "categories_created=%s categories_existing=%s settings_initialized=%s "
        "admin=%s warehouse=%s",
        list(result.roles_created),
        list(result.roles_existing),
        list(result.categories_created),
        list(result.categories_existing),
        result.settings_initialized,
        result.admin_status,
        result.warehouse_status,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())