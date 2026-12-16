import uuid
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import hash_password, hash_token
from app.models import RefreshToken, User
from app.seed.create_admin import ensure_admin_user, main as admin_cli_main


def _register_user(
    client: TestClient,
    phone: str,
    role: str = "farmer",
    password: str = "StrongPassword@123",
    email: str | None = None,
) -> dict:
    res = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": f"Test {role.title()}",
            "phone": phone,
            "email": email,
            "password": password,
            "role": role,
            "preferred_language": "en",
            "state": "Maharashtra",
            "district": "Pune",
        },
    )
    assert res.status_code == 201
    return res.json()


def test_valid_refresh_stores_only_hash_and_rotates_atomically(
    client: TestClient, db_session: Session
):
    tokens = _register_user(client, "9811111101")
    raw_refresh = tokens["refresh_token"]

    stored = db_session.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw_refresh))
    )
    assert stored is not None
    assert stored.token_hash != raw_refresh
    assert len(stored.token_hash) == 64
    assert stored.revoked_at is None

    refresh_res = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": raw_refresh},
    )
    assert refresh_res.status_code == 200
    rotated_tokens = refresh_res.json()
    assert rotated_tokens["refresh_token"] != raw_refresh

    db_session.expire_all()
    old_row = db_session.get(RefreshToken, stored.id)
    new_row = db_session.scalar(
        select(RefreshToken).where(
            RefreshToken.token_hash == hash_token(rotated_tokens["refresh_token"])
        )
    )
    assert old_row is not None and old_row.revoked_at is not None
    assert old_row.revocation_reason == "rotated"
    assert new_row is not None
    assert old_row.replaced_by_id == new_row.id
    assert new_row.family_id == old_row.family_id


def test_old_refresh_token_rejected_and_reuse_revokes_entire_family(
    client: TestClient, db_session: Session
):
    initial = _register_user(client, "9811111102")
    r1 = initial["refresh_token"]

    res2 = client.post("/api/v1/auth/refresh", json={"refresh_token": r1})
    assert res2.status_code == 200
    r2 = res2.json()["refresh_token"]

    # Replaying already-rotated r1 must fail AND revoke r2 in the same family
    replay_res = client.post("/api/v1/auth/refresh", json={"refresh_token": r1})
    assert replay_res.status_code == 401
    assert replay_res.json()["code"] == "REFRESH_TOKEN_REUSE_DETECTED"

    # Replacement r2 is now also revoked!
    r2_res = client.post("/api/v1/auth/refresh", json={"refresh_token": r2})
    assert r2_res.status_code == 401
    assert r2_res.json()["code"] == "REFRESH_TOKEN_REUSE_DETECTED"

    db_session.expire_all()
    family_rows = db_session.scalars(select(RefreshToken)).all()
    assert len(family_rows) == 2
    assert all(row.revoked_at is not None for row in family_rows)


def test_revoked_and_expired_refresh_tokens_rejected(
    client: TestClient, db_session: Session
):
    tokens = _register_user(client, "9811111103")
    raw_refresh = tokens["refresh_token"]

    # Manually revoke stored record
    row = db_session.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw_refresh))
    )
    assert row is not None
    row.revoked_at = datetime.now(timezone.utc)
    row.revocation_reason = "admin_revoke"
    db_session.commit()

    revoked_res = client.post("/api/v1/auth/refresh", json={"refresh_token": raw_refresh})
    assert revoked_res.status_code == 401

    # Expired JWT refresh token
    now = datetime.now(timezone.utc)
    expired_jwt = jwt.encode(
        {
            "sub": tokens["user"]["id"],
            "type": "refresh",
            "jti": str(uuid.uuid4()),
            "iss": settings.JWT_ISSUER,
            "aud": settings.JWT_AUDIENCE,
            "iat": int((now - timedelta(days=10)).timestamp()),
            "exp": int((now - timedelta(days=1)).timestamp()),
        },
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )
    expired_res = client.post("/api/v1/auth/refresh", json={"refresh_token": expired_jwt})
    assert expired_res.status_code == 401
    assert expired_res.json()["code"] == "INVALID_REFRESH_TOKEN"


