"""Secure CLI utility to create an Admin account without self-registration or CLI password flags."""

import argparse
import getpass
import os
import sys

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models.user import User
from app.utils.validators import normalize_indian_phone


def ensure_admin_user(
    full_name: str,
    phone: str,
    password: str,
    state: str = "Maharashtra",
    district: str = "Pune",
    email: str | None = None,
    db: Session | None = None,
) -> tuple[User, bool]:
    normalized_phone = normalize_indian_phone(phone)
    if len(password) < 8:
        raise ValueError("Admin password must be at least 8 characters long.")

    normalized_email = email.strip().lower() if email and email.strip() else None

    def _execute(session: Session) -> tuple[User, bool]:
        existing_phone = session.scalar(select(User).where(User.phone == normalized_phone))
        if existing_phone is not None:
            if existing_phone.role != "admin":
                raise ValueError(
                    f"Phone {normalized_phone} already belongs to a '{existing_phone.role}' account."
                )
            return existing_phone, False

        if normalized_email:
            existing_email = session.scalar(
                select(User).where(func.lower(User.email) == normalized_email)
            )
            if existing_email is not None:
                raise ValueError("An account with this email address already exists.")

        admin = User(
            full_name=full_name.strip(),
            phone=normalized_phone,
            email=normalized_email,
            password_hash=hash_password(password),
            role="admin",
            preferred_language="en",
            state=state.strip(),
            district=district.strip(),
            verification_status="verified",
            is_active=True,
        )
        session.add(admin)
        session.commit()
        session.refresh(admin)
        return admin, True

    if db is not None:
        return _execute(db)

    with SessionLocal() as owned_session:
        return _execute(owned_session)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Provision an Admin user for Agrimart (uses interactive getpass or AGRIMART_ADMIN_PASSWORD)."
    )
    parser.add_argument(
        "--full-name",
        default=os.getenv("AGRIMART_ADMIN_NAME")
        or os.getenv("MANDIMITRA_ADMIN_NAME", "Agrimart Admin"),
    )
    parser.add_argument(
        "--phone",
        default=os.getenv("AGRIMART_ADMIN_PHONE") or os.getenv("MANDIMITRA_ADMIN_PHONE"),
    )
    parser.add_argument(
        "--email",
        default=os.getenv("AGRIMART_ADMIN_EMAIL") or os.getenv("MANDIMITRA_ADMIN_EMAIL"),
    )
    parser.add_argument("--state", default="Maharashtra")
    parser.add_argument("--district", default="Pune")

    args = parser.parse_args()
    phone = args.phone or input("Admin 10-digit mobile number: ").strip()
    password = os.getenv("AGRIMART_ADMIN_PASSWORD") or os.getenv("MANDIMITRA_ADMIN_PASSWORD")
    if not password:
        password = getpass.getpass("Admin password (min 8 chars): ")
        confirm = getpass.getpass("Confirm admin password: ")
        if password != confirm:
            print("Error: Passwords do not match.", file=sys.stderr)
            return 1

    if not phone or not password:
        print(
            "Error: Admin phone and password are required.",
            file=sys.stderr,
        )
        return 1

    try:
        admin, created = ensure_admin_user(
            full_name=args.full_name,
            phone=phone,
            password=password,
            state=args.state,
            district=args.district,
            email=args.email,
        )
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    status_label = "Created" if created else "Already exists"
    print(f"{status_label}: admin id={admin.id} phone={admin.phone}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
