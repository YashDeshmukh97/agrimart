import uuid
from datetime import datetime, timedelta, timezone
from uuid import UUID

import jwt
from fastapi import status
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import AppException
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.models.auth import RefreshToken
from app.models.logistics import TransporterProfile
from app.models.user import BuyerProfile, FarmerProfile, User
from app.schemas.auth import (
    LoginRequest,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
    UserSummary,
)
from app.utils.validators import normalize_indian_phone


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _issue_token_response(
    db: Session, user: User, family_id: UUID | None = None
) -> tuple[TokenResponse, RefreshToken]:
    now = datetime.now(timezone.utc)
    jti = uuid.uuid4()
    session_family_id = family_id or uuid.uuid4()
    raw_refresh = create_refresh_token(subject=str(user.id), jti=str(jti))
    token_row = RefreshToken(
        id=jti,
        user_id=user.id,
        token_hash=hash_token(raw_refresh),
        jti=jti,
        family_id=session_family_id,
        expires_at=now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
    )
    db.add(token_row)
    db.flush()

    response = TokenResponse(
        access_token=create_access_token(subject=str(user.id), role=user.role),
        refresh_token=raw_refresh,
        user=UserSummary.model_validate(user),
    )
    return response, token_row


def _revoke_token_family(
    db: Session,
    family_id: UUID,
    reason: str,
    reused_token_id: UUID | None = None,
) -> None:
    now = datetime.now(timezone.utc)
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now, revocation_reason=reason)
    )
    if reused_token_id is not None:
        db.execute(
            update(RefreshToken)
            .where(RefreshToken.id == reused_token_id)
            .values(reuse_detected_at=now)
        )


def revoke_all_user_refresh_tokens(
    db: Session,
    user_id: UUID,
    reason: str = "logout_all",
    commit: bool = True,
) -> int:
    """Revoke all active refresh tokens belonging to a user."""
    now = datetime.now(timezone.utc)
    result = db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now, revocation_reason=reason)
    )
    if commit:
        db.commit()
    return int(result.rowcount or 0)


