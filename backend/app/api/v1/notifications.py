from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import ErrorResponse
from app.schemas.notification import NotificationListResponse, NotificationResponse
from app.schemas.profile import MessageResponse
from app.services import notification_service

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get(
    "",
    response_model=NotificationListResponse,
    responses={401: {"model": ErrorResponse}},
    summary="List authenticated user notifications and unread badge count",
)
def get_my_notifications(
    limit: int = Query(default=30, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NotificationListResponse:
    return notification_service.list_notifications(db, current_user, limit=limit)


@router.patch(
    "/{notification_id}/read",
    response_model=NotificationResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
    },
    summary="Mark a single notification as read",
)
def mark_read(
    notification_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NotificationResponse:
    return notification_service.mark_notification_read(db, current_user, notification_id)


@router.post(
    "/read-all",
    response_model=MessageResponse,
    responses={401: {"model": ErrorResponse}},
    summary="Mark all user notifications as read",
)
def mark_all_read(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    return MessageResponse(**notification_service.mark_all_notifications_read(db, current_user))