def test_invalid_signature_wrong_claims_and_malformed_uuid_rejected(client: TestClient):
    tokens = _register_user(client, "9811111104")
    now = datetime.now(timezone.utc)

    # 1. Invalid signature on refresh and access
    bad_sig_refresh = jwt.encode(
        {
            "sub": tokens["user"]["id"],
            "type": "refresh",
            "jti": str(uuid.uuid4()),
            "iss": settings.JWT_ISSUER,
            "aud": settings.JWT_AUDIENCE,
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(days=1)).timestamp()),
        },
        "completely-wrong-secret-key-1234567890",
        algorithm="HS256",
    )
    assert (
        client.post("/api/v1/auth/refresh", json={"refresh_token": bad_sig_refresh}).status_code
        == 401
    )

    bad_sig_access = jwt.encode(
        {
            "sub": tokens["user"]["id"],
            "role": "farmer",
            "type": "access",
            "jti": str(uuid.uuid4()),
            "iss": settings.JWT_ISSUER,
            "aud": settings.JWT_AUDIENCE,
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(minutes=10)).timestamp()),
        },
        "completely-wrong-secret-key-1234567890",
        algorithm="HS256",
    )
    assert (
        client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {bad_sig_access}"}).status_code
        == 401
    )

    # 2. Malformed UUID subject on access & refresh
    bad_sub_access = jwt.encode(
        {
            "sub": "not-a-valid-uuid",
            "role": "farmer",
            "type": "access",
            "jti": str(uuid.uuid4()),
            "iss": settings.JWT_ISSUER,
            "aud": settings.JWT_AUDIENCE,
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(minutes=10)).timestamp()),
        },
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )
    assert (
        client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {bad_sub_access}"}).status_code
        == 401
    )

    bad_sub_refresh = jwt.encode(
        {
            "sub": "not-a-valid-uuid",
            "type": "refresh",
            "jti": str(uuid.uuid4()),
            "iss": settings.JWT_ISSUER,
            "aud": settings.JWT_AUDIENCE,
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(days=1)).timestamp()),
        },
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )
    assert (
        client.post("/api/v1/auth/refresh", json={"refresh_token": bad_sub_refresh}).status_code
        == 401
    )


def test_logout_and_logout_all_revoke_refresh_sessions(client: TestClient):
    session1 = _register_user(client, "9811111105")
    session2 = client.post(
        "/api/v1/auth/login",
        json={"identifier": "9811111105", "password": "StrongPassword@123"},
    ).json()

    # Logout session 1 only
    logout_res = client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {session1['access_token']}"},
        json={"refresh_token": session1["refresh_token"]},
    )
    assert logout_res.status_code == 200

    # Session 1 refresh now fails
    assert (
        client.post(
            "/api/v1/auth/refresh", json={"refresh_token": session1["refresh_token"]}
        ).status_code
        == 401
    )

    # Session 2 still works until logout-all
    s2_refresh = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": session2["refresh_token"]}
    )
    assert s2_refresh.status_code == 200
    s2_new_refresh = s2_refresh.json()["refresh_token"]

    logout_all_res = client.post(
        "/api/v1/auth/logout-all",
        headers={"Authorization": f"Bearer {s2_refresh.json()['access_token']}"},
    )
    assert logout_all_res.status_code == 200

    assert (
        client.post("/api/v1/auth/refresh", json={"refresh_token": s2_new_refresh}).status_code
        == 401
    )


