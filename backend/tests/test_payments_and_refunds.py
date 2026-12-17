from decimal import Decimal
import hashlib
import hmac
import json
import uuid

from fastapi.testclient import TestClient
import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.main import create_app
from app.models import (
    CropListing,
    Notification,
    Order,
    OrderHistory,
    Payment,
    PaymentRefund,
    PaymentWebhookEvent,
)
from app.services.payment_providers import RazorpayPaymentProvider, get_payment_provider

TEST_KEY_ID = "rzp_test_unit_999999"
TEST_KEY_SECRET = "test_secret_not_real_123456"
TEST_WEBHOOK_SECRET = "test_webhook_secret_abcdef"


class FakeRazorpayGatewayState:
    """In-memory Razorpay REST transport double paired with REAL HMAC-SHA256 signatures."""

    def __init__(self) -> None:
        self.order_seq = 0
        self.refund_seq = 0
        self.payments: dict[str, dict] = {}
        self.fail_next_refund = False
        self.refund_status_override: str = "processed"
        self.orders_created_calls = 0

    def sign_checkout(self, order_id: str, payment_id: str) -> str:
        msg = f"{order_id}|{payment_id}".encode("utf-8")
        return hmac.new(TEST_KEY_SECRET.encode("utf-8"), msg, hashlib.sha256).hexdigest()

    def sign_webhook(self, raw_body: bytes) -> str:
        return hmac.new(TEST_WEBHOOK_SECRET.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()

    def handler(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if request.method == "POST" and path.endswith("/v1/orders"):
            self.orders_created_calls += 1
            body = json.loads(request.content.decode("utf-8"))
            self.order_seq += 1
            return httpx.Response(
                200,
                json={
                    "id": f"order_test_{self.order_seq:04d}",
                    "entity": "order",
                    "amount": body["amount"],
                    "currency": body["currency"],
                    "receipt": body["receipt"],
                    "status": "created",
                },
            )

        if request.method == "GET" and "/v1/payments/" in path:
            pid = path.rsplit("/", 1)[-1]
            data = self.payments.get(pid)
            if not data:
                return httpx.Response(
                    404,
                    json={"error": {"description": f"Payment {pid} not found."}},
                )
            return httpx.Response(200, json=data)

        if request.method == "POST" and path.endswith("/refund"):
            if self.fail_next_refund:
                self.fail_next_refund = False
                return httpx.Response(
                    400,
                    json={"error": {"description": "Gateway temporary refund error."}},
                )
            parts = path.split("/")
            pid = parts[-2]
            body = json.loads(request.content.decode("utf-8"))
            self.refund_seq += 1
            return httpx.Response(
                200,
                json={
                    "id": f"rfnd_test_{self.refund_seq:04d}",
                    "entity": "refund",
                    "payment_id": pid,
                    "amount": body["amount"],
                    "currency": "INR",
                    "status": self.refund_status_override,
                    "receipt": body.get("receipt"),
                },
            )

        return httpx.Response(404, json={"error": {"description": "Unhandled gateway mock route"}})

    def make_provider(self) -> RazorpayPaymentProvider:
        return RazorpayPaymentProvider(
            key_id=TEST_KEY_ID,
            key_secret=TEST_KEY_SECRET,
            webhook_secret=TEST_WEBHOOK_SECRET,
            api_base_url="https://api.razorpay.com/v1",
            transport=httpx.MockTransport(self.handler),
        )


def _client_with_gateway(db_session: Session, gateway_state: FakeRazorpayGatewayState) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_db] = lambda: (yield db_session)
    provider = gateway_state.make_provider()
    app.dependency_overrides[get_payment_provider] = lambda: provider
    return TestClient(app)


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
        payload["business_name"] = f"Agro Biz {phone[-4:]}"
        payload["business_type"] = "wholesaler"
    res = client.post("/api/v1/auth/register", json=payload)
    assert res.status_code == 201, res.text
    return res.json()


def _setup_placed_order(client: TestClient, farmer_phone: str, buyer_phone: str, quantity: str = "10.000", price: str = "2100.00") -> tuple[dict, dict, dict]:
    farmer = _register(client, farmer_phone, role="farmer", full_name="Farmer Seller")
    buyer = _register(client, buyer_phone, role="buyer", full_name="Buyer Payer")
    f_hdrs = {"Authorization": f"Bearer {farmer['access_token']}"}
    b_hdrs = {"Authorization": f"Bearer {buyer['access_token']}"}

    crop = client.post(
        "/api/v1/crops",
        headers=f_hdrs,
        json={
            "crop_name": "Onion",
            "category": "Vegetables",
            "variety": "Red Nashik",
            "quantity": "20.000",
            "unit": "quintal",
            "min_price_per_unit": "2200.00",
            "quality_grade": "A",
            "harvest_date": "2026-12-01",
            "state": "Maharashtra",
            "district": "Nashik",
            "status": "active",
        },
    ).json()

    bid = client.post(
        "/api/v1/bids",
        headers=b_hdrs,
        json={"listing_id": crop["id"], "offered_price_per_unit": price, "quantity_requested": quantity},
    ).json()

    assert client.post(f"/api/v1/farmer/bids/{bid['id']}/accept", headers=f_hdrs).status_code == 200
    order = client.post(f"/api/v1/orders/from-bid/{bid['id']}", headers=b_hdrs).json()
    return farmer, buyer, order


def test_missing_gateway_config_returns_503_without_fake_payment(client: TestClient):
    """Unconfigured credentials must produce 503 configuration error, never a fake payment."""
    _farmer, buyer, order = _setup_placed_order(client, "9855550001", "9855550002")
    b_hdrs = {"Authorization": f"Bearer {buyer['access_token']}"}

    cfg = client.get("/api/v1/payments/config")
    assert cfg.status_code == 200
    assert cfg.json()["configured"] is False
    assert cfg.json()["mode"] == "test"

    res = client.post(f"/api/v1/payments/orders/{order['id']}/initiate", headers=b_hdrs)
    assert res.status_code == 503
    assert res.json()["code"] == "PAYMENT_GATEWAY_NOT_CONFIGURED"

    wh = client.post(
        "/api/v1/payments/webhooks/razorpay",
        content=b'{"event":"payment.captured"}',
        headers={"X-Razorpay-Signature": "deadbeef"},
    )
    assert wh.status_code == 503
    assert wh.json()["code"] == "PAYMENT_WEBHOOK_NOT_CONFIGURED"


def test_payment_initiation_verification_retry_security_and_no_secret_leak(db_session: Session):
    gw = FakeRazorpayGatewayState()
    with _client_with_gateway(db_session, gw) as client:
        farmer, buyer, order = _setup_placed_order(client, "9855550011", "9855550012", quantity="10.000", price="2100.00")
        other_buyer = _register(client, "9855550013", role="buyer", full_name="Other Buyer")
        f_hdrs = {"Authorization": f"Bearer {farmer['access_token']}"}
        b_hdrs = {"Authorization": f"Bearer {buyer['access_token']}"}
        o_hdrs = {"Authorization": f"Bearer {other_buyer['access_token']}"}

        # Client cannot override payable amount / currency (extra="forbid")
        assert (
            client.post(
                f"/api/v1/payments/orders/{order['id']}/initiate",
                headers=b_hdrs,
                json={"amount": "1.00", "currency": "USD"},
            ).status_code
            == 422
        )

        # RBAC & IDOR checks
        assert client.post(f"/api/v1/payments/orders/{order['id']}/initiate", headers=o_hdrs).status_code == 403
        assert client.post(f"/api/v1/payments/orders/{order['id']}/initiate", headers=f_hdrs).status_code == 403

        # Attempt 1 initiation -> server calculates ₹21,000.00 = 2,100,000 paise
        init1 = client.post(
            f"/api/v1/payments/orders/{order['id']}/initiate",
            headers={**b_hdrs, "Idempotency-Key": "idem-attempt-1"},
        )
        assert init1.status_code == 200, init1.text
        init1_data = init1.json()
        assert Decimal(init1_data["amount"]) == Decimal("21000.00")
        assert init1_data["amount_paise"] == 2100000
        assert init1_data["currency"] == "INR"
        assert init1_data["gateway_key_id"] == TEST_KEY_ID
        assert TEST_KEY_SECRET not in json.dumps(init1_data)
        assert TEST_WEBHOOK_SECRET not in json.dumps(init1_data)

        # Retry initiation reuses same active gateway order without hitting Razorpay again
        init_retry = client.post(f"/api/v1/payments/orders/{order['id']}/initiate", headers=b_hdrs)
        assert init_retry.status_code == 200
        assert init_retry.json()["gateway_order_id"] == init1_data["gateway_order_id"]
        assert gw.orders_created_calls == 1

        # 1. Forged signature rejected -> payment marked failed, order unpaid, retry allowed!
        bad_verify = client.post(
            "/api/v1/payments/verify",
            headers=b_hdrs,
            json={
                "razorpay_order_id": init1_data["gateway_order_id"],
                "razorpay_payment_id": "pay_test_bad_sig",
                "razorpay_signature": "0" * 64,
            },
        )
        assert bad_verify.status_code == 400
        assert bad_verify.json()["code"] == "PAYMENT_VERIFICATION_FAILED"
        assert client.get(f"/api/v1/orders/{order['id']}", headers=b_hdrs).json()["payment_status"] == "failed"

        # 2. Retry initiates Attempt 2 (preserves Attempt 1 failure record)
        init2 = client.post(f"/api/v1/payments/orders/{order['id']}/initiate", headers=b_hdrs)
        assert init2.status_code == 200
        init2_data = init2.json()
        assert init2_data["gateway_order_id"] != init1_data["gateway_order_id"]
        assert gw.orders_created_calls == 2

        # Wrong amount reported by gateway must fail verification!
        gw.payments["pay_test_wrong_amt"] = {
            "id": "pay_test_wrong_amt",
            "order_id": init2_data["gateway_order_id"],
            "amount": 100,
            "currency": "INR",
            "status": "captured",
            "method": "upi",
        }
        wrong_amt = client.post(
            "/api/v1/payments/verify",
            headers=b_hdrs,
            json={
                "razorpay_order_id": init2_data["gateway_order_id"],
                "razorpay_payment_id": "pay_test_wrong_amt",
                "razorpay_signature": gw.sign_checkout(init2_data["gateway_order_id"], "pay_test_wrong_amt"),
            },
        )
        assert wrong_amt.status_code == 400
        assert wrong_amt.json()["code"] == "PAYMENT_AMOUNT_MISMATCH"

        # 3. Attempt 3: authorized only must NOT mark order paid!
        init3_data = client.post(f"/api/v1/payments/orders/{order['id']}/initiate", headers=b_hdrs).json()
        gw.payments["pay_test_auth_then_cap"] = {
            "id": "pay_test_auth_then_cap",
            "order_id": init3_data["gateway_order_id"],
            "amount": 2100000,
            "currency": "INR",
            "status": "authorized",
            "method": "card",
            "card": {"last4": "4242"},
            "vpa": "buyer@okaxis",
        }
        auth_only = client.post(
            "/api/v1/payments/verify",
            headers=b_hdrs,
            json={
                "razorpay_order_id": init3_data["gateway_order_id"],
                "razorpay_payment_id": "pay_test_auth_then_cap",
                "razorpay_signature": gw.sign_checkout(init3_data["gateway_order_id"], "pay_test_auth_then_cap"),
            },
        )
        assert auth_only.status_code == 409
        assert auth_only.json()["code"] == "PAYMENT_NOT_CAPTURED"
        assert client.get(f"/api/v1/orders/{order['id']}", headers=b_hdrs).json()["payment_status"] != "paid"

        # Now gateway captures pay_test_auth_then_cap -> verify succeeds & scrubs sensitive card/vpa fields
        gw.payments["pay_test_auth_then_cap"]["status"] = "captured"
        sig3 = gw.sign_checkout(init3_data["gateway_order_id"], "pay_test_auth_then_cap")
        ok_verify = client.post(
            "/api/v1/payments/verify",
            headers=b_hdrs,
            json={
                "razorpay_order_id": init3_data["gateway_order_id"],
                "razorpay_payment_id": "pay_test_auth_then_cap",
                "razorpay_signature": sig3,
            },
        )
        assert ok_verify.status_code == 200, ok_verify.text
        v_data = ok_verify.json()
        assert v_data["status"] == "captured"
        assert v_data["is_primary_capture"] is True
        assert v_data["gateway_signature_verified"] is True
        assert v_data["payment_method"] == "card"
        assert "4242" not in json.dumps(v_data)
        assert "buyer@okaxis" not in json.dumps(v_data)

        # Already-paid order cannot initiate a new checkout
        assert client.post(f"/api/v1/payments/orders/{order['id']}/initiate", headers=b_hdrs).status_code == 409

        # Duplicate verify is idempotent and does NOT duplicate notifications
        ok_dup = client.post(
            "/api/v1/payments/verify",
            headers=b_hdrs,
            json={
                "razorpay_order_id": init3_data["gateway_order_id"],
                "razorpay_payment_id": "pay_test_auth_then_cap",
                "razorpay_signature": sig3,
            },
        )
        assert ok_dup.status_code == 200
        assert (
            len(
                db_session.scalars(
                    select(Notification).where(
                        Notification.user_id == uuid.UUID(buyer["user"]["id"]),
                        Notification.type == "payment_captured",
                    )
                ).all()
            )
            == 1
        )

        # Payment history preserves all 3 attempts (2 failed + 1 captured)
        hist_res = client.get(f"/api/v1/payments/my?order_id={order['id']}", headers=b_hdrs)
        assert hist_res.status_code == 200
        assert hist_res.json()["total"] == 3

        # Farmer can see payment status on /farmer/payments without buyer card/UPI secrets; IDOR blocked
        f_pay = client.get(f"/api/v1/farmer/payments?order_id={order['id']}", headers=f_hdrs)
        assert f_pay.status_code == 200
        assert f_pay.json()["total"] == 3
        assert client.get(f"/api/v1/payments/{v_data['id']}", headers=o_hdrs).status_code == 403
        assert client.post(f"/api/v1/payments/{v_data['id']}/refunds", headers=b_hdrs).status_code == 409


def test_webhook_idempotency_out_of_order_late_capture_and_refund_lifecycle(db_session: Session):
    gw = FakeRazorpayGatewayState()
    with _client_with_gateway(db_session, gw) as client:
        farmer, buyer, order = _setup_placed_order(client, "9855550021", "9855550022", quantity="5.000", price="2000.00")
        f_hdrs = {"Authorization": f"Bearer {farmer['access_token']}"}
        b_hdrs = {"Authorization": f"Bearer {buyer['access_token']}"}

        init_data = client.post(f"/api/v1/payments/orders/{order['id']}/initiate", headers=b_hdrs).json()

        def send_wh(event_id: str, body: dict, bad_sig: bool = False):
            raw = json.dumps(body, separators=(",", ":")).encode("utf-8")
            sig = "bad" if bad_sig else gw.sign_webhook(raw)
            return client.post(
                "/api/v1/payments/webhooks/razorpay",
                content=raw,
                headers={"X-Razorpay-Signature": sig, "X-Razorpay-Event-Id": event_id},
            )

        # Invalid webhook signature rejected
        cap_payload = {
            "event": "payment.captured",
            "payload": {
                "payment": {
                    "entity": {
                        "id": "pay_wh_001",
                        "order_id": init_data["gateway_order_id"],
                        "amount": 1000000,
                        "currency": "INR",
                        "status": "captured",
                        "method": "upi",
                    }
                }
            },
        }
        assert send_wh("evt_bad", cap_payload, bad_sig=True).status_code == 401

        # Valid webhook captures payment & updates order
        r1 = send_wh("evt_cap_1", cap_payload)
        assert r1.status_code == 200
        assert r1.json()["processing_status"] == "processed"
        assert client.get(f"/api/v1/orders/{order['id']}", headers=b_hdrs).json()["payment_status"] == "paid"

        # Duplicate webhook delivery is idempotent
        r2 = send_wh("evt_cap_1", cap_payload)
        assert r2.status_code == 200
        assert r2.json()["processing_status"] == "duplicate"

        # Out-of-order payment.failed after capture must NOT downgrade captured payment!
        fail_wh = send_wh(
            "evt_late_fail",
            {
                "event": "payment.failed",
                "payload": {
                    "payment": {
                        "entity": {
                            "id": "pay_wh_001",
                            "order_id": init_data["gateway_order_id"],
                            "amount": 1000000,
                            "currency": "INR",
                            "status": "failed",
                            "error_description": "Delayed fail ping",
                        }
                    }
                },
            },
        )
        assert fail_wh.status_code == 200
        assert client.get(f"/api/v1/orders/{order['id']}", headers=b_hdrs).json()["payment_status"] == "paid"

        # Unsupported event ignored safely
        assert send_wh("evt_unknown", {"event": "invoice.paid", "payload": {}}).json()["processing_status"] == "ignored"

        # Cancel PAID order while gateway returns 'pending' -> order becomes cancelled + refund_pending (NEVER refunded prematurely!)
        gw.refund_status_override = "pending"
        cancel_res = client.post(
            f"/api/v1/orders/{order['id']}/cancel",
            headers=b_hdrs,
            json={"reason": "Buyer plan changed"},
        )
        assert cancel_res.status_code == 200, cancel_res.text
        c_json = cancel_res.json()
        assert c_json["status"] == "cancelled"
        assert c_json["payment_status"] == "refund_pending"
        assert c_json["inventory_restored"] is True

        # Webhook refund.processed completes refund & flips order.payment_status -> refunded!
        pay_row = client.get(f"/api/v1/payments/my?order_id={order['id']}", headers=b_hdrs).json()["items"][0]
        refund_list = client.get(f"/api/v1/payments/{pay_row['id']}/refunds", headers=b_hdrs).json()
        assert len(refund_list) == 1
        gw_refund_id = refund_list[0]["gateway_refund_id"]

        r_proc = send_wh(
            "evt_rfnd_proc",
            {
                "event": "refund.processed",
                "payload": {
                    "refund": {
                        "entity": {
                            "id": gw_refund_id,
                            "payment_id": "pay_wh_001",
                            "amount": 1000000,
                            "currency": "INR",
                            "status": "processed",
                        }
                    }
                },
            },
        )
        assert r_proc.status_code == 200
        assert client.get(f"/api/v1/orders/{order['id']}", headers=b_hdrs).json()["payment_status"] == "refunded"

        # Exceeding captured amount must fail 409
        assert (
            client.post(
                f"/api/v1/payments/{pay_row['id']}/refunds",
                headers=b_hdrs,
                json={"amount": "100.00"},
            ).status_code
            == 409
        )

        # Late payment capture webhook on an ALREADY-CANCELLED order must NOT reactivate it or deduct stock!
        _f2, b2, order2 = _setup_placed_order(client, "9855550031", "9855550032", quantity="4.000", price="1800.00")
        b2_hdrs = {"Authorization": f"Bearer {b2['access_token']}"}
        init_o2 = client.post(f"/api/v1/payments/orders/{order2['id']}/initiate", headers=b2_hdrs).json()
        assert client.post(f"/api/v1/orders/{order2['id']}/cancel", headers=b2_hdrs).status_code == 200
        crop2_qty_after_cancel = db_session.get(CropListing, uuid.UUID(order2["listing_id"])).quantity
        assert crop2_qty_after_cancel == Decimal("20.000")

        late_cap = send_wh(
            "evt_late_cap",
            {
                "event": "payment.captured",
                "payload": {
                    "payment": {
                        "entity": {
                            "id": "pay_late_cancelled",
                            "order_id": init_o2["gateway_order_id"],
                            "amount": init_o2["amount_paise"],
                            "currency": "INR",
                            "status": "captured",
                            "method": "netbanking",
                        }
                    }
                },
            },
        )
        assert late_cap.status_code == 200
        o2_after = client.get(f"/api/v1/orders/{order2['id']}", headers=b2_hdrs).json()
        assert o2_after["status"] == "cancelled"
        assert o2_after["payment_status"] == "reconciliation_required"
        assert db_session.get(CropListing, uuid.UUID(order2["listing_id"])).quantity == Decimal("20.000")

        # Partial refund + failure visibility retry flow on late-captured payment
        p_late = client.get(f"/api/v1/payments/my?order_id={order2['id']}", headers=b2_hdrs).json()["items"][0]
        assert p_late["needs_reconciliation"] is True
        gw.refund_status_override = "processed"
        part1 = client.post(
            f"/api/v1/payments/{p_late['id']}/refunds",
            headers={**b2_hdrs, "Idempotency-Key": "partial-1"},
            json={"amount": "3000.00", "reason": "Partial reconciliation"},
        )
        assert part1.status_code == 200
        assert part1.json()["status"] == "processed"

        # Simulate failed gateway call on 2nd refund -> failure remains visible & retryable
        gw.fail_next_refund = True
        part_fail = client.post(
            f"/api/v1/payments/{p_late['id']}/refunds",
            headers=b2_hdrs,
            json={"amount": "4200.00", "reason": "Remaining refund"},
        )
        assert part_fail.status_code == 502

        # Retry remaining ₹4,200 succeeds cleanly
        part2 = client.post(
            f"/api/v1/payments/{p_late['id']}/refunds",
            headers={**b2_hdrs, "Idempotency-Key": "partial-2"},
            json={"amount": "4200.00", "reason": "Remaining refund retry"},
        )
        assert part2.status_code == 200
        all_rfnds = client.get(f"/api/v1/payments/{p_late['id']}/refunds", headers=b2_hdrs).json()
        assert [r["status"] for r in all_rfnds] == ["processed", "failed", "processed"]


def test_phase_a2_payment_pagination_with_multiple_refunds(db_session: Session):
    gw = FakeRazorpayGatewayState()
    with _client_with_gateway(db_session, gw) as client:
        farmer, buyer, order1 = _setup_placed_order(client, "9855559901", "9855559902", quantity="10.000", price="2000.00")
        b_hdrs = {"Authorization": f"Bearer {buyer['access_token']}"}
        f_hdrs = {"Authorization": f"Bearer {farmer['access_token']}"}

        # Create 2 more orders for the same farmer & buyer
        crop_id = order1["listing_id"]
        o_ids = [order1["id"]]
        for _ in range(2):
            bid = client.post(
                "/api/v1/bids",
                headers=b_hdrs,
                json={"listing_id": crop_id, "offered_price_per_unit": "2000.00", "quantity_requested": "2.000"},
            ).json()
            assert client.post(f"/api/v1/farmer/bids/{bid['id']}/accept", headers=f_hdrs).status_code == 200
            ord_res = client.post(f"/api/v1/orders/from-bid/{bid['id']}", headers=b_hdrs)
            assert ord_res.status_code == 200
            o_ids.append(ord_res.json()["id"])

        payment_ids: list[str] = []
        for idx, oid in enumerate(o_ids):
            init_res = client.post(f"/api/v1/payments/orders/{oid}/initiate", headers=b_hdrs).json()
            pid = init_res["payment_id"]
            payment_ids.append(pid)
            rp_order_id = init_res["gateway_order_id"]
            rp_pay_id = f"pay_page_{idx}"
            gw.payments[rp_pay_id] = {
                "id": rp_pay_id,
                "order_id": rp_order_id,
                "amount": init_res["amount_paise"],
                "currency": "INR",
                "status": "captured",
                "method": "upi",
            }
            sig = hmac.new(TEST_KEY_SECRET.encode(), f"{rp_order_id}|{rp_pay_id}".encode(), hashlib.sha256).hexdigest()
            ver = client.post(
                "/api/v1/payments/verify",
                headers=b_hdrs,
                json={
                    "razorpay_order_id": rp_order_id,
                    "razorpay_payment_id": rp_pay_id,
                    "razorpay_signature": sig,
                },
            )
            assert ver.status_code == 200

        # Add 2 partial PaymentRefund rows on the first payment to trigger collection multiplication
        p0_uuid = uuid.UUID(payment_ids[0])
        p0_row = db_session.get(Payment, p0_uuid)
        assert p0_row is not None
        db_session.add_all(
            [
                PaymentRefund(
                    refund_reference="REF-PAGE-01",
                    payment_id=p0_row.id,
                    order_id=p0_row.order_id,
                    initiated_by_id=uuid.UUID(buyer["user"]["id"]),
                    gateway_refund_id="rfnd_page_01",
                    amount=Decimal("500.00"),
                    amount_paise=50000,
                    currency="INR",
                    reason="Partial quality adjustment 1",
                    status="processed",
                ),
                PaymentRefund(
                    refund_reference="REF-PAGE-02",
                    payment_id=p0_row.id,
                    order_id=p0_row.order_id,
                    initiated_by_id=uuid.UUID(buyer["user"]["id"]),
                    gateway_refund_id="rfnd_page_02",
                    amount=Decimal("700.00"),
                    amount_paise=70000,
                    currency="INR",
                    reason="Partial quality adjustment 2",
                    status="processed",
                ),
            ]
        )
        p0_row.refunded_amount = Decimal("1200.00")
        p0_row.refunded_amount_paise = 120000
        db_session.commit()

        for endpoint, hdrs in (("/api/v1/payments/my", b_hdrs), ("/api/v1/farmer/payments", f_hdrs)):
            p1 = client.get(f"{endpoint}?page=1&page_size=2", headers=hdrs).json()
            p2 = client.get(f"{endpoint}?page=2&page_size=2", headers=hdrs).json()
            p3 = client.get(f"{endpoint}?page=3&page_size=2", headers=hdrs).json()
            assert p1["total"] == 3 and p1["total_pages"] == 2 and len(p1["items"]) == 2
            assert p2["total"] == 3 and p2["total_pages"] == 2 and len(p2["items"]) == 1
            assert p3["total"] == 3 and p3["items"] == []
            ids_p1 = [i["id"] for i in p1["items"]]
            ids_p2 = [i["id"] for i in p2["items"]]
            assert set(ids_p1).isdisjoint(set(ids_p2))
            assert set(ids_p1) | set(ids_p2) == set(payment_ids)
            refunded_item = next(i for i in p1["items"] + p2["items"] if i["id"] == payment_ids[0])
            assert Decimal(refunded_item["refunded_amount"]) == Decimal("1200.00")


def test_dummy_test_mode_payment_flow_idempotency_and_authorization(
    client: TestClient, monkeypatch
):
    _farmer, buyer, order = _setup_placed_order(client, "9855550081", "9855550082")
    other_buyer = _register(client, "9855550083", role="buyer")
    b_hdrs = {"Authorization": f"Bearer {buyer['access_token']}"}
    other_hdrs = {"Authorization": f"Bearer {other_buyer['access_token']}"}

    # Unauthorized buyer cannot initiate test payment (403)
    r_unauth = client.post(
        f"/api/v1/payments/orders/{order['id']}/test-initiate",
        headers=other_hdrs,
    )
    assert r_unauth.status_code == 403

    # Initiate test-mode checkout without Razorpay keys
    r_init1 = client.post(
        f"/api/v1/payments/orders/{order['id']}/test-initiate",
        headers={**b_hdrs, "Idempotency-Key": "test-idem-001"},
    )
    assert r_init1.status_code == 200, r_init1.text
    init1 = r_init1.json()
    assert init1["mode"] == "test"
    assert init1["gateway_key_id"] == "demo_test_key"
    assert init1["gateway_order_id"].startswith("demo_order_")
    assert Decimal(str(init1["amount"])) == Decimal(str(order["total_amount"]))

    # Unauthorized buyer cannot complete another buyer's test payment (403)
    r_unauth_comp = client.post(
        "/api/v1/payments/test-complete",
        headers=other_hdrs,
        json={
            "gateway_order_id": init1["gateway_order_id"],
            "outcome": "success",
            "payment_method": "upi",
        },
    )
    assert r_unauth_comp.status_code == 403

    # Simulate failed payment -> marks attempt failed without corrupting order status
    r_fail = client.post(
        "/api/v1/payments/test-complete",
        headers=b_hdrs,
        json={
            "gateway_order_id": init1["gateway_order_id"],
            "outcome": "failed",
            "payment_method": "card",
        },
    )
    assert r_fail.status_code == 200, r_fail.text
    assert r_fail.json()["status"] == "failed"
    assert r_fail.json()["failure_code"] == "DEMO_PAYMENT_FAILED"

    order_after_fail = client.get(f"/api/v1/orders/{order['id']}", headers=b_hdrs).json()
    assert order_after_fail["payment_status"] == "failed"
    assert order_after_fail["status"] == order["status"]

    # Retry initiation creates a new test attempt cleanly
    r_init2 = client.post(
        f"/api/v1/payments/orders/{order['id']}/test-initiate",
        headers=b_hdrs,
    )
    assert r_init2.status_code == 200, r_init2.text
    init2 = r_init2.json()
    assert init2["gateway_order_id"] != init1["gateway_order_id"]

    # Simulate successful payment -> generates DEMO_PAY_... ref and marks order paid
    r_ok = client.post(
        "/api/v1/payments/test-complete",
        headers=b_hdrs,
        json={
            "gateway_order_id": init2["gateway_order_id"],
            "outcome": "success",
            "payment_method": "upi",
        },
    )
    assert r_ok.status_code == 200, r_ok.text
    ok_body = r_ok.json()
    assert ok_body["status"] == "captured"
    assert ok_body["is_primary_capture"] is True
    assert ok_body["gateway_payment_id"].startswith("DEMO_PAY_")
    assert ok_body["payment_method"] == "demo_upi"

    # Idempotent repeat success returns same captured payment without error
    r_ok_repeat = client.post(
        "/api/v1/payments/test-complete",
        headers=b_hdrs,
        json={
            "gateway_order_id": init2["gateway_order_id"],
            "outcome": "success",
            "payment_method": "upi",
        },
    )
    assert r_ok_repeat.status_code == 200
    assert r_ok_repeat.json()["gateway_payment_id"] == ok_body["gateway_payment_id"]

    # Subsequent initiate on already-paid order returns 409 ORDER_ALREADY_PAID
    r_dup_init = client.post(
        f"/api/v1/payments/orders/{order['id']}/test-initiate",
        headers=b_hdrs,
    )
    assert r_dup_init.status_code == 409
    assert r_dup_init.json()["code"] == "ORDER_ALREADY_PAID"

    # Live mode strictly blocks test-mode endpoints (403 TEST_PAYMENT_DISABLED)
    monkeypatch.setattr(settings, "PAYMENT_ALLOW_LIVE", True)
    r_live = client.post(
        f"/api/v1/payments/orders/{order['id']}/test-initiate",
        headers=b_hdrs,
    )
    assert r_live.status_code == 403
    assert r_live.json()["code"] == "TEST_PAYMENT_DISABLED"
