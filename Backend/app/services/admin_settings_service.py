from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.admin import AdminUser
from app.models.category import Category
from app.models.settings import (
    CategoryDepositSetting,
    DeliverySettings,
    NotificationPreference,
    RentalSettings,
    StoreSettings,
)
from app.schemas.admin_settings import (
    CategoryDepositSettingUpdateRequest,
    DeliverySettingsUpdateRequest,
    NotificationPreferenceUpdateRequest,
    RentalSettingsUpdateRequest,
    StoreSettingsUpdateRequest,
)

_SINGLETON_KEY = 1


def _build_required_defaults(
    model_cls: type,
    fallbacks: dict[str, object],
) -> dict[str, object]:
    """Return fallback values only for non-nullable columns without model defaults."""
    kwargs: dict[str, object] = {}
    for field_name, fallback_value in fallbacks.items():
        column = model_cls.__table__.columns.get(field_name)
        if (
            column is not None
            and not column.nullable
            and column.default is None
            and column.server_default is None
        ):
            kwargs[field_name] = fallback_value
    return kwargs


def _commit_singleton_init(
    db: Session,
    model_cls: type,
    instance: object,
):
    db.add(instance)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        existing = db.scalar(
            select(model_cls).where(model_cls.singleton_key == _SINGLETON_KEY)
        )
        if existing is not None:
            return existing
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while initializing settings.",
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while initializing settings.",
        ) from exc

    db.refresh(instance)
    return instance


def get_store_settings(db: Session) -> StoreSettings:
    """Return the singleton store settings record, creating it with defaults if absent."""
    existing = db.scalar(
        select(StoreSettings).where(StoreSettings.singleton_key == _SINGLETON_KEY)
    )
    if existing is not None:
        return existing

    defaults = _build_required_defaults(
        StoreSettings,
        {
            "store_name": "LEASYT",
            "support_email": "support@leasyt.in",
            "support_phone": "+918000000000",
            "location": "Bengaluru",
        },
    )
    return _commit_singleton_init(
        db,
        StoreSettings,
        StoreSettings(singleton_key=_SINGLETON_KEY, **defaults),
    )


def update_store_settings(
    db: Session,
    payload: StoreSettingsUpdateRequest,
) -> StoreSettings:
    """Update singleton store settings using a complete validated payload."""
    settings = get_store_settings(db)
    settings.store_name = payload.store_name
    settings.support_email = payload.support_email
    settings.support_phone = payload.support_phone
    settings.location = payload.location

    try:
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while updating store settings.",
        ) from exc

    db.refresh(settings)
    return settings


def get_delivery_settings(db: Session) -> DeliverySettings:
    """Return the singleton delivery settings record, creating it with defaults if absent."""
    existing = db.scalar(
        select(DeliverySettings).where(DeliverySettings.singleton_key == _SINGLETON_KEY)
    )
    if existing is not None:
        return existing

    defaults = _build_required_defaults(
        DeliverySettings,
        {
            "service_area": "Bengaluru",
            "estimated_delivery_days": 2,
            "delivery_fee": Decimal("99.00"),
            "free_delivery_threshold": Decimal("1000.00"),
        },
    )
    return _commit_singleton_init(
        db,
        DeliverySettings,
        DeliverySettings(singleton_key=_SINGLETON_KEY, **defaults),
    )


def update_delivery_settings(
    db: Session,
    payload: DeliverySettingsUpdateRequest,
) -> DeliverySettings:
    """Update singleton delivery settings using a complete validated payload."""
    settings = get_delivery_settings(db)
    settings.service_area = payload.service_area
    settings.estimated_delivery_days = payload.estimated_delivery_days
    settings.delivery_fee = payload.delivery_fee
    settings.free_delivery_threshold = payload.free_delivery_threshold

    try:
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while updating delivery settings.",
        ) from exc

    db.refresh(settings)
    return settings