def test_password_change_revokes_all_sessions_and_rejects_unchanged(client: TestClient):
    s1 = _register_user(client, "9811111106")
    s2 = client.post(
        "/api/v1/auth/login",
        json={"identifier": "9811111106", "password": "StrongPassword@123"},
    ).json()
    headers = {"Authorization": f"Bearer {s1['access_token']}"}

    # Unchanged password -> 400 PASSWORD_UNCHANGED
    same_pw = client.put(
        "/api/v1/profile/password",
        headers=headers,
        json={
            "current_password": "StrongPassword@123",
            "new_password": "StrongPassword@123",
        },
    )
    assert same_pw.status_code == 400
    assert same_pw.json()["code"] == "PASSWORD_UNCHANGED"

    # Valid password change revokes both s1 and s2 refresh tokens
    change_res = client.put(
        "/api/v1/profile/password",
        headers=headers,
        json={
            "current_password": "StrongPassword@123",
            "new_password": "UpdatedPassword@456",
        },
    )
    assert change_res.status_code == 200

    assert (
        client.post("/api/v1/auth/refresh", json={"refresh_token": s1["refresh_token"]}).status_code
        == 401
    )
    assert (
        client.post("/api/v1/auth/refresh", json={"refresh_token": s2["refresh_token"]}).status_code
        == 401
    )


def test_deactivated_user_cannot_refresh_or_use_existing_access_token(
    client: TestClient, db_session: Session
):
    tokens = _register_user(client, "9811111107")
    user = db_session.get(User, uuid.UUID(tokens["user"]["id"]))
    assert user is not None

    # Deactivate user AFTER issuing valid access & refresh tokens
    user.is_active = False
    db_session.commit()

    # Existing access token immediately rejected by get_current_user
    me_res = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )
    assert me_res.status_code == 401

    # Refresh token also rejected and revoked
    ref_res = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": tokens["refresh_token"]},
    )
    assert ref_res.status_code == 401
    assert ref_res.json()["code"] == "ACCOUNT_INACTIVE"


def test_buyer_profile_update_and_cross_role_isolation(client: TestClient):
    buyer = _register_user(client, "9811111108", role="buyer")
    headers = {"Authorization": f"Bearer {buyer['access_token']}"}

    # Buyer updates buyer profile -> 200
    put_buyer = client.put(
        "/api/v1/profile/buyer",
        headers=headers,
        json={
            "business_name": "Deccan Fresh Procurement",
            "business_type": "wholesaler",
            "gst_number": "27abcde1234f1z5",
            "mandi_license_no": "APMC-PN-2026",
            "preferred_categories": ["Vegetables", "Grains"],
        },
    )
    assert put_buyer.status_code == 200
    assert put_buyer.json()["business_name"] == "Deccan Fresh Procurement"
    assert put_buyer.json()["gst_number"] == "27ABCDE1234F1Z5"

    # Buyer blocked from farmer profile update -> 403
    put_farmer = client.put(
        "/api/v1/profile/farmer",
        headers=headers,
        json={"farm_size_acres": "5.0"},
    )
    assert put_farmer.status_code == 403


def test_admin_cli_does_not_log_secrets_and_validates_uniqueness(
    db_session: Session, monkeypatch, capsys
):
    secret_pw = "SuperSecretAdmin@2026"
    admin, created = ensure_admin_user(
        full_name="CLI Admin",
        phone="9811111109",
        password=secret_pw,
        email="cliadmin@example.com",
        db=db_session,
    )
    assert created is True
    assert admin.role == "admin"

    # Idempotent re-run returns False without error
    _, created_again = ensure_admin_user(
        full_name="CLI Admin",
        phone="9811111109",
        password=secret_pw,
        db=db_session,
    )
    assert created_again is False

    # Non-admin collision rejected
    farmer = User(
        full_name="Farmer One",
        phone="9811111110",
        password_hash=hash_password("FarmerPass@123"),
        role="farmer",
        state="Maharashtra",
        district="Pune",
    )
    db_session.add(farmer)
    db_session.commit()

    with pytest.raises(ValueError, match="belongs to a 'farmer' account"):
        ensure_admin_user(
            full_name="Conflict",
            phone="9811111110",
            password=secret_pw,
            db=db_session,
        )

    # Test main() via env var + verify stdout/stderr never logs password or hash
    monkeypatch.setenv("MANDIMITRA_ADMIN_PHONE", "9811111111")
    monkeypatch.setenv("MANDIMITRA_ADMIN_PASSWORD", secret_pw)
    monkeypatch.setattr("sys.argv", ["create_admin.py"])
    monkeypatch.setattr(
        "app.seed.create_admin.SessionLocal",
        lambda: _SessionContextWrapper(db_session),
    )

    exit_code = admin_cli_main()
    captured = capsys.readouterr()
    assert exit_code == 0
    assert secret_pw not in captured.out
    assert secret_pw not in captured.err
    assert "$argon2" not in captured.out
    assert "$argon2" not in captured.err
    assert "9811111111" in captured.out


