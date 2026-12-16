from uuid import UUID

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.db.session import get_db
from app.models.user import User
from app.schemas.chat import (
    AIChatRequest,
    AIChatResponse,
    AIConfirmCropResponse,
    AISessionCreateRequest,
    ChatSessionDetailResponse,
    ChatSessionListResponse,
)
from app.schemas.common import ErrorResponse
from app.schemas.crop import CropCreateRequest
from app.services.ai_service import (
    confirm_crop_listing_in_session,
    create_user_chat_session,
    delete_user_chat_session,
    get_user_chat_session_detail,
    list_user_chat_sessions,
    run_kisan_sahayak_chat,
)

router = APIRouter(prefix="/ai", tags=["Kisan Sahayak AI"])


@router.get(
    "/sessions",
    response_model=ChatSessionListResponse,
    responses={401: {"model": ErrorResponse}},
    summary="List authenticated user's Kisan Sahayak AI chat sessions",
)
def get_sessions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ChatSessionListResponse:
    return list_user_chat_sessions(db, current_user)


@router.post(
    "/sessions",
    response_model=ChatSessionDetailResponse,
    status_code=status.HTTP_201_CREATED,
    responses={401: {"model": ErrorResponse}},
    summary="Create a new empty Kisan Sahayak AI chat session",
)
def create_session(
    payload: AISessionCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ChatSessionDetailResponse:
    return create_user_chat_session(db, current_user, payload)


@router.get(
    "/sessions/{session_id}",
    response_model=ChatSessionDetailResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
    summary="Fetch a Kisan Sahayak AI session and its persisted conversation history",
)
def get_session(
    session_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ChatSessionDetailResponse:
    return get_user_chat_session_detail(db, session_id, current_user)


@router.delete(
    "/sessions/{session_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
    summary="Delete an owned Kisan Sahayak AI chat session",
)
def delete_session(
    session_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    delete_user_chat_session(db, session_id, current_user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/chat",
    response_model=AIChatResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        429: {"model": ErrorResponse},
        502: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
        504: {"model": ErrorResponse},
    },
    summary="Send a message to Kisan Sahayak AI with PostgreSQL-grounded Gemini tool calling",
)
def chat_with_assistant(
    payload: AIChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AIChatResponse:
    return run_kisan_sahayak_chat(db, current_user, payload)


@router.post(
    "/sessions/{session_id}/confirm-crop",
    response_model=AIConfirmCropResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        429: {"model": ErrorResponse},
    },
    summary="Explicitly confirm and create a guided crop listing prepared by Kisan Sahayak",
)
def confirm_crop_from_chat(
    session_id: UUID,
    payload: CropCreateRequest,
    current_user: User = Depends(require_roles("farmer")),
    db: Session = Depends(get_db),
) -> AIConfirmCropResponse:
    return confirm_crop_listing_in_session(db, session_id, current_user, payload)
