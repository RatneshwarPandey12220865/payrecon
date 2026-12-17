from datetime import datetime

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, ConfigDict

from app.core.deps import DB, CurrentUser
from app.services import notification_service

router = APIRouter(prefix="/notifications", tags=["notifications"])


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    level: str
    title: str
    message: str
    link: str | None
    is_read: bool
    created_at: datetime


class NotificationList(BaseModel):
    items: list[NotificationOut]
    unread: int


@router.get("", response_model=NotificationList)
def list_notifications(user: CurrentUser, db: DB):
    """The current user's latest notifications (newest first) and their unread count."""
    return NotificationList(items=notification_service.list_for_user(db, user),
                            unread=notification_service.unread_count(db, user))


@router.post("/{notification_id}/read", status_code=status.HTTP_204_NO_CONTENT)
def mark_read(notification_id: int, user: CurrentUser, db: DB):
    if not notification_service.mark_read(db, user, notification_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Notification not found or already read")
    db.commit()


@router.post("/read-all", status_code=status.HTTP_204_NO_CONTENT)
def mark_all_read(user: CurrentUser, db: DB):
    notification_service.mark_read(db, user)
    db.commit()
