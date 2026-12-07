from uuid import UUID

from fastapi import status
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.models.system import Notification
from app.models.user import User
from app.schemas.notification import NotificationListResponse, NotificationResponse


def create_notification(
    db: Session,
    *,
    user_id: UUID,
    notif_type: str,
    title: str,
    message: str,
    reference_type: str | None = None,
    reference_id: UUID | None = None,
) -> Notification:
    """Add a Notification inside the caller's atomic database transaction."""
    notif = Notification(
        user_id=user_id,
        type=notif_type,
        title=title[:140],
        message=message,
        reference_type=reference_type,
        reference_id=reference_id,
        is_read=False,
    )
    db.add(notif)
    db.flush()
    return notif


def list_notifications(
    db: Session, user: User, limit: int = 30
) -> NotificationListResponse:
    """List recent notifications and unread count scoped strictly to the authenticated user."""
    unread_count = int(
        db.scalar(
            select(func.count(Notification.id)).where(
                Notification.user_id == user.id,
                Notification.is_read.is_(False),
            )
        )
        or 0
    )
    total = int(
        db.scalar(
            select(func.count(Notification.id)).where(Notification.user_id == user.id)
        )
        or 0
    )
    rows = db.scalars(
        select(Notification)
        .where(Notification.user_id == user.id)
        .order_by(Notification.created_at.desc(), Notification.id.desc())
        .limit(limit)
    ).all()

    return NotificationListResponse(
        items=[NotificationResponse.model_validate(row) for row in rows],
        unread_count=unread_count,
        total=total,
    )


def mark_notification_read(
    db: Session, user: User, notification_id: UUID
) -> NotificationResponse:
    """Mark a single user-owned notification as read."""
    notif = db.get(Notification, notification_id)
    if notif is None:
        raise AppException(
            detail="Notification not found.",
            code="NOTIFICATION_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if notif.user_id != user.id:
        raise AppException(
            detail="You do not have permission to modify another user's notification.",
            code="FORBIDDEN",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    if not notif.is_read:
        notif.is_read = True
        db.add(notif)
        db.commit()
        db.refresh(notif)
    return NotificationResponse.model_validate(notif)


def mark_all_notifications_read(db: Session, user: User) -> dict[str, str]:
    """Mark all unread notifications belonging to the authenticated user as read."""
    db.execute(
        update(Notification)
        .where(Notification.user_id == user.id, Notification.is_read.is_(False))
        .values(is_read=True)
    )
    db.commit()
    return {"message": "All notifications marked as read."}
