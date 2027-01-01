from datetime import datetime

from pydantic import BaseModel, ConfigDict


class AdminNotificationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    order_id: str
    notification_type: str
    title: str
    message: str
    is_read: bool
    read_at: datetime | None = None
    created_at: datetime


class AdminNotificationListResponse(BaseModel):
    items: list[AdminNotificationResponse]
    unread_count: int
