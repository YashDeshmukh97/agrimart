from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import ErrorResponse
from app.schemas.profile import (
    BuyerProfileData,
    FarmerProfileData,
    MessageResponse,
    PasswordChangeRequest,
    ProfileResponse,
    ProfileUpdateRequest,
)
from app.services import profile_service

router = APIRouter(prefix="/profile", tags=["User Profile"])


@router.get(
    "",
    response_model=ProfileResponse,
    responses={401: {"model": ErrorResponse}},
    summary="Get full authenticated user profile",
)
def get_profile(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProfileResponse:
    """Retrieve base user profile along with role-specific farmer or buyer data."""
    return profile_service.get_full_profile(db, current_user)


@router.put(
    "",
    response_model=ProfileResponse,
    responses={401: {"model": ErrorResponse}, 409: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
    summary="Update base user profile",
)
def update_profile(
    payload: ProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProfileResponse:
    """Update authenticated user's name, language, and location fields."""
    return profile_service.update_base_profile(db, current_user, payload)


@router.put(
    "/farmer",
    response_model=FarmerProfileData,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    summary="Update farmer profile details",
)
def update_farmer_profile(
    payload: FarmerProfileData,
    current_user: User = Depends(require_roles("farmer")),
    db: Session = Depends(get_db),
) -> FarmerProfileData:
    """Create or update farmer-specific attributes."""
    return profile_service.upsert_farmer_profile(db, current_user, payload)


@router.put(
    "/buyer",
    response_model=BuyerProfileData,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    summary="Update buyer profile details",
)
def update_buyer_profile(
    payload: BuyerProfileData,
    current_user: User = Depends(require_roles("buyer")),
    db: Session = Depends(get_db),
) -> BuyerProfileData:
    """Create or update buyer-specific attributes."""
    return profile_service.upsert_buyer_profile(db, current_user, payload)


@router.put(
    "/password",
    response_model=MessageResponse,
    responses={
        400: {"model": ErrorResponse},
        401: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    summary="Change authenticated user's password",
)
def change_password(
    payload: PasswordChangeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    """Verify current password and update password hash."""
    result = profile_service.change_user_password(db, current_user, payload)
    return MessageResponse(**result)
