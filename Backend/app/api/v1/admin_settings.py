from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.v1.admin_auth import require_admin_roles
from app.database.connection import get_db
from app.models.admin import AdminUser
from app.schemas.admin_settings import (
    CategoryDepositListResponse,
    CategoryDepositSettingResponse,
    CategoryDepositSettingUpdateRequest,
    DeliverySettingsResponse,
    DeliverySettingsUpdateRequest,
    NotificationPreferenceResponse,
    NotificationPreferenceUpdateRequest,
    RentalSettingsResponse,
    RentalSettingsUpdateRequest,
    StoreSettingsResponse,
    StoreSettingsUpdateRequest,
)
from app.services.admin_settings_service import (
    get_admin_notification_preferences,
    get_delivery_settings,
    get_rental_settings,
    get_store_settings,
    list_category_deposit_settings,
    update_admin_notification_preferences,
    update_delivery_settings,
    update_rental_settings,
    update_store_settings,
    upsert_category_deposit_setting,
)

router = APIRouter(prefix="/admin/settings", tags=["Admin Settings"])

_require_super_admin = require_admin_roles("super_admin")


@router.get(
    "/store",
    response_model=StoreSettingsResponse,
    dependencies=[Depends(_require_super_admin)],
)
def read_store_settings(
    db: Session = Depends(get_db),
) -> StoreSettingsResponse:
    settings = get_store_settings(db)
    return StoreSettingsResponse.model_validate(settings)


@router.put(
    "/store",
    response_model=StoreSettingsResponse,
    dependencies=[Depends(_require_super_admin)],
)
def put_store_settings(
    payload: StoreSettingsUpdateRequest,
    db: Session = Depends(get_db),
) -> StoreSettingsResponse:
    settings = update_store_settings(db, payload)
    return StoreSettingsResponse.model_validate(settings)


@router.get(
    "/delivery",
    response_model=DeliverySettingsResponse,
    dependencies=[Depends(_require_super_admin)],
)
def read_delivery_settings(
    db: Session = Depends(get_db),
) -> DeliverySettingsResponse:
    settings = get_delivery_settings(db)
    return DeliverySettingsResponse.model_validate(settings)


@router.put(
    "/delivery",
    response_model=DeliverySettingsResponse,
    dependencies=[Depends(_require_super_admin)],
)
def put_delivery_settings(
    payload: DeliverySettingsUpdateRequest,
    db: Session = Depends(get_db),
) -> DeliverySettingsResponse:
    settings = update_delivery_settings(db, payload)
    return DeliverySettingsResponse.model_validate(settings)


@router.get(
    "/rental",
    response_model=RentalSettingsResponse,
    dependencies=[Depends(_require_super_admin)],
)
def read_rental_settings(
    db: Session = Depends(get_db),
) -> RentalSettingsResponse:
    settings = get_rental_settings(db)
    return RentalSettingsResponse.model_validate(settings)


@router.put(
    "/rental",
    response_model=RentalSettingsResponse,
    dependencies=[Depends(_require_super_admin)],
)
def put_rental_settings(
    payload: RentalSettingsUpdateRequest,
    db: Session = Depends(get_db),
) -> RentalSettingsResponse:
    settings = update_rental_settings(db, payload)
    return RentalSettingsResponse.model_validate(settings)


@router.get(
    "/category-deposits",
    response_model=CategoryDepositListResponse,
    dependencies=[Depends(_require_super_admin)],
)
def read_category_deposits(
    db: Session = Depends(get_db),
) -> CategoryDepositListResponse:
    items = list_category_deposit_settings(db)
    return CategoryDepositListResponse(
        items=[CategoryDepositSettingResponse.model_validate(item) for item in items]
    )


@router.put(
    "/category-deposits/{category_id}",
    response_model=CategoryDepositSettingResponse,
    dependencies=[Depends(_require_super_admin)],
)
def put_category_deposit(
    category_id: str,
    payload: CategoryDepositSettingUpdateRequest,
    db: Session = Depends(get_db),
) -> CategoryDepositSettingResponse:
    setting = upsert_category_deposit_setting(
        db,
        category_id=category_id,
        payload=payload,
    )
    return CategoryDepositSettingResponse.model_validate(setting)


@router.get(
    "/notifications",
    response_model=NotificationPreferenceResponse,
)
def read_notification_preferences(
    current_admin: AdminUser = Depends(_require_super_admin),
    db: Session = Depends(get_db),
) -> NotificationPreferenceResponse:
    preference = get_admin_notification_preferences(db, admin=current_admin)
    return NotificationPreferenceResponse.model_validate(preference)


@router.put(
    "/notifications",
    response_model=NotificationPreferenceResponse,
)
def put_notification_preferences(
    payload: NotificationPreferenceUpdateRequest,
    current_admin: AdminUser = Depends(_require_super_admin),
    db: Session = Depends(get_db),
) -> NotificationPreferenceResponse:
    preference = update_admin_notification_preferences(
        db,
        admin=current_admin,
        payload=payload,
    )
    return NotificationPreferenceResponse.model_validate(preference)