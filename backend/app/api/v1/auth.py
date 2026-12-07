from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.auth import (
    LoginRequest,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
    UserSummary,
)
from app.schemas.common import ErrorResponse
from app.schemas.profile import MessageResponse
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post(
    "/register",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        403: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    summary="Register a Farmer or Buyer account",
)
def register(
    payload: RegisterRequest,
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Create a new Farmer or Buyer account and return JWT access & refresh tokens."""
    return auth_service.register_user(db, payload)


@router.post(
    "/login",
    response_model=TokenResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    summary="Authenticate via phone or email and password",
)
def login(
    payload: LoginRequest,
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Authenticate an existing Farmer, Buyer, or Admin user."""
    return auth_service.login_user(db, payload)


@router.post(
    "/refresh",
    response_model=TokenResponse,
    responses={401: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
    summary="Atomically rotate a refresh token for new access and refresh tokens",
)
def refresh(
    payload: RefreshRequest,
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Validate and rotate a refresh token, revoking its session family if reused."""
    return auth_service.refresh_user_tokens(db, payload)


@router.post(
    "/logout",
    response_model=MessageResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    summary="Logout and revoke the current refresh token session family",
)
def logout(
    payload: RefreshRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    """Revoke the submitted refresh token and its session family."""
    result = auth_service.logout_session(db, current_user, payload)
    return MessageResponse(**result)


@router.post(
    "/logout-all",
    response_model=MessageResponse,
    responses={401: {"model": ErrorResponse}},
    summary="Revoke all active refresh sessions for the authenticated user",
)
def logout_all(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    """Revoke every active refresh token family for the authenticated user."""
    revoked_count = auth_service.revoke_all_user_refresh_tokens(
        db, current_user.id, reason="logout_all", commit=True
    )
    return MessageResponse(
        message=f"All active refresh sessions revoked ({revoked_count} token(s))."
    )


@router.get(
    "/me",
    response_model=UserSummary,
    responses={401: {"model": ErrorResponse}},
    summary="Get current authenticated user summary",
)
def get_me(current_user: User = Depends(get_current_user)) -> UserSummary:
    """Return the authenticated user's summary profile."""
    return UserSummary.model_validate(current_user)
