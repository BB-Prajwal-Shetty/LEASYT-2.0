from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.v1.admin_auth import require_admin_roles
from app.database.connection import get_db
from app.models.admin import AdminUser
from app.schemas.admin_notification import (
    AdminNotificationListResponse,
    AdminNotificationResponse,
)
from app.services.admin_notification_service import (
    list_admin_notifications,
    mark_admin_notification_read,
)

router = APIRouter(
    prefix="/admin/notifications",
    tags=["Admin Notifications"],
)

_require_notification_role = require_admin_roles(
    "super_admin",
    "warehouse_ops",
)


@router.get(
    "",
    response_model=AdminNotificationListResponse,
)
def get_notifications(
    limit: int = Query(default=30, ge=1, le=100),
    current_admin: AdminUser = Depends(_require_notification_role),
    db: Session = Depends(get_db),
) -> AdminNotificationListResponse:
    return list_admin_notifications(
        db,
        admin=current_admin,
        limit=limit,
    )


@router.patch(
    "/{notification_id}/read",
    response_model=AdminNotificationResponse,
)
def read_notification(
    notification_id: str,
    current_admin: AdminUser = Depends(_require_notification_role),
    db: Session = Depends(get_db),
) -> AdminNotificationResponse:
    return mark_admin_notification_read(
        db,
        admin=current_admin,
        notification_id=notification_id,
    )
