from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
)
from app.models import User


def test_argon2_password_hash_and_jwt_roundtrip():
    hashed = hash_password("SecureKisan@2026")
    assert hashed.startswith("$argon2")

    access = create_access_token(subject="user-123", role="farmer")
    decoded_access = decode_token(access)
    assert decoded_access["sub"] == "user-123"
    assert decoded_access["role"] == "farmer"
    assert decoded_access["type"] == "access"

    refresh = create_refresh_token(subject="user-123")
    decoded_refresh = decode_token(refresh)
    assert decoded_refresh["sub"] == "user-123"
    assert decoded_refresh["type"] == "refresh"


def test_register_farmer_buyer_duplicate_and_admin_rejection(client: TestClient):
    # 1. Farmer registration
    farmer_res = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Ramesh Patil",
            "phone": "+91 9876543210",
            "email": "Ramesh@Example.com",
            "password": "StrongPassword@123",
            "role": "farmer",
            "preferred_language": "mr",
            "state": "Maharashtra",
            "district": "Nashik",
            "village_or_city": "Niphad",
        },
    )
    assert farmer_res.status_code == 201
    farmer_data = farmer_res.json()
    assert farmer_data["token_type"] == "bearer"
    assert farmer_data["user"]["phone"] == "9876543210"
    assert farmer_data["user"]["role"] == "farmer"
    assert farmer_data["user"]["preferred_language"] == "mr"

    # /auth/me works with returned access token
    me_res = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {farmer_data['access_token']}"},
    )
    assert me_res.status_code == 200
    assert me_res.json()["full_name"] == "Ramesh Patil"

    # 2. Duplicate phone -> 409
    dup_phone_res = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Another Farmer",
            "phone": "9876543210",
            "password": "StrongPassword@123",
            "role": "farmer",
            "state": "Maharashtra",
            "district": "Pune",
        },
    )
    assert dup_phone_res.status_code == 409
    assert dup_phone_res.json()["code"] == "PHONE_ALREADY_EXISTS"

    # 3. Duplicate email (case-insensitive) -> 409
    dup_email_res = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Another Buyer",
            "phone": "9876543211",
            "email": "ramesh@example.com",
            "password": "StrongPassword@123",
            "role": "buyer",
            "state": "Maharashtra",
            "district": "Pune",
        },
    )
    assert dup_email_res.status_code == 409
    assert dup_email_res.json()["code"] == "EMAIL_ALREADY_EXISTS"

    # 4. Self-registration as admin rejected -> 422
    admin_reg_res = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Fake Admin",
            "phone": "9876543212",
            "password": "StrongPassword@123",
            "role": "admin",
            "state": "Maharashtra",
            "district": "Pune",
        },
    )
    assert admin_reg_res.status_code == 422
    assert admin_reg_res.json()["code"] == "VALIDATION_ERROR"

    # 5. Buyer registration with business fields
    buyer_res = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Sahyadri Agro",
            "phone": "9876543215",
            "password": "StrongPassword@123",
            "role": "buyer",
            "state": "Maharashtra",
            "district": "Pune",
            "business_name": "Sahyadri Agro Traders Pvt Ltd",
            "business_type": "wholesaler",
        },
    )
    assert buyer_res.status_code == 201
    assert buyer_res.json()["user"]["role"] == "buyer"


def test_login_refresh_inactive_and_rbac(client: TestClient, db_session: Session):
    # Register farmer
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Sunita Deshmukh",
            "phone": "9876543220",
            "email": "sunita@example.com",
            "password": "StrongPassword@123",
            "role": "farmer",
            "state": "Maharashtra",
            "district": "Latur",
        },
    )
    assert reg.status_code == 201

    # Login by phone with +91 formatting
    login_phone = client.post(
        "/api/v1/auth/login",
        json={"identifier": "+91 9876543220", "password": "StrongPassword@123"},
    )
    assert login_phone.status_code == 200

    # Login by email (case-insensitive)
    login_email = client.post(
        "/api/v1/auth/login",
        json={"identifier": "SUNITA@EXAMPLE.COM", "password": "StrongPassword@123"},
    )
    assert login_email.status_code == 200
    tokens = login_email.json()

    # Wrong password -> 401
    bad_login = client.post(
        "/api/v1/auth/login",
        json={"identifier": "9876543220", "password": "WrongPassword@123"},
    )
    assert bad_login.status_code == 401
    assert bad_login.json()["code"] == "INVALID_CREDENTIALS"

    # Refresh token exchange
    refresh_res = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": tokens["refresh_token"]},
    )
    assert refresh_res.status_code == 200
    assert refresh_res.json()["user"]["id"] == tokens["user"]["id"]

    # Using access token as refresh token fails -> 401
    bad_refresh = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": tokens["access_token"]},
    )
    assert bad_refresh.status_code == 401
    assert bad_refresh.json()["code"] == "INVALID_REFRESH_TOKEN"

    # Farmer cannot access buyer profile update -> 403
    farmer_headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    forbidden_res = client.put(
        "/api/v1/profile/buyer",
        headers=farmer_headers,
        json={"business_name": "Invalid", "business_type": "wholesaler"},
    )
    assert forbidden_res.status_code == 403
    assert forbidden_res.json()["code"] == "FORBIDDEN"

    # Seed an admin user and verify login
    admin = User(
        full_name="Platform Admin",
        phone="9876543299",
        password_hash=hash_password("AdminPass@2026"),
        role="admin",
        state="Maharashtra",
        district="Pune",
        verification_status="verified",
        is_active=True,
    )
    db_session.add(admin)
    db_session.commit()

    admin_login = client.post(
        "/api/v1/auth/login",
        json={"identifier": "9876543299", "password": "AdminPass@2026"},
    )
    assert admin_login.status_code == 200
    assert admin_login.json()["user"]["role"] == "admin"

    # Deactivate user -> login blocked with 403
    admin.is_active = False
    db_session.commit()
    inactive_login = client.post(
        "/api/v1/auth/login",
        json={"identifier": "9876543299", "password": "AdminPass@2026"},
    )
    assert inactive_login.status_code == 403
    assert inactive_login.json()["code"] == "ACCOUNT_INACTIVE"