class _SessionContextWrapper:
    def __init__(self, session: Session) -> None:
        self._session = session

    def __enter__(self) -> Session:
        return self._session

    def __exit__(self, exc_type, exc, tb) -> bool:
        return False


def test_jwt_algorithm_confusion_issuer_audience_and_claims_enforced(client: TestClient):
    import base64
    import json

    tokens = _register_user(client, "9811111120")
    user_id = tokens["user"]["id"]
    now = datetime.now(timezone.utc)

    def _b64(obj: dict) -> str:
        raw = json.dumps(obj, separators=(",", ":")).encode("utf-8")
        return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")

    base_access = {
        "sub": user_id,
        "role": "farmer",
        "type": "access",
        "jti": str(uuid.uuid4()),
        "iss": settings.JWT_ISSUER,
        "aud": settings.JWT_AUDIENCE,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=10)).timestamp()),
    }

    # 1. alg=none unsigned token rejected
    none_alg_tok = f"{_b64({'alg': 'none', 'typ': 'JWT'})}.{_b64(base_access)}."
    assert (
        client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {none_alg_tok}"}).status_code
        == 401
    )

    # 2. Algorithm confusion: HS384 / HS512 signed with the exact HS256 secret must be rejected
    for wrong_alg in ("HS384", "HS512"):
        tok = jwt.encode(base_access, settings.JWT_SECRET_KEY, algorithm=wrong_alg)
        assert (
            client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tok}"}).status_code
            == 401
        )
        refresh_tok = jwt.encode(
            {
                "sub": user_id,
                "type": "refresh",
                "jti": str(uuid.uuid4()),
                "iss": settings.JWT_ISSUER,
                "aud": settings.JWT_AUDIENCE,
                "iat": int(now.timestamp()),
                "exp": int((now + timedelta(days=1)).timestamp()),
            },
            settings.JWT_SECRET_KEY,
            algorithm=wrong_alg,
        )
        assert (
            client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_tok}).status_code
            == 401
        )

    # 3. Wrong issuer / audience rejected
    wrong_iss = jwt.encode({**base_access, "iss": "evil-issuer"}, settings.JWT_SECRET_KEY, algorithm="HS256")
    wrong_aud = jwt.encode({**base_access, "aud": "wrong-aud"}, settings.JWT_SECRET_KEY, algorithm="HS256")
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {wrong_iss}"}).status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {wrong_aud}"}).status_code == 401

    # 4. Missing mandatory claims (jti, type, iat) rejected
    for required_claim in ("jti", "type", "iat"):
        incomplete = {k: v for k, v in base_access.items() if k != required_claim}
        tok = jwt.encode(incomplete, settings.JWT_SECRET_KEY, algorithm="HS256")
        assert (
            client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tok}"}).status_code
            == 401
        )