def get_rental_settings(db: Session) -> RentalSettings:
    """Return the singleton rental settings record, creating it with defaults if absent."""
    existing = db.scalar(
        select(RentalSettings).where(RentalSettings.singleton_key == _SINGLETON_KEY)
    )
    if existing is not None:
        return existing

    defaults = _build_required_defaults(
        RentalSettings,
        {
            "min_rental_days": 1,
            "max_rental_days": 30,
        },
    )
    return _commit_singleton_init(
        db,
        RentalSettings,
        RentalSettings(singleton_key=_SINGLETON_KEY, **defaults),
    )


def update_rental_settings(
    db: Session,
    payload: RentalSettingsUpdateRequest,
) -> RentalSettings:
    """Update singleton rental settings using a complete validated payload."""
    settings = get_rental_settings(db)
    settings.min_rental_days = payload.min_rental_days
    settings.max_rental_days = payload.max_rental_days

    try:
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while updating rental settings.",
        ) from exc

    db.refresh(settings)
    return settings


def list_category_deposit_settings(db: Session) -> list[CategoryDepositSetting]:
    """Return all configured category deposit settings ordered deterministically."""
    return list(
        db.scalars(
            select(CategoryDepositSetting).order_by(
                CategoryDepositSetting.category_id.asc(),
                CategoryDepositSetting.id.asc(),
            )
        ).all()
    )


def upsert_category_deposit_setting(
    db: Session,
    *,
    category_id: str,
    payload: CategoryDepositSettingUpdateRequest,
) -> CategoryDepositSetting:
    """Create or update the deposit setting for a validated existing category."""
    normalized_category_id = category_id.strip()
    if not normalized_category_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Category not found.",
        )

    category = db.scalar(
        select(Category).where(Category.id == normalized_category_id)
    )
    if category is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Category not found.",
        )

    setting = db.scalar(
        select(CategoryDepositSetting).where(
            CategoryDepositSetting.category_id == normalized_category_id
        )
    )
    if setting is not None:
        setting.security_deposit = payload.security_deposit
    else:
        setting = CategoryDepositSetting(
            category_id=normalized_category_id,
            security_deposit=payload.security_deposit,
        )
        db.add(setting)

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        concurrent = db.scalar(
            select(CategoryDepositSetting).where(
                CategoryDepositSetting.category_id == normalized_category_id
            )
        )
        if concurrent is not None:
            concurrent.security_deposit = payload.security_deposit
            try:
                db.commit()
            except SQLAlchemyError as retry_exc:
                db.rollback()
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="Database error while saving category deposit setting.",
                ) from retry_exc
            db.refresh(concurrent)
            return concurrent
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while saving category deposit setting.",
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while saving category deposit setting.",
        ) from exc

    db.refresh(setting)
    return setting


def get_admin_notification_preferences(
    db: Session,
    *,
    admin: AdminUser,
) -> NotificationPreference:
    """Return notification preferences for the authenticated admin, creating defaults if absent."""
    existing = db.scalar(
        select(NotificationPreference).where(
            NotificationPreference.admin_user_id == admin.id
        )
    )
    if existing is not None:
        return existing

    defaults = _build_required_defaults(
        NotificationPreference,
        {
            "notify_new_orders": True,
            "notify_customer_requests": True,
        },
    )
    preference = NotificationPreference(
        admin_user_id=admin.id,
        **defaults,
    )
    db.add(preference)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        concurrent = db.scalar(
            select(NotificationPreference).where(
                NotificationPreference.admin_user_id == admin.id
            )
        )
        if concurrent is not None:
            return concurrent
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while initializing notification preferences.",
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while initializing notification preferences.",
        ) from exc

    db.refresh(preference)
    return preference


def update_admin_notification_preferences(
    db: Session,
    *,
    admin: AdminUser,
    payload: NotificationPreferenceUpdateRequest,
) -> NotificationPreference:
    """Update notification preferences strictly for the authenticated administrator."""
    preference = get_admin_notification_preferences(db, admin=admin)
    preference.notify_new_orders = payload.notify_new_orders
    preference.notify_customer_requests = payload.notify_customer_requests

    try:
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while updating notification preferences.",
        ) from exc

    db.refresh(preference)
    return preference