def test_profile_crud_and_password_change(client: TestClient):
    # Unauthenticated access rejected
    assert client.get("/api/v1/profile").status_code == 401

    reg = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Ganesh Shinde",
            "phone": "9876543230",
            "password": "InitialPassword@1",
            "role": "farmer",
            "state": "Maharashtra",
            "district": "Pune",
        },
    )
    access = reg.json()["access_token"]
    headers = {"Authorization": f"Bearer {access}"}

    # Get initial profile
    get_res = client.get("/api/v1/profile", headers=headers)
    assert get_res.status_code == 200
    assert get_res.json()["farmer_profile"] is not None

    # Update base profile
    put_base = client.put(
        "/api/v1/profile",
        headers=headers,
        json={
            "full_name": "Ganesh B. Shinde",
            "preferred_language": "hi",
            "state": "Maharashtra",
            "district": "Pune",
            "village_or_city": "Baramati",
            "address": "Plot 12, Baramati Road",
        },
    )
    assert put_base.status_code == 200
    assert put_base.json()["full_name"] == "Ganesh B. Shinde"
    assert put_base.json()["preferred_language"] == "hi"
    assert put_base.json()["village_or_city"] == "Baramati"

    # Update farmer-specific profile
    put_farmer = client.put(
        "/api/v1/profile/farmer",
        headers=headers,
        json={
            "farm_size_acres": "6.50",
            "primary_crops": ["Tomato", "Sugarcane"],
            "fpo_name": "Baramati Growers FPO",
            "upi_id": "ganesh@upi",
            "bank_account_last4": "4321",
        },
    )
    assert put_farmer.status_code == 200
    assert put_farmer.json()["fpo_name"] == "Baramati Growers FPO"
    assert put_farmer.json()["primary_crops"] == ["Tomato", "Sugarcane"]

    # Password change: wrong current password -> 400
    bad_pw = client.put(
        "/api/v1/profile/password",
        headers=headers,
        json={
            "current_password": "WrongPassword@1",
            "new_password": "NewPassword@2026",
        },
    )
    assert bad_pw.status_code == 400
    assert bad_pw.json()["code"] == "INVALID_CURRENT_PASSWORD"

    # Password change: success
    good_pw = client.put(
        "/api/v1/profile/password",
        headers=headers,
        json={
            "current_password": "InitialPassword@1",
            "new_password": "NewPassword@2026",
        },
    )
    assert good_pw.status_code == 200

    # Verify login works with new password and fails with old password
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"identifier": "9876543230", "password": "InitialPassword@1"},
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"identifier": "9876543230", "password": "NewPassword@2026"},
        ).status_code
        == 200
    )


def test_transporter_self_registration_and_admin_rejection(client: TestClient):
    # Public admin registration remains strictly blocked
    admin_reg = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Unauthorized Admin",
            "phone": "9876543299",
            "password": "AdminPassword@1",
            "role": "admin",
            "state": "Maharashtra",
            "district": "Pune",
        },
    )
    assert admin_reg.status_code in (400, 403, 422)

    # Transporter self-registration succeeds and initializes TransporterProfile
    tp_reg = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Suresh Transport",
            "phone": "9876543298",
            "password": "Transporter@1",
            "role": "transporter",
            "state": "Maharashtra",
            "district": "Nashik",
        },
    )
    assert tp_reg.status_code == 201, tp_reg.text
    tp_body = tp_reg.json()
    assert tp_body["user"]["role"] == "transporter"

    tp_headers = {"Authorization": f"Bearer {tp_body['access_token']}"}
    prof_res = client.get("/api/v1/profile", headers=tp_headers)
    assert prof_res.status_code == 200
    assert prof_res.json()["transporter_profile"] is not None
    assert prof_res.json()["transporter_profile"]["account_status"] == "active"

    deliv_res = client.get("/api/v1/transporter/deliveries", headers=tp_headers)
    assert deliv_res.status_code == 200
