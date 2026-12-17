from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.core.security import hash_password, verify_password
from app.models.user import BuyerProfile, FarmerProfile, User
from app.schemas.profile import (
    BuyerProfileData,
    FarmerProfileData,
    PasswordChangeRequest,
    ProfileResponse,
    ProfileUpdateRequest,
    TransporterProfileData,
)
from app.services.auth_service import revoke_all_user_refresh_tokens


def get_full_profile(db: Session, user: User) -> ProfileResponse:
    """Return user profile with role-specific farmer or buyer details."""
    db.refresh(user)
    farmer_data = (
        FarmerProfileData.model_validate(user.farmer_profile)
        if user.role == "farmer" and user.farmer_profile is not None
        else None
    )
    buyer_data = (
        BuyerProfileData.model_validate(user.buyer_profile)
        if user.role == "buyer" and user.buyer_profile is not None
        else None
    )
    transporter_data = (
        TransporterProfileData.model_validate(user.transporter_profile)
        if user.role == "transporter" and user.transporter_profile is not None
        else None
    )
    return ProfileResponse(
        id=user.id,
        full_name=user.full_name,
        phone=user.phone,
        email=user.email,
        role=user.role,  # type: ignore[arg-type]
        preferred_language=user.preferred_language,  # type: ignore[arg-type]
        state=user.state,
        district=user.district,
        village_or_city=user.village_or_city,
        address=user.address,
        latitude=user.latitude,
        longitude=user.longitude,
        verification_status=user.verification_status,  # type: ignore[arg-type]
        farmer_profile=farmer_data,
        buyer_profile=buyer_data,
        transporter_profile=transporter_data,
    )


def update_base_profile(
    db: Session, user: User, payload: ProfileUpdateRequest
) -> ProfileResponse:
    """Update shared user profile attributes."""
    if "email" in payload.model_fields_set:
        normalized_email = payload.email.strip().lower() if payload.email else None
        if normalized_email is not None:
            existing = db.scalar(
                select(User).where(
                    func.lower(User.email) == normalized_email,
                    User.id != user.id,
                )
            )
            if existing is not None:
                raise AppException(
                    detail="This email address is already registered to another account.",
                    code="EMAIL_ALREADY_EXISTS",
                    status_code=status.HTTP_409_CONFLICT,
                )
        user.email = normalized_email

    user.full_name = payload.full_name.strip()
    user.preferred_language = payload.preferred_language
    user.state = payload.state.strip()
    user.district = payload.district.strip()
    user.village_or_city = payload.village_or_city.strip() if payload.village_or_city else None
    user.address = payload.address.strip() if payload.address else None
    user.latitude = payload.latitude
    user.longitude = payload.longitude

    db.add(user)
    db.commit()
    db.refresh(user)
    return get_full_profile(db, user)


def upsert_farmer_profile(
    db: Session, user: User, payload: FarmerProfileData
) -> FarmerProfileData:
    """Create or update farmer-specific profile fields."""
    profile = db.get(FarmerProfile, user.id)
    if profile is None:
        profile = FarmerProfile(user_id=user.id)
        db.add(profile)

    profile.farm_size_acres = payload.farm_size_acres
    profile.primary_crops = [c.strip() for c in payload.primary_crops if c.strip()]
    profile.fpo_name = payload.fpo_name.strip() if payload.fpo_name else None
    profile.upi_id = payload.upi_id.strip() if payload.upi_id else None
    profile.bank_account_last4 = payload.bank_account_last4
    profile.kyc_doc_ref = payload.kyc_doc_ref.strip() if payload.kyc_doc_ref else None

    db.commit()
    db.refresh(profile)
    return FarmerProfileData.model_validate(profile)


def upsert_buyer_profile(
    db: Session, user: User, payload: BuyerProfileData
) -> BuyerProfileData:
    """Create or update buyer-specific profile fields."""
    profile = db.get(BuyerProfile, user.id)
    if profile is None:
        profile = BuyerProfile(
            user_id=user.id,
            business_name=payload.business_name.strip(),
            business_type=payload.business_type,
        )
        db.add(profile)

    profile.business_name = payload.business_name.strip()
    profile.business_type = payload.business_type
    profile.gst_number = payload.gst_number.strip().upper() if payload.gst_number else None
    profile.mandi_license_no = (
        payload.mandi_license_no.strip() if payload.mandi_license_no else None
    )
    profile.preferred_categories = [c.strip() for c in payload.preferred_categories if c.strip()]

    db.commit()
    db.refresh(profile)
    return BuyerProfileData.model_validate(profile)


def change_user_password(
    db: Session, user: User, payload: PasswordChangeRequest
) -> dict[str, str]:
    """Verify current password and update password hash using Argon2id."""
    if not verify_password(payload.current_password, user.password_hash):
        raise AppException(
            detail="Current password is incorrect.",
            code="INVALID_CURRENT_PASSWORD",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    if payload.new_password == payload.current_password:
        raise AppException(
            detail="New password must differ from your current password.",
            code="PASSWORD_UNCHANGED",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    user.password_hash = hash_password(payload.new_password)
    db.add(user)
    revoke_all_user_refresh_tokens(
        db, user.id, reason="password_change", commit=False
    )
    db.commit()
    return {
        "message": "Password updated successfully. All active refresh sessions have been revoked; please sign in again."
    }
