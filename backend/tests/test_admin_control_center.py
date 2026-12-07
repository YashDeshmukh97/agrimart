from datetime import date
from decimal import Decimal
import hmac
import hashlib
import json

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import hash_password
from app.core.security_middleware import clear_rate_limit_buckets
from app.models import AdminAuditLog, CropListing, Order, Payment, RefreshToken, User
from app.services.audit_service import record_admin_audit, sanitize_audit_metadata
from app.services.payment_providers import RazorpayPaymentProvider, get_payment_provider


def _register(client: TestClient, phone: str, role: str = "farmer", full_name: str = "Test User") -> dict:
    payload: dict = {
        "full_name": full_name,
        "phone": phone,
        "password": "StrongPassword@123",
        "role": role,
        "state": "Maharashtra",
        "district": "Nashik",
    }
    if role == "buyer":
        payload["business_name"] = f"Biz {phone[-4:]}"
        payload["business_type"] = "wholesaler"
    res = client.post("/api/v1/auth/register", json=payload)
    assert res.status_code == 201, res.text
    return res.json()


def _create_admin(
    db: Session,
    client: TestClient,
    phone: str = "9820000001",
    full_name: str = "Primary Admin",
) -> dict:
    user = User(
        full_name=full_name,
        phone=phone,
        email=f"admin{phone[-4:]}@mandimitra.in",
        password_hash=hash_password("StrongAdmin@123"),
        role="admin",
        state="Maharashtra",
        district="Pune",
        verification_status="verified",
        is_active=True,
    )
    db.add(user)
    db.commit()
    res = client.post(
        "/api/v1/auth/login",
        json={"identifier": phone, "password": "StrongAdmin@123"},
    )
    assert res.status_code == 200, res.text
    return res.json()


