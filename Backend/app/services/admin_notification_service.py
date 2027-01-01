from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.admin import AdminRole, AdminUser
from app.models.admin_notification import AdminNotification
from app.models.order import Order
from app.models.settings import NotificationPreference
from app.schemas.admin_notification import (
    AdminNotificationListResponse,
    AdminNotificationResponse,
)


def create_new_order_notifications(db: Session, *, order: Order) -> None:
    """Create one new-order notification for each eligible administrator."""
    admins = list(
        db.scalars(
            select(AdminUser)
            .join(AdminUser.roles)
            .where(
                AdminUser.is_active.is_(True),
                AdminRole.name.in_(("super_admin", "warehouse_ops")),
            )
            .distinct()
        ).all()
    )

    if not admins:
        return

    admin_ids = [admin.id for admin in admins]
    preferences = list(
        db.scalars(
            select(NotificationPreference).where(
                NotificationPreference.admin_user_id.in_(admin_ids)
            )
        ).all()
    )
    preference_by_admin = {
        preference.admin_user_id: preference
        for preference in preferences
    }

    for admin in admins:
        preference = preference_by_admin.get(admin.id)

        # The preference model and service both default to enabled.
        if preference is not None and not preference.notify_new_orders:
            continue

        db.add(
            AdminNotification(
                recipient_admin_user_id=admin.id,
                order_id=order.id,
                notification_type="new_order",
                title="New order received",
                message=f"Order {order.order_reference} was placed.",
            )
        )


def list_admin_notifications(
    db: Session,
    *,
    admin: AdminUser,
    limit: int = 30,
) -> AdminNotificationListResponse:
    unread_count = int(
        db.scalar(
            select(func.count(AdminNotification.id)).where(
                AdminNotification.recipient_admin_user_id == admin.id,
                AdminNotification.is_read.is_(False),
            )
        )
        or 0
    )

    items = list(
        db.scalars(
            select(AdminNotification)
            .where(AdminNotification.recipient_admin_user_id == admin.id)
            .order_by(
                AdminNotification.created_at.desc(),
                AdminNotification.id.desc(),
            )
            .limit(limit)
        ).all()
    )

    return AdminNotificationListResponse(
        items=[
            AdminNotificationResponse.model_validate(item)
            for item in items
        ],
        unread_count=unread_count,
    )


def mark_admin_notification_read(
    db: Session,
    *,
    admin: AdminUser,
    notification_id: str,
) -> AdminNotificationResponse:
    notification = db.scalar(
        select(AdminNotification).where(
            AdminNotification.id == notification_id,
            AdminNotification.recipient_admin_user_id == admin.id,
        )
    )

    if notification is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notification not found.",
        )

    if not notification.is_read:
        notification.is_read = True
        notification.read_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(notification)

    return AdminNotificationResponse.model_validate(notification)