def test_multipart_negative_length_and_middleware_body_stream(
    client: TestClient, monkeypatch
):
    import hashlib
    import hmac
    import json
    from app.services.payment_providers import RazorpayPaymentProvider, get_payment_provider

    _register_user(client, "9811111121")

    # 1. Multipart form-data on JSON auth endpoint fails cleanly with 422
    mp_res = client.post(
        "/api/v1/auth/login",
        files={"file": ("probe.txt", b"unexpected multipart payload", "text/plain")},
    )
    assert mp_res.status_code == 422
    assert mp_res.json()["code"] == "VALIDATION_ERROR"

    # Malformed multipart boundary also returns controlled 422 without server crash
    malformed_mp = client.post(
        "/api/v1/auth/login",
        content=b"--brokenboundary\r\nContent-Disposition: form-data; name=\"x\"\r\n",
        headers={"Content-Type": "multipart/form-data; boundary=brokenboundary"},
    )
    assert malformed_mp.status_code == 422

    # 2. Negative Content-Length rejected cleanly by SecurityHardeningMiddleware
    neg_len = client.post(
        "/api/v1/auth/login",
        content=b"{}",
        headers={"Content-Type": "application/json", "Content-Length": "-5"},
    )
    assert neg_len.status_code == 413
    assert neg_len.json()["code"] == "PAYLOAD_TOO_LARGE"

    # 3. Missing Content-Length (streaming body) over MAX_REQUEST_BODY_BYTES -> 413; under -> body passes downstream
    monkeypatch.setattr(settings, "MAX_REQUEST_BODY_BYTES", 80)
    oversized_stream = iter([b'{"identifier":"9811111121",', b'"password":"' + b"X" * 90 + b'"}'])
    big_stream_res = client.post(
        "/api/v1/auth/login",
        content=oversized_stream,
        headers={"Content-Type": "application/json"},
    )
    assert big_stream_res.status_code == 413
    assert big_stream_res.json()["code"] == "PAYLOAD_TOO_LARGE"
    monkeypatch.setattr(settings, "MAX_REQUEST_BODY_BYTES", 1_048_576)

    valid_stream = iter([b'{"identifier":"9811111121",', b'"password":"StrongPassword@123"}'])
    ok_stream_res = client.post(
        "/api/v1/auth/login",
        content=valid_stream,
        headers={"Content-Type": "application/json", "X-Request-ID": "req-phase10-2-stream-01"},
    )
    assert ok_stream_res.status_code == 200, ok_stream_res.text
    assert ok_stream_res.headers.get("x-request-id") == "req-phase10-2-stream-01"

    # 4. Raw body endpoint (payment webhook) receives exact bytes after SecurityHardeningMiddleware stream check
    monkeypatch.setattr(settings, "RAZORPAY_KEY_ID", "rzp_test_p102")
    monkeypatch.setattr(settings, "RAZORPAY_KEY_SECRET", "sec_p102_secret")
    monkeypatch.setattr(settings, "RAZORPAY_WEBHOOK_SECRET", "wh_p102_secret")
    client.app.dependency_overrides[get_payment_provider] = lambda: RazorpayPaymentProvider(
        key_id="rzp_test_p102",
        key_secret="sec_p102_secret",
        webhook_secret="wh_p102_secret",
    )
    try:
        wh_payload = json.dumps(
            {"event": "payment.failed", "payload": {"payment": {"entity": {"id": "pay_none", "order_id": "ord_none"}}}}
        ).encode("utf-8")
        wh_sig = hmac.new(b"wh_p102_secret", wh_payload, hashlib.sha256).hexdigest()
        wh_res = client.post(
            "/api/v1/payments/webhooks/razorpay",
            content=iter([wh_payload[:24], wh_payload[24:]]),
            headers={
                "Content-Type": "application/json",
                "X-Razorpay-Signature": wh_sig,
                "X-Razorpay-Event-Id": "evt_p102_stream_1",
            },
        )
        assert wh_res.status_code == 200, wh_res.text
        wh_body = wh_res.json()
        assert wh_body["status"] == "ok"
        assert wh_body["processing_status"] == "ignored"
    finally:
        client.app.dependency_overrides.pop(get_payment_provider, None)


def test_dotenv_settings_precedence_and_secret_guard(tmp_path, monkeypatch):
    from app.core.config import Settings

    env_file = tmp_path / ".env"
    env_file.write_text(
        "APP_NAME=FromDotEnvFile\nJWT_SECRET_KEY=dotenv-secret-key-at-least-32-chars-ok\n",
        encoding="utf-8",
    )
    before_mtime = env_file.stat().st_mtime_ns

    # 1. Reads from explicit .env file without rewriting it
    cfg_from_file = Settings(_env_file=env_file)
    assert cfg_from_file.APP_NAME == "FromDotEnvFile"
    assert env_file.stat().st_mtime_ns == before_mtime

    # 2. Process environment variables take precedence over .env values
    monkeypatch.setenv("APP_NAME", "FromProcessEnvOverride")
    cfg_override = Settings(_env_file=env_file)
    assert cfg_override.APP_NAME == "FromProcessEnvOverride"

    # 3. Production enforces strong 32+ non-placeholder JWT secret
    with pytest.raises(ValueError, match="Production requires a strong 32\\+ char"):
        Settings(
            _env_file=None,
            APP_ENV="production",
            JWT_SECRET_KEY="replace-with-short-placeholder-32chars",
        )