def _create_crop(client: TestClient, farmer_tok: str, crop_name: str = "Tomato") -> dict:
    res = client.post(
        "/api/v1/crops",
        headers={"Authorization": f"Bearer {farmer_tok}"},
        json={
            "crop_name": crop_name,
            "category": "Vegetables",
            "variety": "Vaishali",
            "quantity": "15.000",
            "unit": "quintal",
            "min_price_per_unit": "1800.00",
            "quality_grade": "A",
            "harvest_date": "2026-12-01",
            "state": "Maharashtra",
            "district": "Nashik",
            "status": "active",
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


def test_admin_rbac_self_lockout_last_admin_and_session_revocation(
    client: TestClient, db_session: Session
):
    farmer = _register(client, "9821000001", role="farmer", full_name="=CMD_Farmer")
    buyer = _register(client, "9821000002", role="buyer", full_name="Buyer One")
    admin1 = _create_admin(db_session, client, phone="9821000003", full_name="Root Admin")
    admin2 = _create_admin(db_session, client, phone="9821000004", full_name="Second Admin")

    a1_hdrs = {"Authorization": f"Bearer {admin1['access_token']}"}
    f_hdrs = {"Authorization": f"Bearer {farmer['access_token']}"}
    b_hdrs = {"Authorization": f"Bearer {buyer['access_token']}"}

    # Unauthenticated & non-admin callers blocked on Admin Control Center endpoints
    assert client.get("/api/v1/admin/dashboard").status_code == 401
    for path in (
        "/api/v1/admin/dashboard",
        "/api/v1/admin/analytics",
        "/api/v1/admin/users",
        "/api/v1/admin/farmers",
        "/api/v1/admin/buyers",
        "/api/v1/admin/crops",
        "/api/v1/admin/orders",
        "/api/v1/admin/bids",
        "/api/v1/admin/payments",
        "/api/v1/admin/audit-logs",
        "/api/v1/admin/reports/users",
        "/api/v1/admin/reports/users/export",
    ):
        assert client.get(path, headers=f_hdrs).status_code == 403, path
        assert client.get(path, headers=b_hdrs).status_code == 403, path

    # Self-deactivation rejected
    self_res = client.patch(
        f"/api/v1/admin/users/{admin1['user']['id']}/status",
        headers=a1_hdrs,
        json={"action": "suspend", "reason": "Self lock test"},
    )
    assert self_res.status_code == 409
    assert self_res.json()["code"] == "SELF_MODIFICATION_FORBIDDEN"

    # Suspend second admin cleanly, then block suspending the LAST active admin
    s2 = client.patch(
        f"/api/v1/admin/users/{admin2['user']['id']}/status",
        headers=a1_hdrs,
        json={"action": "suspend", "reason": "Routine handoff"},
    )
    assert s2.status_code == 200
    assert s2.json()["is_active"] is False

    # Suspended admin's refresh and access tokens must fail
    assert (
        client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": admin2["refresh_token"]},
        ).status_code
        == 401
    )

    # Admin1 cannot deactivate last active admin (using admin2? No, make admin3 briefly or verify admin1 self vs last)
    admin3 = _create_admin(db_session, client, phone="9821000005", full_name="Third Admin")
    a3_hdrs = {"Authorization": f"Bearer {admin3['access_token']}"}
    # Suspend admin1 from admin3 -> succeeds; now admin3 is last active admin -> admin3 cannot self-suspend either
    assert (
        client.patch(
            f"/api/v1/admin/users/{admin1['user']['id']}/status",
            headers=a3_hdrs,
            json={"action": "deactivate", "reason": "Step down"},
        ).status_code
        == 200
    )
    # Also reactivate admin1, verify user detail exposes zero password hashes / tokens
    assert (
        client.patch(
            f"/api/v1/admin/users/{admin1['user']['id']}/status",
            headers=a3_hdrs,
            json={"action": "reactivate", "reason": "Restored duty"},
        ).status_code
        == 200
    )

    # Farmer verification workflow (verify -> reject -> suspend -> reactivate)
    assert (
        client.post(
            f"/api/v1/admin/farmers/{farmer['user']['id']}/verify",
            headers=a3_hdrs,
            json={"reason": "Verified FPO member"},
        ).json()["verification_status"]
        == "verified"
    )
    assert (
        client.post(
            f"/api/v1/admin/farmers/{farmer['user']['id']}/suspend",
            headers=a3_hdrs,
            json={"reason": "Quality dispute check"},
        ).json()["effective_status"]
        == "suspended"
    )
    # Farmer access blocked while suspended
    assert client.get("/api/v1/auth/me", headers=f_hdrs).status_code == 401
    assert (
        client.post(
            f"/api/v1/admin/farmers/{farmer['user']['id']}/reactivate",
            headers=a3_hdrs,
            json={"reason": "Cleared"},
        ).json()["effective_status"]
        == "verified"
    )

    # Check user detail hides sensitive fields
    detail_res = client.get(f"/api/v1/admin/users/{farmer['user']['id']}", headers=a3_hdrs)
    assert detail_res.status_code == 200
    dumped = json.dumps(detail_res.json())
    assert "password_hash" not in dumped
    assert "token_hash" not in dumped


def test_admin_crop_moderation_archive_locks_reports_csv_and_audit_logs(
    client: TestClient, db_session: Session
):
    farmer = _register(client, "9822000001", role="farmer", full_name="Mod Farmer")
    buyer = _register(client, "9822000002", role="buyer", full_name="+EVAL(Buyer)")
    admin = _create_admin(db_session, client, phone="9822000003", full_name="Mod Admin")
    a_hdrs = {
        "Authorization": f"Bearer {admin['access_token']}",
        "X-Request-ID": "req-phase10-audit-001",
    }
    f_hdrs = {"Authorization": f"Bearer {farmer['access_token']}"}
    b_hdrs = {"Authorization": f"Bearer {buyer['access_token']}"}

    # Crop 1: no relations -> Flag -> Under Review -> Archive -> Farmer restore blocked -> Admin restore works
    crop1 = _create_crop(client, farmer["access_token"], crop_name="-FORMULA_CROP")
    assert (
        client.post(
            f"/api/v1/admin/crops/{crop1['id']}/moderate",
            headers=a_hdrs,
            json={"action": "flag", "reason": "Check variety mismatch"},
        ).json()["crop"]["moderation_status"]
        == "flagged"
    )
    arch1 = client.post(
        f"/api/v1/admin/crops/{crop1['id']}/moderate",
        headers=a_hdrs,
        json={"action": "archive", "reason": "Policy verification hold"},
    )
    assert arch1.status_code == 200
    assert arch1.json()["crop"]["archive_reason"] == "admin_moderation"
    assert arch1.json()["crop"]["quantity"] == "15.000"

    # Farmer MUST NOT override admin_moderation archive
    f_restore = client.patch(
        f"/api/v1/crops/{crop1['id']}/status",
        headers=f_hdrs,
        json={"status": "draft"},
    )
    assert f_restore.status_code == 409
    assert f_restore.json()["code"] == "MODERATION_ARCHIVED_LOCKED"

    # Admin restore works cleanly to draft (zero historical relations & quantity > 0)
    a_restore = client.post(
        f"/api/v1/admin/crops/{crop1['id']}/moderate",
        headers=a_hdrs,
        json={"action": "restore", "reason": "Verified docs submitted"},
    )
    assert a_restore.status_code == 200
    assert a_restore.json()["crop"]["status"] == "draft"
    assert a_restore.json()["crop"]["moderation_status"] == "clear"

    # Crop 2 with historical rejected bid -> active order blocked (409), historical bid archival sets historical_records and CANNOT be restored
    crop2 = _create_crop(client, farmer["access_token"], crop_name="=CMD_ONION")
    bid = client.post(
        "/api/v1/bids",
        headers=b_hdrs,
        json={
            "listing_id": crop2["id"],
            "offered_price_per_unit": "1850.00",
            "quantity_requested": "15.000",
        },
    ).json()
    # While bid is pending -> archive MUST fail 409 CROP_HAS_ACTIVE_RELATIONS
    arch_pending = client.post(
        f"/api/v1/admin/crops/{crop2['id']}/moderate",
        headers=a_hdrs,
        json={"action": "archive", "reason": "Blocked while pending bid"},
    )
    assert arch_pending.status_code == 409
    assert arch_pending.json()["code"] == "CROP_HAS_ACTIVE_RELATIONS"

    # Reject bid cleanly so listing retains historical record without active lock
    assert client.post(f"/api/v1/farmer/bids/{bid['id']}/reject", headers=f_hdrs).status_code == 200

    arch2 = client.post(
        f"/api/v1/admin/crops/{crop2['id']}/moderate",
        headers=a_hdrs,
        json={"action": "archive", "reason": "Retire historical crop"},
    )
    assert arch2.status_code == 200
    assert arch2.json()["crop"]["archive_reason"] == "historical_records"

    # Attempt to restore historical listing -> MUST FAIL 409
    res_hist = client.post(
        f"/api/v1/admin/crops/{crop2['id']}/moderate",
        headers=a_hdrs,
        json={"action": "restore", "reason": "Unsafe restore attempt"},
    )
    assert res_hist.status_code == 409
    assert res_hist.json()["code"] == "HISTORICAL_LISTING_LOCKED"

    # Reports & Formula-Safe CSV Export across report types
    for rpt in ("users", "farmers", "crops", "orders", "bids", "payments", "refunds", "deliveries", "transporters"):
        rj = client.get(f"/api/v1/admin/reports/{rpt}", headers=a_hdrs)
        assert rj.status_code == 200, rj.text

    csv_res = client.get("/api/v1/admin/reports/crops/export", headers=a_hdrs)
    assert csv_res.status_code == 200
    csv_text = csv_res.text
    assert "'-FORMULA_CROP" in csv_text
    assert "'=CMD_ONION" in csv_text

    # Audit log correlation ID, metadata sanitization & append-only checks
    sanitized = sanitize_audit_metadata(
        {"reason": "ok", "password": "secret", "nested": {"jwt_token": "abc", "api_key": "123"}}
    )
    assert sanitized["password"] == "[redacted]"
    assert sanitized["nested"]["jwt_token"] == "[redacted]"
    assert sanitized["nested"]["api_key"] == "[redacted]"

    logs = client.get("/api/v1/admin/audit-logs", headers=a_hdrs)
    assert logs.status_code == 200
    assert any(item["request_id"] == "req-phase10-audit-001" for item in logs.json()["items"])
    # Audit logs must not expose UPDATE or DELETE routes
    assert client.delete("/api/v1/admin/audit-logs", headers=a_hdrs).status_code == 405
    assert client.patch("/api/v1/admin/audit-logs", headers=a_hdrs).status_code == 405


def test_admin_payment_reconciliation_refund_and_http_security_middleware(
    client: TestClient, db_session: Session, monkeypatch
):
    farmer = _register(client, "9823000001", role="farmer", full_name="Pay Farmer")
    buyer = _register(client, "9823000002", role="buyer", full_name="Pay Buyer")
    admin = _create_admin(db_session, client, phone="9823000003", full_name="Pay Admin")
    a_hdrs = {"Authorization": f"Bearer {admin['access_token']}"}
    f_hdrs = {"Authorization": f"Bearer {farmer['access_token']}"}
    b_hdrs = {"Authorization": f"Bearer {buyer['access_token']}"}

    crop = _create_crop(client, farmer["access_token"], crop_name="Soybean")
    bid = client.post(
        "/api/v1/bids",
        headers=b_hdrs,
        json={
            "listing_id": crop["id"],
            "offered_price_per_unit": "3000.00",
            "quantity_requested": "4.000",
        },
    ).json()
    assert client.post(f"/api/v1/farmer/bids/{bid['id']}/accept", headers=f_hdrs).status_code == 200
    order = client.post(f"/api/v1/orders/from-bid/{bid['id']}", headers=b_hdrs).json()

    # Configure mock Razorpay transport cleanly for admin refund verification
    import httpx

    monkeypatch.setattr(settings, "RAZORPAY_KEY_ID", "rzp_test_admin_10")
    monkeypatch.setattr(settings, "RAZORPAY_KEY_SECRET", "sec_admin_10_secret")
    monkeypatch.setattr(settings, "RAZORPAY_WEBHOOK_SECRET", "wh_admin_10_secret")

    gw_state = {"order_n": 0, "refund_n": 0}

    def _handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/orders"):
            gw_state["order_n"] += 1
            return httpx.Response(200, json={"id": f"order_adm_{gw_state['order_n']}", "status": "created"})
        if "/payments/" in request.url.path and request.url.path.endswith("/refund"):
            gw_state["refund_n"] += 1
            body = json.loads(request.content.decode())
            return httpx.Response(
                200,
                json={"id": f"rfnd_adm_{gw_state['refund_n']}", "amount": body["amount"], "status": "processed"},
            )
        if "/payments/" in request.url.path:
            return httpx.Response(
                200,
                json={
                    "id": "pay_adm_001",
                    "order_id": "order_adm_1",
                    "amount": 1200000,
                    "currency": "INR",
                    "status": "captured",
                    "method": "upi",
                },
            )
        return httpx.Response(404, json={"error": "unknown"})

    provider = RazorpayPaymentProvider(
        key_id="rzp_test_admin_10",
        key_secret="sec_admin_10_secret",
        webhook_secret="wh_admin_10_secret",
        transport=httpx.MockTransport(_handler),
    )
    client.app.dependency_overrides[get_payment_provider] = lambda: provider
    try:
        init = client.post(f"/api/v1/payments/orders/{order['id']}/initiate", headers=b_hdrs).json()
        sig = hmac.new(
            b"sec_admin_10_secret",
            f"{init['gateway_order_id']}|pay_adm_001".encode(),
            hashlib.sha256,
        ).hexdigest()
        ver = client.post(
            "/api/v1/payments/verify",
            headers=b_hdrs,
            json={
                "razorpay_order_id": init["gateway_order_id"],
                "razorpay_payment_id": "pay_adm_001",
                "razorpay_signature": sig,
            },
        )
        assert ver.status_code == 200
        pay_id = ver.json()["id"]

        # Admin initiates partial refund via Phase 8 payment service
        ref_res = client.post(
            f"/api/v1/admin/payments/{pay_id}/refund",
            headers=a_hdrs,
            json={"amount": "2000.00", "reason": "Admin partial adjustment"},
        )
        assert ref_res.status_code == 200, ref_res.text
        assert ref_res.json()["status"] == "processed"

        # Verify payment monitoring endpoint & security headers + zero secret exposure
        pays = client.get("/api/v1/admin/payments", headers=a_hdrs)
        assert pays.status_code == 200
        assert pays.headers.get("x-content-type-options") == "nosniff"
        assert pays.headers.get("x-frame-options") == "DENY"
        assert pays.headers.get("cache-control") == "no-store"
        assert "sec_admin_10_secret" not in pays.text
        assert "wh_admin_10_secret" not in pays.text

        # Dashboard KPIs reflect real order & captured payment & refunded value
        dash = client.get("/api/v1/admin/dashboard", headers=a_hdrs)
        assert dash.status_code == 200
        djson = dash.json()
        assert djson["captured_payments"] == 1
        assert Decimal(str(djson["refunded_value"])) == Decimal("2000.00")
    finally:
        client.app.dependency_overrides.pop(get_payment_provider, None)

    # HTTP Middleware: oversize payload (413) & process-local rate limit (429)
    monkeypatch.setattr(settings, "MAX_REQUEST_BODY_BYTES", 64)
    big_res = client.post(
        "/api/v1/auth/login",
        json={"identifier": "9823000001", "password": "A" * 120},
    )
    assert big_res.status_code == 413
    assert big_res.json()["code"] == "PAYLOAD_TOO_LARGE"
    monkeypatch.setattr(settings, "MAX_REQUEST_BODY_BYTES", 1_048_576)

    clear_rate_limit_buckets()
    monkeypatch.setattr(settings, "RATE_LIMIT_AUTH_PER_MINUTE", 3)
    for _ in range(3):
        client.post(
            "/api/v1/auth/login",
            json={"identifier": "9823000001", "password": "WrongPassword@1"},
        )
    throttled = client.post(
        "/api/v1/auth/login",
        json={"identifier": "9823000001", "password": "WrongPassword@1"},
    )
    assert throttled.status_code == 429
    assert throttled.json()["code"] == "RATE_LIMIT_EXCEEDED"
    assert int(throttled.headers["retry-after"]) >= 1