def register_user(db: Session, payload: RegisterRequest) -> TokenResponse:
    """Create a new Farmer, Buyer, or Transporter account with its role profile and persisted refresh session."""
    if payload.role not in ("farmer", "buyer", "transporter"):
        raise AppException(
            detail="Self-registration is restricted to farmer, buyer, and transporter roles.",
            code="FORBIDDEN_ROLE",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    existing_phone = db.scalar(select(User).where(User.phone == payload.phone))
    if existing_phone is not None:
        raise AppException(
            detail="An account with this phone number already exists.",
            code="PHONE_ALREADY_EXISTS",
            status_code=status.HTTP_409_CONFLICT,
        )

    normalized_email = payload.email.strip().lower() if payload.email else None
    if normalized_email:
        existing_email = db.scalar(
            select(User).where(func.lower(User.email) == normalized_email)
        )
        if existing_email is not None:
            raise AppException(
                detail="An account with this email address already exists.",
                code="EMAIL_ALREADY_EXISTS",
                status_code=status.HTTP_409_CONFLICT,
            )

    user = User(
        full_name=payload.full_name.strip(),
        phone=payload.phone,
        email=normalized_email,
        password_hash=hash_password(payload.password),
        role=payload.role,
        preferred_language=payload.preferred_language,
        state=payload.state.strip(),
        district=payload.district.strip(),
        village_or_city=payload.village_or_city.strip() if payload.village_or_city else None,
        verification_status="pending",
        is_active=True,
    )
    db.add(user)
    db.flush()

    if user.role == "farmer":
        db.add(FarmerProfile(user_id=user.id, primary_crops=[]))
    elif user.role == "buyer":
        db.add(
            BuyerProfile(
                user_id=user.id,
                business_name=(payload.business_name or user.full_name).strip(),
                business_type=payload.business_type or "mandi_trader",
                preferred_categories=[],
            )
        )
    elif user.role == "transporter":
        db.add(
            TransporterProfile(
                user_id=user.id,
                display_name=user.full_name,
                phone_number=user.phone,
                transport_business_name=f"{user.full_name} Logistics",
                vehicle_type="mini_truck",
                vehicle_registration_ref="PENDING-REG",
                service_regions=[user.district],
                availability_status="available",
                account_status="active",
            )
        )

    token_response, _ = _issue_token_response(db, user)
    db.commit()
    db.refresh(user)
    return token_response


def login_user(db: Session, payload: LoginRequest) -> TokenResponse:
    """Authenticate a user by phone or email and issue tokens backed by a DB refresh session."""
    raw_identifier = payload.identifier.strip()
    user: User | None = None

    if "@" in raw_identifier:
        user = db.scalar(
            select(User).where(func.lower(User.email) == raw_identifier.lower())
        )
    else:
        try:
            normalized_phone = normalize_indian_phone(raw_identifier)
            user = db.scalar(select(User).where(User.phone == normalized_phone))
        except ValueError:
            user = db.scalar(
                select(User).where(func.lower(User.email) == raw_identifier.lower())
            )

    if user is None or not verify_password(payload.password, user.password_hash):
        raise AppException(
            detail="Invalid phone/email or password.",
            code="INVALID_CREDENTIALS",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    if not user.is_active:
        raise AppException(
            detail="This account has been deactivated. Please contact support.",
            code="ACCOUNT_INACTIVE",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    token_response, _ = _issue_token_response(db, user)
    db.commit()
    return token_response


def refresh_user_tokens(db: Session, payload: RefreshRequest) -> TokenResponse:
    """Atomically rotate a valid refresh token and revoke its family on replay detection."""
    try:
        decoded = decode_token(payload.refresh_token)
        if decoded.get("type") != "refresh" or not decoded.get("sub") or not decoded.get("jti"):
            raise ValueError("Invalid refresh token payload")
        token_user_id = UUID(str(decoded["sub"]))
        token_jti = UUID(str(decoded["jti"]))
    except (jwt.PyJWTError, ValueError) as exc:
        raise AppException(
            detail="Invalid or expired refresh token.",
            code="INVALID_REFRESH_TOKEN",
            status_code=status.HTTP_401_UNAUTHORIZED,
        ) from exc

    presented_hash = hash_token(payload.refresh_token)
    stored = db.scalar(
        select(RefreshToken)
        .where(RefreshToken.token_hash == presented_hash)
        .with_for_update()
    )

    if stored is None or stored.jti != token_jti or stored.user_id != token_user_id:
        raise AppException(
            detail="Invalid or unrecognized refresh token.",
            code="INVALID_REFRESH_TOKEN",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    now = datetime.now(timezone.utc)

    if stored.revoked_at is not None:
        # Replay / reuse of a rotated or revoked refresh token: revoke entire family.
        _revoke_token_family(
            db,
            family_id=stored.family_id,
            reason="reuse_detected",
            reused_token_id=stored.id,
        )
        db.commit()
        raise AppException(
            detail="Refresh token has already been revoked or rotated. Session family invalidated.",
            code="REFRESH_TOKEN_REUSE_DETECTED",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    if _as_utc(stored.expires_at) <= now:
        db.execute(
            update(RefreshToken)
            .where(RefreshToken.id == stored.id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now, revocation_reason="expired")
        )
        db.commit()
        raise AppException(
            detail="Invalid or expired refresh token.",
            code="INVALID_REFRESH_TOKEN",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    user = db.get(User, stored.user_id)
    if user is None or not user.is_active:
        _revoke_token_family(db, family_id=stored.family_id, reason="account_inactive")
        db.commit()
        raise AppException(
            detail="User account not found or inactive.",
            code="ACCOUNT_INACTIVE",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    token_response, replacement = _issue_token_response(
        db, user, family_id=stored.family_id
    )

    # Atomic conditional revocation guards against concurrent double-rotation
    # even on database backends without row-level FOR UPDATE locks.
    update_res = db.execute(
        update(RefreshToken)
        .where(RefreshToken.id == stored.id, RefreshToken.revoked_at.is_(None))
        .values(
            revoked_at=now,
            revocation_reason="rotated",
            replaced_by_id=replacement.id,
        )
    )
    if update_res.rowcount != 1:
        db.rollback()
        _revoke_token_family(
            db,
            family_id=stored.family_id,
            reason="reuse_detected",
            reused_token_id=stored.id,
        )
        db.commit()
        raise AppException(
            detail="Refresh token reuse detected. Session family invalidated.",
            code="REFRESH_TOKEN_REUSE_DETECTED",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    db.commit()
    return token_response


def logout_session(db: Session, user: User, payload: RefreshRequest) -> dict[str, str]:
    """Revoke the authenticated user's refresh token family on logout."""
    try:
        decoded = decode_token(payload.refresh_token)
        if decoded.get("type") != "refresh" or not decoded.get("sub"):
            raise ValueError("Invalid refresh token type")
        token_user_id = UUID(str(decoded["sub"]))
    except (jwt.PyJWTError, ValueError) as exc:
        raise AppException(
            detail="Invalid refresh token.",
            code="INVALID_REFRESH_TOKEN",
            status_code=status.HTTP_401_UNAUTHORIZED,
        ) from exc

    if token_user_id != user.id:
        raise AppException(
            detail="Refresh token does not belong to the authenticated user.",
            code="FORBIDDEN",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    presented_hash = hash_token(payload.refresh_token)
    stored = db.scalar(
        select(RefreshToken)
        .where(RefreshToken.token_hash == presented_hash)
        .with_for_update()
    )

    if stored is None:
        raise AppException(
            detail="Refresh session record not found.",
            code="INVALID_REFRESH_TOKEN",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    if stored.user_id != user.id:
        raise AppException(
            detail="Refresh token does not belong to the authenticated user.",
            code="FORBIDDEN",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    _revoke_token_family(db, family_id=stored.family_id, reason="logout")
    db.commit()
    return {"message": "Logged out successfully. Refresh session revoked."}