def test_csv_upload_body_limit_allows_up_to_2mb_and_blocks_oversized(
    client: TestClient, db_session: Session
):
    from app.core.security_middleware import _max_request_body_bytes

    assert _max_request_body_bytes("/api/v1/admin/mandi-prices/import-csv", "POST") > settings.MAX_REQUEST_BODY_BYTES
    assert _max_request_body_bytes("/api/v1/crops", "POST") == settings.MAX_REQUEST_BODY_BYTES

    admin_phone = "9899900011"
    admin_user = User(
        full_name="CSV Admin",
        phone=admin_phone,
        password_hash=hash_password("StrongAdmin@123"),
        role="admin",
        preferred_language="en",
        state="Maharashtra",
        district="Pune",
        verification_status="verified",
        is_active=True,
    )
    db_session.add(admin_user)
    db_session.commit()

    login_res = client.post(
        "/api/v1/auth/login",
        json={"identifier": admin_phone, "password": "StrongAdmin@123"},
    )
    assert login_res.status_code == 200
    admin_headers = {"Authorization": f"Bearer {login_res.json()['access_token']}"}

    # 1.2 MB CSV (> 1 MB default body limit, < 2 MB CSV limit) must pass middleware
    header = b"mandi_name,state,district,crop_name,category,min_price,max_price,modal_price,recorded_date\n"
    row = b"Nashik APMC,Maharashtra,Nashik,Onion,Vegetables,1800,2400,2100,2026-12-01\n"
    csv_1_2mb = header + (row * 16_000)
    assert len(csv_1_2mb) > settings.MAX_REQUEST_BODY_BYTES
    assert len(csv_1_2mb) < settings.MAX_CSV_UPLOAD_BYTES

    res_ok = client.post(
        "/api/v1/admin/mandi-prices/import-csv",
        headers=admin_headers,
        files={"file": ("mandi_1_2mb.csv", csv_1_2mb, "text/csv")},
        data={"dry_run": "true"},
    )
    assert res_ok.status_code == 200, res_ok.text

    # > 2 MB CSV must return 413 PAYLOAD_TOO_LARGE
    csv_oversized = header + (row * 30_000)
    assert len(csv_oversized) > settings.MAX_CSV_UPLOAD_BYTES
    res_big = client.post(
        "/api/v1/admin/mandi-prices/import-csv",
        headers=admin_headers,
        files={"file": ("mandi_oversized.csv", csv_oversized, "text/csv")},
        data={"dry_run": "true"},
    )
    assert res_big.status_code == 413
    assert res_big.json()["code"] == "PAYLOAD_TOO_LARGE"


def test_password_change_rate_limiting(client: TestClient, monkeypatch):
    from app.core.security_middleware import clear_rate_limit_buckets

    tokens = _register_user(client, "9811111199", password="OldPassword@123")
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}

    monkeypatch.setattr(settings, "RATE_LIMIT_ENABLED", True)
    monkeypatch.setattr(settings, "RATE_LIMIT_PASSWORD_CHANGE_PER_MINUTE", 2)
    clear_rate_limit_buckets()
    try:
        for _ in range(2):
            res = client.put(
                "/api/v1/profile/password",
                headers=headers,
                json={"current_password": "WrongPassword@1", "new_password": "NewPassword@123"},
            )
            assert res.status_code == 400
        throttled = client.put(
            "/api/v1/profile/password",
            headers=headers,
            json={"current_password": "WrongPassword@1", "new_password": "NewPassword@123"},
        )
        assert throttled.status_code == 429
        assert throttled.json()["code"] == "RATE_LIMIT_EXCEEDED"
    finally:
        clear_rate_limit_buckets()
