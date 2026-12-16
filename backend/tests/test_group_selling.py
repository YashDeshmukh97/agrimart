from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.crop import CropListing
from app.models.order import Order
from app.models.payment import Payment, PaymentRefund
from app.models.pool import GroupOrderAllocation, GroupPool, GroupPoolMember
from app.models.system import AdminAuditLog
from app.models.user import User
from app.schemas.auth import LoginRequest, RegisterRequest
from app.schemas.crop import CropCreateRequest
from app.schemas.pool import (
    AllocationSettleRequest,
    PoolAcceptBidRequest,
    PoolCreateRequest,
    PoolJoinRequest,
    PoolPlaceBidRequest,
)
from app.services import ai_service, audit_service, auth_service, crop_service, pool_service


def _future_dt(days: int = 10) -> datetime:
    return datetime.now(timezone.utc) + timedelta(days=days)


def _register_user(
    db: Session,
    *,
    full_name: str,
    phone: str,
    role: str,
    state: str = "Maharashtra",
    district: str = "Nashik",
) -> tuple[User, str]:
    res = auth_service.register_user(
        db,
        RegisterRequest(
            full_name=full_name,
            phone=phone,
            password="StrongPassword@123",
            role=role,  # type: ignore[arg-type]
            state=state,
            district=district,
            village_or_city=f"{district} Taluka",
        ),
    )
    user = db.get(User, res.user.id)
    assert user is not None
    return user, res.access_token


def _make_admin(db: Session, phone: str = "9899000001") -> tuple[User, str]:
    user, _ = _register_user(
        db,
        full_name="Platform Admin",
        phone=phone,
        role="farmer",
        state="Maharashtra",
        district="Pune",
    )
    user.role = "admin"
    user.verification_status = "verified"
    db.add(user)
    db.commit()
    login = auth_service.login_user(
        db, LoginRequest(identifier=phone, password="StrongPassword@123")
    )
    return user, login.access_token


def _create_listing(
    db: Session,
    farmer: User,
    *,
    crop_name: str = "Onion",
    variety: str | None = "Red Nasik",
    quantity: Decimal = Decimal("40.000"),
    unit: str = "quintal",
    quality_grade: str = "A",
    price: Decimal = Decimal("2200.00"),
    status_val: str = "active",
    moderation_status: str = "clear",
) -> CropListing:
    crop = crop_service.create_crop_listing(
        db,
        farmer=farmer,
        payload=CropCreateRequest(
            crop_name=crop_name,
            category="Vegetables",
            variety=variety,
            quantity=quantity,
            unit=unit,  # type: ignore[arg-type]
            min_price_per_unit=price,
            quality_grade=quality_grade,  # type: ignore[arg-type]
            harvest_date=date.today(),
            state=farmer.state,
            district=farmer.district,
            status=status_val,  # type: ignore[arg-type]
        ),
    )
    listing = db.get(CropListing, crop.id)
    assert listing is not None
    if moderation_status != "clear":
        listing.moderation_status = moderation_status
        db.add(listing)
        db.commit()
        db.refresh(listing)
    return listing


def test_pro_rata_allocation_exact_rounding_and_caps():
    t0 = datetime(2026, 12, 1, 8, 0, tzinfo=timezone.utc)
    m1 = SimpleNamespace(
        id=uuid4(),
        contributed_quantity=Decimal("10.123"),
        allocated_quantity=Decimal("0.000"),
        status="confirmed",
        joined_at=t0,
    )
    m2 = SimpleNamespace(
        id=uuid4(),
        contributed_quantity=Decimal("20.234"),
        allocated_quantity=Decimal("0.000"),
        status="confirmed",
        joined_at=t0 + timedelta(minutes=1),
    )
    m3 = SimpleNamespace(
        id=uuid4(),
        contributed_quantity=Decimal("30.343"),
        allocated_quantity=Decimal("0.000"),
        status="confirmed",
        joined_at=t0 + timedelta(minutes=2),
    )

    shares = pool_service.compute_pro_rata_allocations(
        [m1, m2, m3],  # type: ignore[list-item]
        quantity_to_allocate=Decimal("45.777"),
        agreed_price_per_unit=Decimal("3333.33"),
    )

    assert len(shares) == 3
    total_qty = sum((s.allocated_quantity for s in shares), Decimal("0.000"))
    total_amt = sum((s.allocated_amount for s in shares), Decimal("0.00"))
    expected_amt = (Decimal("45.777") * Decimal("3333.33")).quantize(Decimal("0.01"))

    assert total_qty == Decimal("45.777")
    assert total_amt == expected_amt
    for s in shares:
        assert Decimal("0.000") < s.allocated_quantity <= (s.member.contributed_quantity - s.member.allocated_quantity)
        assert s.allocated_amount > Decimal("0.00")

    # Deterministic re-computation yields identical values
    shares_again = pool_service.compute_pro_rata_allocations(
        [m3, m1, m2],  # shuffled input order # type: ignore[list-item]
        quantity_to_allocate=Decimal("45.777"),
        agreed_price_per_unit=Decimal("3333.33"),
    )
    assert [s.allocated_quantity for s in shares] == [s.allocated_quantity for s in shares_again]
    assert [s.allocated_amount for s in shares] == [s.allocated_amount for s in shares_again]


def test_pool_lifecycle_join_withdraw_and_stock_sync(client: TestClient, db_session: Session):
    f1, f1_tok = _register_user(db_session, full_name="Farmer One", phone="9811000001", role="farmer", district="Nashik")
    f2, f2_tok = _register_user(db_session, full_name="Farmer Two", phone="9811000002", role="farmer", district="Pune")

    c1 = _create_listing(db_session, f1, crop_name="Onion", quantity=Decimal("30.000"))
    c2_good = _create_listing(db_session, f2, crop_name="Onion", quantity=Decimal("80.000"))
    c2_flagged = _create_listing(db_session, f2, crop_name="Onion", quantity=Decimal("25.000"), moderation_status="flagged")
    c2_wrong_crop = _create_listing(db_session, f2, crop_name="Tomato", quantity=Decimal("25.000"))

    # Create draft pool first
    res = client.post(
        "/api/v1/pools",
        headers={"Authorization": f"Bearer {f1_tok}"},
        json={
            "title": "Nashik Red Onion Collective",
            "crop_name": "Onion",
            "category": "Vegetables",
            "variety": "Red Nasik",
            "quality_grade": "A",
            "target_quantity": "100.000",
            "unit": "quintal",
            "target_price_per_unit": "2400.00",
            "state": "Maharashtra",
            "district": "Nashik",
            "deadline_at": _future_dt(14).isoformat(),
            "initial_status": "draft",
        },
    )
    assert res.status_code == 201, res.text
    pool_id = res.json()["id"]
    assert res.json()["status"] == "draft"

    # Draft pool is hidden from public catalog
    pub_list = client.get("/api/v1/pools")
    assert pub_list.status_code == 200
    assert pub_list.json()["total"] == 0

    # Cannot join draft pool
    bad_join = client.post(
        f"/api/v1/pools/{pool_id}/join",
        headers={"Authorization": f"Bearer {f1_tok}"},
        json={"listing_id": str(c1.id), "contributed_quantity": "30.000"},
    )
    assert bad_join.status_code == 409

    # Publish pool
    pub_res = client.post(
        f"/api/v1/pools/{pool_id}/open",
        headers={"Authorization": f"Bearer {f1_tok}"},
    )
    assert pub_res.status_code == 200
    assert pub_res.json()["status"] == "open"

    # Farmer 1 joins with full 30 -> listing depletes to 0 and becomes 'in_pool'
    j1 = client.post(
        f"/api/v1/pools/{pool_id}/join",
        headers={"Authorization": f"Bearer {f1_tok}"},
        json={"listing_id": str(c1.id), "contributed_quantity": "30.000"},
    )
    assert j1.status_code == 200, j1.text
    assert Decimal(j1.json()["current_quantity"]) == Decimal("30.000")
    db_session.expire_all()
    c1_db = db_session.get(CropListing, c1.id)
    assert c1_db is not None and c1_db.quantity == Decimal("0.000") and c1_db.status == "in_pool"

    # Reject flagged listing & mismatched crop
    assert (
        client.post(
            f"/api/v1/pools/{pool_id}/join",
            headers={"Authorization": f"Bearer {f2_tok}"},
            json={"listing_id": str(c2_flagged.id), "contributed_quantity": "10.000"},
        ).status_code
        == 409
    )
    assert (
        client.post(
            f"/api/v1/pools/{pool_id}/join",
            headers={"Authorization": f"Bearer {f2_tok}"},
            json={"listing_id": str(c2_wrong_crop.id), "contributed_quantity": "10.000"},
        ).status_code
        == 409
    )
    # Reject capacity overflow (remaining = 70, requesting 75)
    assert (
        client.post(
            f"/api/v1/pools/{pool_id}/join",
            headers={"Authorization": f"Bearer {f2_tok}"},
            json={"listing_id": str(c2_good.id), "contributed_quantity": "75.000"},
        ).status_code
        == 409
    )

    # Farmer 2 contributes exact remaining 70 -> pool transitions to target_reached
    j2 = client.post(
        f"/api/v1/pools/{pool_id}/join",
        headers={"Authorization": f"Bearer {f2_tok}"},
        json={"listing_id": str(c2_good.id), "contributed_quantity": "70.000"},
    )
    assert j2.status_code == 200, j2.text
    assert j2.json()["status"] == "target_reached"
    assert Decimal(j2.json()["current_quantity"]) == Decimal("100.000")

    # Duplicate active membership blocked
    assert (
        client.post(
            f"/api/v1/pools/{pool_id}/join",
            headers={"Authorization": f"Bearer {f1_tok}"},
            json={"listing_id": str(c1.id), "contributed_quantity": "1.000"},
        ).status_code
        == 409
    )

    # Farmer 2 withdraws before lock -> stock restored, pool returns to 'open'
    w2 = client.post(
        f"/api/v1/pools/{pool_id}/withdraw",
        headers={"Authorization": f"Bearer {f2_tok}"},
        json={"reason": "Sold half offline"},
    )
    assert w2.status_code == 200, w2.text
    assert w2.json()["status"] == "open"
    assert Decimal(w2.json()["current_quantity"]) == Decimal("30.000")
    db_session.expire_all()
    c2_db = db_session.get(CropListing, c2_good.id)
    assert c2_db is not None and c2_db.quantity == Decimal("80.000") and c2_db.status == "active"

    # Re-join works cleanly without hitting unique constraint collision on withdrawn row
    j2_again = client.post(
        f"/api/v1/pools/{pool_id}/join",
        headers={"Authorization": f"Bearer {f2_tok}"},
        json={"listing_id": str(c2_good.id), "contributed_quantity": "70.000"},
    )
    assert j2_again.status_code == 200
    assert j2_again.json()["status"] == "target_reached"

    # Creator locks pool -> withdrawals are now blocked
    lock_res = client.post(
        f"/api/v1/pools/{pool_id}/lock",
        headers={"Authorization": f"Bearer {f1_tok}"},
    )
    assert lock_res.status_code == 200
    assert lock_res.json()["status"] == "locked"
    assert (
        client.post(
            f"/api/v1/pools/{pool_id}/withdraw",
            headers={"Authorization": f"Bearer {f2_tok}"},
        ).status_code
        == 409
    )

    # Cancel locked pool before bids -> both members' crops restored cleanly
    cancel_res = client.post(
        f"/api/v1/pools/{pool_id}/cancel",
        headers={"Authorization": f"Bearer {f1_tok}"},
        json={"reason": "Seasonal reschedule"},
    )
    assert cancel_res.status_code == 200
    assert cancel_res.json()["status"] == "cancelled"
    assert Decimal(cancel_res.json()["current_quantity"]) == Decimal("0.000")
    db_session.expire_all()
    c1_restored = db_session.get(CropListing, c1.id)
    c2_restored = db_session.get(CropListing, c2_good.id)
    assert c1_restored is not None and c1_restored.quantity == Decimal("30.000") and c1_restored.status == "active"
    assert c2_restored is not None and c2_restored.quantity == Decimal("80.000") and c2_restored.status == "active"


def test_collective_bidding_order_payment_logistics_and_manual_settlement(
    client: TestClient, db_session: Session
):
    f1, f1_tok = _register_user(db_session, full_name="Farmer A", phone="9822000001", role="farmer", district="Nashik")
    f2, f2_tok = _register_user(db_session, full_name="Farmer B", phone="9822000002", role="farmer", district="Satara")
    f3, f3_tok = _register_user(db_session, full_name="Farmer C", phone="9822000003", role="farmer", district="Nashik")
    f_other, f_other_tok = _register_user(db_session, full_name="Outsider Farmer", phone="9822000004", role="farmer", district="Nagpur")
    buyer, buyer_tok = _register_user(db_session, full_name="Bulk Buyer Corp", phone="9822000005", role="buyer", district="Mumbai")
    buyer2, buyer2_tok = _register_user(db_session, full_name="Second Buyer", phone="9822000006", role="buyer", district="Thane")
    admin, admin_tok = _make_admin(db_session, phone="9822000009")

    l1 = _create_listing(db_session, f1, quantity=Decimal("30.000"))
    l2 = _create_listing(db_session, f2, quantity=Decimal("40.000"))
    l3 = _create_listing(db_session, f3, quantity=Decimal("30.000"))

    # Create pool + open bidding after 30 + 40 + 30 = 100
    p_res = client.post(
        "/api/v1/pools",
        headers={"Authorization": f"Bearer {f1_tok}"},
        json={
            "title": "100Q Collective Onion Lot",
            "crop_name": "Onion",
            "category": "Vegetables",
            "variety": "Red Nasik",
            "quality_grade": "A",
            "target_quantity": "100.000",
            "unit": "quintal",
            "target_price_per_unit": "2300.00",
            "state": "Maharashtra",
            "district": "Nashik",
            "deadline_at": _future_dt(10).isoformat(),
            "initial_status": "open",
        },
    )
    assert p_res.status_code == 201
    pool_id = p_res.json()["id"]

    assert client.post(f"/api/v1/pools/{pool_id}/join", headers={"Authorization": f"Bearer {f1_tok}"}, json={"listing_id": str(l1.id), "contributed_quantity": "30.000"}).status_code == 200
    assert client.post(f"/api/v1/pools/{pool_id}/join", headers={"Authorization": f"Bearer {f2_tok}"}, json={"listing_id": str(l2.id), "contributed_quantity": "40.000"}).status_code == 200
    assert client.post(f"/api/v1/pools/{pool_id}/join", headers={"Authorization": f"Bearer {f3_tok}"}, json={"listing_id": str(l3.id), "contributed_quantity": "30.000"}).status_code == 200

    # Non-creator cannot open bidding
    assert client.post(f"/api/v1/pools/{pool_id}/open-bidding", headers={"Authorization": f"Bearer {f2_tok}"}).status_code == 403
    assert client.post(f"/api/v1/pools/{pool_id}/open-bidding", headers={"Authorization": f"Bearer {f1_tok}"}).status_code == 200

    # Buyers place bids
    b1 = client.post(
        f"/api/v1/pools/{pool_id}/bids",
        headers={"Authorization": f"Bearer {buyer_tok}"},
        json={"offered_price_per_unit": "2350.00", "quantity_requested": "100.000", "message": "Ready for dispatch"},
    )
    assert b1.status_code == 201, b1.text
    bid1_id = b1.json()["bids"][0]["id"]

    b2 = client.post(
        f"/api/v1/pools/{pool_id}/bids",
        headers={"Authorization": f"Bearer {buyer2_tok}"},
        json={"offered_price_per_unit": "2100.00", "quantity_requested": "100.000"},
    )
    assert b2.status_code == 201

    # Buyer 2 sees only their own bid, not Buyer 1's bid; Outsider farmer sees 0 bids
    buyer2_detail = client.get(f"/api/v1/pools/{pool_id}", headers={"Authorization": f"Bearer {buyer2_tok}"}).json()
    assert len(buyer2_detail["bids"]) == 1 and buyer2_detail["bids"][0]["is_own_bid"] is True
    outsider_detail = client.get(f"/api/v1/pools/{pool_id}", headers={"Authorization": f"Bearer {f_other_tok}"}).json()
    assert outsider_detail["bids"] == []

    # Non-creator cannot accept bid
    assert client.post(f"/api/v1/pools/{pool_id}/bids/{bid1_id}/accept", headers={"Authorization": f"Bearer {f2_tok}"}).status_code == 403

    # Creator accepts Buyer 1 bid -> creates collective Order & 3 pro-rata GroupOrderAllocation rows
    acc = client.post(
        f"/api/v1/pools/{pool_id}/bids/{bid1_id}/accept",
        headers={"Authorization": f"Bearer {f1_tok}"},
        json={"delivery_address": "APMC Vashi Sector 19", "delivery_district": "Mumbai", "delivery_state": "Maharashtra"},
    )
    assert acc.status_code == 200, acc.text
    acc_json = acc.json()
    assert acc_json["status"] == "order_created"
    assert len(acc_json["orders"]) == 1
    order_id = acc_json["orders"][0]["id"]
    assert Decimal(acc_json["orders"][0]["total_amount"]) == Decimal("235000.00")

    # Idempotent retry returns the same order without creating duplicate allocations
    acc_retry = client.post(
        f"/api/v1/pools/{pool_id}/bids/{bid1_id}/accept",
        headers={"Authorization": f"Bearer {f1_tok}"},
    )
    assert acc_retry.status_code == 200
    assert len(acc_retry.json()["orders"]) == 1

    # Check privacy isolation & exact pro-rata shares
    f2_orders = client.get("/api/v1/farmer/orders", headers={"Authorization": f"Bearer {f2_tok}"}).json()
    assert f2_orders["total"] == 1
    my_order = f2_orders["items"][0]
    assert my_order["is_group_order"] is True
    assert my_order["my_allocation"] is not None
    assert Decimal(my_order["my_allocation"]["allocated_quantity"]) == Decimal("40.000")
    assert Decimal(my_order["my_allocation"]["allocated_amount"]) == Decimal("94000.00")
    assert my_order["my_allocation"]["payout_status"] == "pending_settlement"

    # Farmer detail view on pool exposes only that farmer's allocation; Buyer sees zero allocations
    f2_pool_detail = client.get(f"/api/v1/pools/{pool_id}", headers={"Authorization": f"Bearer {f2_tok}"}).json()
    assert len(f2_pool_detail["allocations"]) == 1
    assert f2_pool_detail["allocations"][0]["farmer_id"] == str(f2.id)
    buyer_pool_detail = client.get(f"/api/v1/pools/{pool_id}", headers={"Authorization": f"Bearer {buyer_tok}"}).json()
    assert buyer_pool_detail["allocations"] == []

    # Multi-origin logistics works cleanly on collective order (no PICKUP_LOCATION_UNAVAILABLE!)
    del_res = client.post(
        f"/api/v1/orders/{order_id}/delivery",
        headers={"Authorization": f"Bearer {buyer_tok}"},
        json={"delivery_method": "buyer_pickup", "delivery_instructions": "Coordinate Nasik + Satara pickup"},
    )
    assert del_res.status_code == 201, del_res.text
    snap = del_res.json()["pickup_address_snapshot"]
    assert snap["is_multi_origin"] is True
    assert "Nashik, Maharashtra" in snap["origin_districts"]
    assert "Satara, Maharashtra" in snap["origin_districts"]

    # Admin cannot settle before buyer payment is captured
    admin_allocs_before = client.get(
        "/api/v1/admin/pools/allocations",
        headers={"Authorization": f"Bearer {admin_tok}"},
    ).json()
    assert admin_allocs_before["total"] == 3
    alloc_id_0 = admin_allocs_before["items"][0]["id"]
    settle_blocked = client.post(
        f"/api/v1/admin/pools/allocations/{alloc_id_0}/settle",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={"settlement_reference": "UTR-PREMATURE-01"},
    )
    assert settle_blocked.status_code == 409

    # Buyer initiates and verifies test payment -> allocations become ready_for_manual_payout
    from app.services.payment_providers import get_payment_provider
    from app.services.payment_providers.base import (
        GatewayOrderResult,
        GatewayPaymentResult,
        GatewayRefundResult,
        PaymentProvider,
    )

    class _FakeTestGateway(PaymentProvider):
        provider_name = "razorpay"

        def require_configured(self) -> None:
            return None

        def require_webhook_secret(self) -> None:
            return None

        def get_public_key_id(self) -> str:
            return "rzp_test_d3_mock"

        def create_order(self, *, amount_paise: int, currency: str, receipt: str, notes=None) -> GatewayOrderResult:
            return GatewayOrderResult(
                provider="razorpay",
                gateway_order_id="order_d3_test_001",
                amount_paise=amount_paise,
                currency=currency,
                status="created",
                sanitized_payload={"receipt": receipt},
            )

        def fetch_payment(self, gateway_payment_id: str) -> GatewayPaymentResult:
            return GatewayPaymentResult(
                provider="razorpay",
                gateway_payment_id=gateway_payment_id,
                gateway_order_id="order_d3_test_001",
                amount_paise=23500000,
                currency="INR",
                status="captured",
                payment_method="upi",
                error_code=None,
                error_description=None,
                sanitized_payload={"method": "upi"},
            )

        def verify_payment_signature(self, *, gateway_order_id: str, gateway_payment_id: str, signature: str) -> bool:
            return signature == "valid_d3_test_signature_0123456789"

        def verify_webhook_signature(self, *, raw_body: bytes, signature: str) -> bool:
            return True

        def create_refund(self, *, gateway_payment_id: str, amount_paise: int, receipt: str, notes=None) -> GatewayRefundResult:
            return GatewayRefundResult(
                provider="razorpay",
                gateway_refund_id="rfnd_d3_test",
                gateway_payment_id=gateway_payment_id,
                amount_paise=amount_paise,
                currency="INR",
                status="processed",
                sanitized_payload={},
            )

        def fetch_refund(self, *, gateway_payment_id: str, gateway_refund_id: str) -> GatewayRefundResult:
            return GatewayRefundResult(
                provider="razorpay",
                gateway_refund_id=gateway_refund_id,
                gateway_payment_id=gateway_payment_id,
                amount_paise=23500000,
                currency="INR",
                status="processed",
                sanitized_payload={},
            )

    client.app.dependency_overrides[get_payment_provider] = lambda: _FakeTestGateway()  # type: ignore[attr-defined]
    try:
        pay_init = client.post(
            f"/api/v1/payments/orders/{order_id}/initiate",
            headers={"Authorization": f"Bearer {buyer_tok}"},
            json={},
        )
        assert pay_init.status_code in (200, 201), pay_init.text
        pay_data = pay_init.json()

        verify_res = client.post(
            "/api/v1/payments/verify",
            headers={"Authorization": f"Bearer {buyer_tok}"},
            json={
                "razorpay_order_id": pay_data["gateway_order_id"],
                "razorpay_payment_id": "pay_d3_test_12345",
                "razorpay_signature": "valid_d3_test_signature_0123456789",
            },
        )
        assert verify_res.status_code == 200, verify_res.text
    finally:
        client.app.dependency_overrides.pop(get_payment_provider, None)  # type: ignore[attr-defined]

    # Participating farmer sees payment with their pro-rata share
    f2_payments = client.get("/api/v1/farmer/payments", headers={"Authorization": f"Bearer {f2_tok}"}).json()
    assert f2_payments["total"] == 1
    assert Decimal(f2_payments["items"][0]["farmer_allocated_amount"]) == Decimal("94000.00")
    assert f2_payments["items"][0]["farmer_payout_status"] == "ready_for_manual_payout"

    # Admin records manual settlement verification
    settle_ok = client.post(
        f"/api/v1/admin/pools/allocations/{alloc_id_0}/settle",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={"settlement_reference": "UTR-20261210-001", "settlement_note": "NEFT verified"},
    )
    assert settle_ok.status_code == 200, settle_ok.text
    assert settle_ok.json()["payout_status"] == "settled_manually"
    assert settle_ok.json()["settlement_reference"] == "UTR-20261210-001"

    # Duplicate manual settle blocked
    assert (
        client.post(
            f"/api/v1/admin/pools/allocations/{alloc_id_0}/settle",
            headers={"Authorization": f"Bearer {admin_tok}"},
            json={"settlement_reference": "UTR-20261210-DUP"},
        ).status_code
        == 409
    )


def test_admin_pool_moderation_excludes_public_discovery_and_ai(
    client: TestClient, db_session: Session
):
    f1, f1_tok = _register_user(db_session, full_name="Mod Pool Farmer", phone="9833000001", role="farmer", district="Pune")
    buyer, buyer_tok = _register_user(db_session, full_name="Mod Pool Buyer", phone="9833000002", role="buyer", district="Pune")
    _, admin_tok = _make_admin(db_session, phone="9833000009")

    listing = _create_listing(db_session, f1, crop_name="Tomato", quantity=Decimal("50.000"))
    p_res = client.post(
        "/api/v1/pools",
        headers={"Authorization": f"Bearer {f1_tok}"},
        json={
            "title": "Pune Tomato Pool",
            "crop_name": "Tomato",
            "category": "Vegetables",
            "quality_grade": "A",
            "target_quantity": "50.000",
            "unit": "quintal",
            "target_price_per_unit": "1800.00",
            "state": "Maharashtra",
            "district": "Pune",
            "deadline_at": _future_dt(7).isoformat(),
            "initial_status": "open",
            "initial_listing_id": str(listing.id),
            "initial_contribution_quantity": "50.000",
        },
    )
    assert p_res.status_code == 201
    pool_id = p_res.json()["id"]

    # Non-admin cannot access admin pools endpoint
    assert client.get("/api/v1/admin/pools", headers={"Authorization": f"Bearer {buyer_tok}"}).status_code == 403

    # Flagged pool requires moderation reason
    assert (
        client.post(
            f"/api/v1/admin/pools/{pool_id}/moderate",
            headers={"Authorization": f"Bearer {admin_tok}"},
            json={"moderation_status": "flagged"},
        ).status_code
        == 422
    )

    mod_res = client.post(
        f"/api/v1/admin/pools/{pool_id}/moderate",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={"moderation_status": "flagged", "moderation_reason": "Duplicate quality claim check"},
    )
    assert mod_res.status_code == 200
    assert mod_res.json()["moderation_status"] == "flagged"

    # Public & buyer discovery exclude flagged pool
    assert client.get("/api/v1/pools").json()["total"] == 0
    assert client.get(f"/api/v1/pools/{pool_id}", headers={"Authorization": f"Bearer {buyer_tok}"}).status_code == 404

    # AI group pool query excludes flagged pool
    ai_res, _, _ = ai_service._exec_query_group_pools(db_session, f1, {})
    assert ai_res["count"] == 0

    # Buyer cannot bid on moderated pool
    assert (
        client.post(
            f"/api/v1/pools/{pool_id}/bids",
            headers={"Authorization": f"Bearer {buyer_tok}"},
            json={"offered_price_per_unit": "1850.00", "quantity_requested": "50.000"},
        ).status_code
        == 409
    )

    # Admin clears pool -> visible again, audit log exists
    assert (
        client.post(
            f"/api/v1/admin/pools/{pool_id}/moderate",
            headers={"Authorization": f"Bearer {admin_tok}"},
            json={"moderation_status": "clear", "moderation_reason": "Verified lot quality"},
        ).status_code
        == 200
    )
    assert client.get("/api/v1/pools").json()["total"] == 1
    audits = db_session.scalars(select(AdminAuditLog).where(AdminAuditLog.target_type == "group_pool")).all()
    assert len(audits) == 2


def test_collective_order_cancellation_releases_allocations(
    client: TestClient, db_session: Session
):
    f1, f1_tok = _register_user(db_session, full_name="Cancel Pool F1", phone="9844000001", role="farmer", district="Nashik")
    f2, f2_tok = _register_user(db_session, full_name="Cancel Pool F2", phone="9844000002", role="farmer", district="Pune")
    buyer, buyer_tok = _register_user(db_session, full_name="Cancel Pool Buyer", phone="9844000003", role="buyer", district="Mumbai")

    l1 = _create_listing(db_session, f1, crop_name="Wheat", quantity=Decimal("30.000"), unit="quintal", price=Decimal("2500.00"))
    l2 = _create_listing(db_session, f2, crop_name="Wheat", quantity=Decimal("30.000"), unit="quintal", price=Decimal("2500.00"))

    p_res = client.post(
        "/api/v1/pools",
        headers={"Authorization": f"Bearer {f1_tok}"},
        json={
            "title": "Cancel Release Wheat Pool",
            "crop_name": "Wheat",
            "category": "Grains",
            "quality_grade": "A",
            "target_quantity": "60.000",
            "unit": "quintal",
            "target_price_per_unit": "2600.00",
            "state": "Maharashtra",
            "district": "Nashik",
            "deadline_at": _future_dt(8).isoformat(),
            "initial_status": "open",
            "initial_listing_id": str(l1.id),
            "initial_contribution_quantity": "30.000",
        },
    )
    assert p_res.status_code == 201
    pool_id = p_res.json()["id"]
    assert client.post(f"/api/v1/pools/{pool_id}/join", headers={"Authorization": f"Bearer {f2_tok}"}, json={"listing_id": str(l2.id), "contributed_quantity": "30.000"}).status_code == 200
    assert client.post(f"/api/v1/pools/{pool_id}/open-bidding", headers={"Authorization": f"Bearer {f1_tok}"}).status_code == 200

    b_res = client.post(
        f"/api/v1/pools/{pool_id}/bids",
        headers={"Authorization": f"Bearer {buyer_tok}"},
        json={"offered_price_per_unit": "2650.00", "quantity_requested": "60.000"},
    )
    assert b_res.status_code == 201
    bid_id = b_res.json()["bids"][0]["id"]
    acc = client.post(f"/api/v1/pools/{pool_id}/bids/{bid_id}/accept", headers={"Authorization": f"Bearer {f1_tok}"})
    assert acc.status_code == 200
    order_id = acc.json()["orders"][0]["id"]

    # Buyer cancels unpaid collective order -> allocations cancelled & pool reverted to locked
    cancel_res = client.post(
        f"/api/v1/orders/{order_id}/cancel",
        headers={"Authorization": f"Bearer {buyer_tok}"},
        json={"reason": "Logistics mismatch"},
    )
    assert cancel_res.status_code == 200, cancel_res.text
    assert cancel_res.json()["status"] == "cancelled"

    pool_after = client.get(f"/api/v1/pools/{pool_id}", headers={"Authorization": f"Bearer {f1_tok}"}).json()
    assert pool_after["status"] == "locked"
    assert Decimal(pool_after["allocated_quantity"]) == Decimal("0.000")
    assert Decimal(pool_after["available_for_order"]) == Decimal("60.000")
    assert pool_after["allocations"][0]["payout_status"] == "cancelled"


def test_phase_a2_pool_pagination_with_multiple_members_and_bids(
    client: TestClient, db_session: Session
):
    f1, f1_tok = _register_user(db_session, full_name="Pool F1", phone="9877776601", role="farmer", district="Ahmednagar")
    f2, f2_tok = _register_user(db_session, full_name="Pool F2", phone="9877776602", role="farmer", district="Ahmednagar")
    buyer, buyer_tok = _register_user(db_session, full_name="Pool Buyer", phone="9877776603", role="buyer", district="Pune")
    buyer2, buyer2_tok = _register_user(db_session, full_name="Pool Buyer 2", phone="9877776604", role="buyer", district="Pune")
    _, admin_tok = _make_admin(db_session, phone="9877776699")
    f1_hdrs = {"Authorization": f"Bearer {f1_tok}"}
    f2_hdrs = {"Authorization": f"Bearer {f2_tok}"}
    b_hdrs = {"Authorization": f"Bearer {buyer_tok}"}
    b2_hdrs = {"Authorization": f"Bearer {buyer2_tok}"}
    a_hdrs = {"Authorization": f"Bearer {admin_tok}"}

    l1 = _create_listing(db_session, f1, crop_name="Soybean", quantity=Decimal("100.000"), unit="quintal", price=Decimal("4400.00"))
    l2 = _create_listing(db_session, f2, crop_name="Soybean", quantity=Decimal("100.000"), unit="quintal", price=Decimal("4400.00"))
    db_session.commit()

    pool_ids: list[str] = []
    for idx in range(3):
        p_res = client.post(
            "/api/v1/pools",
            headers=f1_hdrs,
            json={
                "title": f"Paginated Pool {idx + 1}",
                "crop_name": "Soybean",
                "category": "Oilseeds",
                "quality_grade": "A",
                "unit": "quintal",
                "target_quantity": "80.000",
                "target_price_per_unit": f"{4500 + idx * 50}.00",
                "state": "Maharashtra",
                "district": "Ahmednagar",
                "deadline_at": "2026-12-30T18:00:00Z",
                "initial_status": "open",
                "initial_listing_id": str(l1.id),
                "initial_contribution_quantity": "20.000",
            },
        )
        assert p_res.status_code == 201
        pid = p_res.json()["id"]
        pool_ids.append(pid)
        assert (
            client.post(
                f"/api/v1/pools/{pid}/join",
                headers=f2_hdrs,
                json={"listing_id": str(l2.id), "contributed_quantity": "20.000"},
            ).status_code
            == 200
        )
        assert client.post(f"/api/v1/pools/{pid}/open-bidding", headers=f1_hdrs).status_code == 200
        # Add 2 bids from distinct buyers on the first two pools so child rows multiply heavily
        if idx < 2:
            for hdrs, bid_price in ((b_hdrs, "4550.00"), (b2_hdrs, "4600.00")):
                assert (
                    client.post(
                        f"/api/v1/pools/{pid}/bids",
                        headers=hdrs,
                        json={"offered_price_per_unit": bid_price, "quantity_requested": "40.000"},
                    ).status_code
                    == 201
                )

    for endpoint, hdrs in (
        ("/api/v1/pools", b_hdrs),
        ("/api/v1/pools/my", f1_hdrs),
        ("/api/v1/admin/pools", a_hdrs),
    ):
        p1 = client.get(f"{endpoint}?page=1&page_size=2", headers=hdrs).json()
        p2 = client.get(f"{endpoint}?page=2&page_size=2", headers=hdrs).json()
        p3 = client.get(f"{endpoint}?page=3&page_size=2", headers=hdrs).json()
        assert p1["total"] == 3 and p1["total_pages"] == 2 and len(p1["items"]) == 2
        assert p2["total"] == 3 and p2["total_pages"] == 2 and len(p2["items"]) == 1
        assert p3["total"] == 3 and p3["items"] == []
        ids_p1 = [item["id"] for item in p1["items"]]
        ids_p2 = [item["id"] for item in p2["items"]]
        assert set(ids_p1).isdisjoint(set(ids_p2))
        assert set(ids_p1) | set(ids_p2) == set(pool_ids)
        for item in p1["items"] + p2["items"]:
            assert item["member_count"] == 2
            if item["id"] in pool_ids[:2]:
                assert item["active_bids_count"] == 2


def test_phase_a3_zero_value_allocation_rejected_without_partial_writes(
    client: TestClient, db_session: Session
):
    # 1. Direct unit check: 99.998 + 0.001 + 0.001 at ₹1.00/unit gives 1 paise remainder to largest (0.008),
    # leaving 0.001 shares at ₹0.00 -> must raise ValueError instead of violating ck_goa_amount_positive.
    t0 = datetime.now(timezone.utc)
    m_big = GroupPoolMember(
        id=uuid4(),
        pool_id=uuid4(),
        farmer_id=uuid4(),
        crop_listing_id=uuid4(),
        contributed_quantity=Decimal("99.998"),
        allocated_quantity=Decimal("0.000"),
        share_percentage=Decimal("99.99"),
        status="joined",
        joined_at=t0,
    )
    m_tiny1 = GroupPoolMember(
        id=uuid4(),
        pool_id=m_big.pool_id,
        farmer_id=uuid4(),
        crop_listing_id=uuid4(),
        contributed_quantity=Decimal("0.001"),
        allocated_quantity=Decimal("0.000"),
        share_percentage=Decimal("0.01"),
        status="joined",
        joined_at=t0 + timedelta(seconds=1),
    )
    m_tiny2 = GroupPoolMember(
        id=uuid4(),
        pool_id=m_big.pool_id,
        farmer_id=uuid4(),
        crop_listing_id=uuid4(),
        contributed_quantity=Decimal("0.001"),
        allocated_quantity=Decimal("0.000"),
        share_percentage=Decimal("0.00"),
        status="joined",
        joined_at=t0 + timedelta(seconds=2),
    )
    with pytest.raises(ValueError, match="0.00"):
        pool_service.compute_pro_rata_allocations(
            [m_big, m_tiny1, m_tiny2],
            quantity_to_allocate=Decimal("100.000"),
            agreed_price_per_unit=Decimal("1.00"),
        )

    # 2. API check: rejecting zero-value rounding must leave zero partial Order/Allocation rows
    f1, f1_tok = _register_user(db_session, full_name="Zero F1", phone="9888000001", role="farmer")
    f2, f2_tok = _register_user(db_session, full_name="Zero F2", phone="9888000002", role="farmer")
    f3, f3_tok = _register_user(db_session, full_name="Zero F3", phone="9888000003", role="farmer")
    _, buyer_tok = _register_user(db_session, full_name="Zero Buyer", phone="9888000004", role="buyer")

    l1 = _create_listing(db_session, f1, crop_name="Garlic", quantity=Decimal("100.000"), price=Decimal("1.00"))
    l2 = _create_listing(db_session, f2, crop_name="Garlic", quantity=Decimal("1.000"), price=Decimal("1.00"))
    l3 = _create_listing(db_session, f3, crop_name="Garlic", quantity=Decimal("1.000"), price=Decimal("1.00"))
    db_session.commit()

    p_res = client.post(
        "/api/v1/pools",
        headers={"Authorization": f"Bearer {f1_tok}"},
        json={
            "title": "Tiny Share Pool",
            "crop_name": "Garlic",
            "category": "Spices",
            "quality_grade": "A",
            "unit": "quintal",
            "target_quantity": "100.000",
            "target_price_per_unit": "1.00",
            "state": "Maharashtra",
            "district": "Nashik",
            "deadline_at": _future_dt(5).isoformat(),
            "initial_status": "open",
            "initial_listing_id": str(l1.id),
            "initial_contribution_quantity": "99.998",
        },
    )
    assert p_res.status_code == 201
    pool_id = p_res.json()["id"]
    assert client.post(
        f"/api/v1/pools/{pool_id}/join",
        headers={"Authorization": f"Bearer {f2_tok}"},
        json={"listing_id": str(l2.id), "contributed_quantity": "0.001"},
    ).status_code == 200
    assert client.post(
        f"/api/v1/pools/{pool_id}/join",
        headers={"Authorization": f"Bearer {f3_tok}"},
        json={"listing_id": str(l3.id), "contributed_quantity": "0.001"},
    ).status_code == 200
    assert client.post(f"/api/v1/pools/{pool_id}/open-bidding", headers={"Authorization": f"Bearer {f1_tok}"}).status_code == 200

    b_res = client.post(
        f"/api/v1/pools/{pool_id}/bids",
        headers={"Authorization": f"Bearer {buyer_tok}"},
        json={"offered_price_per_unit": "1.00", "quantity_requested": "100.000"},
    )
    assert b_res.status_code == 201
    bid_id = b_res.json()["bids"][0]["id"]

    acc = client.post(f"/api/v1/pools/{pool_id}/bids/{bid_id}/accept", headers={"Authorization": f"Bearer {f1_tok}"})
    assert acc.status_code == 422
    assert acc.json()["code"] == "ALLOCATION_INVALID_ROUNDING"
    assert db_session.scalars(select(Order)).all() == []
    assert db_session.scalars(select(GroupOrderAllocation)).all() == []
    # Re-fetch via API to confirm pool remains untouched in 'bidding' with 0 allocated
    pool_after = client.get(f"/api/v1/pools/{pool_id}", headers={"Authorization": f"Bearer {f1_tok}"}).json()
    assert pool_after["status"] == "bidding"
    assert Decimal(pool_after["allocated_quantity"]) == Decimal("0.000")


def test_phase_a3_partial_pool_acceptance_and_followup_bidding(
    client: TestClient, db_session: Session
):
    f1, f1_tok = _register_user(db_session, full_name="Partial F1", phone="9888000101", role="farmer")
    f2, f2_tok = _register_user(db_session, full_name="Partial F2", phone="9888000102", role="farmer")
    _, b1_tok = _register_user(db_session, full_name="Partial B1", phone="9888000103", role="buyer")
    _, b2_tok = _register_user(db_session, full_name="Partial B2", phone="9888000104", role="buyer")
    _, b3_tok = _register_user(db_session, full_name="Partial B3", phone="9888000105", role="buyer")

    l1 = _create_listing(db_session, f1, crop_name="Soybean", quantity=Decimal("60.000"), price=Decimal("4000.00"))
    l2 = _create_listing(db_session, f2, crop_name="Soybean", quantity=Decimal("40.000"), price=Decimal("4000.00"))
    db_session.commit()

    p_res = client.post(
        "/api/v1/pools",
        headers={"Authorization": f"Bearer {f1_tok}"},
        json={
            "title": "Partial Fill Soybean Pool",
            "crop_name": "Soybean",
            "category": "Oilseeds",
            "quality_grade": "A",
            "unit": "quintal",
            "target_quantity": "100.000",
            "target_price_per_unit": "4200.00",
            "state": "Maharashtra",
            "district": "Nashik",
            "deadline_at": _future_dt(8).isoformat(),
            "initial_status": "open",
            "initial_listing_id": str(l1.id),
            "initial_contribution_quantity": "60.000",
        },
    )
    assert p_res.status_code == 201
    pool_id = p_res.json()["id"]
    assert client.post(
        f"/api/v1/pools/{pool_id}/join",
        headers={"Authorization": f"Bearer {f2_tok}"},
        json={"listing_id": str(l2.id), "contributed_quantity": "40.000"},
    ).status_code == 200
    assert client.post(f"/api/v1/pools/{pool_id}/open-bidding", headers={"Authorization": f"Bearer {f1_tok}"}).status_code == 200

    # Buyer 1 places & farmer accepts partial bid for 40q out of 100q
    bid1 = client.post(
        f"/api/v1/pools/{pool_id}/bids",
        headers={"Authorization": f"Bearer {b1_tok}"},
        json={"offered_price_per_unit": "4300.00", "quantity_requested": "40.000"},
    )
    assert bid1.status_code == 201
    bid1_id = bid1.json()["bids"][0]["id"]

    acc1 = client.post(f"/api/v1/pools/{pool_id}/bids/{bid1_id}/accept", headers={"Authorization": f"Bearer {f1_tok}"})
    assert acc1.status_code == 200, acc1.text
    d1 = acc1.json()
    assert d1["status"] == "bidding"
    assert Decimal(d1["allocated_quantity"]) == Decimal("40.000")
    assert Decimal(d1["available_for_order"]) == Decimal("60.000")
    assert len(d1["orders"]) == 1

    # Idempotent duplicate acceptance on bid1 does NOT create a second order or double-allocate
    acc1_dup = client.post(f"/api/v1/pools/{pool_id}/bids/{bid1_id}/accept", headers={"Authorization": f"Bearer {f1_tok}"})
    assert acc1_dup.status_code == 200
    assert len(acc1_dup.json()["orders"]) == 1
    assert Decimal(acc1_dup.json()["allocated_quantity"]) == Decimal("40.000")

    # Over-capacity follow-up bid (70q > 60q remaining) must fail
    over_bid = client.post(
        f"/api/v1/pools/{pool_id}/bids",
        headers={"Authorization": f"Bearer {b3_tok}"},
        json={"offered_price_per_unit": "4350.00", "quantity_requested": "70.000"},
    )
    assert over_bid.status_code == 409
    assert over_bid.json()["code"] == "INSUFFICIENT_POOL_QUANTITY"

    # Follow-up bid for remaining 60q succeeds & fills pool to 'order_created'
    bid2 = client.post(
        f"/api/v1/pools/{pool_id}/bids",
        headers={"Authorization": f"Bearer {b2_tok}"},
        json={"offered_price_per_unit": "4400.00", "quantity_requested": "60.000"},
    )
    assert bid2.status_code == 201
    bid2_id = next(b["id"] for b in bid2.json()["bids"] if b["status"] == "pending")
    acc2 = client.post(f"/api/v1/pools/{pool_id}/bids/{bid2_id}/accept", headers={"Authorization": f"Bearer {f1_tok}"})
    assert acc2.status_code == 200, acc2.text
    d2 = acc2.json()
    assert d2["status"] == "order_created"
    assert Decimal(d2["allocated_quantity"]) == Decimal("100.000")
    assert Decimal(d2["available_for_order"]) == Decimal("0.000")
    assert len(d2["orders"]) == 2

    # Completed pool cannot be reopened for bidding
    from uuid import UUID as _UUID
    for order in d2["orders"]:
        o_row = db_session.get(Order, _UUID(order["id"]))
        assert o_row is not None
        o_row.status = "completed"
    db_session.commit()
    comp = client.post(f"/api/v1/pools/{pool_id}/complete", headers={"Authorization": f"Bearer {f1_tok}"})
    assert comp.status_code == 200
    assert comp.json()["status"] == "completed"
    assert client.post(f"/api/v1/pools/{pool_id}/open-bidding", headers={"Authorization": f"Bearer {f1_tok}"}).status_code == 409


def test_phase_a3_settled_order_cancellation_and_manual_settlement_guards(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
):
    from uuid import UUID as _UUID

    f1, f1_tok = _register_user(db_session, full_name="Settle F1", phone="9888000201", role="farmer")
    f2, f2_tok = _register_user(db_session, full_name="Settle F2", phone="9888000202", role="farmer")
    buyer, b_tok = _register_user(db_session, full_name="Settle Buyer", phone="9888000203", role="buyer")
    _, admin_tok = _make_admin(db_session, phone="9888000299")

    l1 = _create_listing(db_session, f1, crop_name="Onion", quantity=Decimal("40.000"), price=Decimal("2000.00"))
    l2 = _create_listing(db_session, f2, crop_name="Onion", quantity=Decimal("60.000"), price=Decimal("2000.00"))
    db_session.commit()

    p_res = client.post(
        "/api/v1/pools",
        headers={"Authorization": f"Bearer {f1_tok}"},
        json={
            "title": "Settled Protection Pool",
            "crop_name": "Onion",
            "category": "Vegetables",
            "quality_grade": "A",
            "unit": "quintal",
            "target_quantity": "100.000",
            "target_price_per_unit": "2200.00",
            "state": "Maharashtra",
            "district": "Nashik",
            "deadline_at": _future_dt(8).isoformat(),
            "initial_status": "open",
            "initial_listing_id": str(l1.id),
            "initial_contribution_quantity": "40.000",
        },
    )
    pool_id = p_res.json()["id"]
    assert client.post(
        f"/api/v1/pools/{pool_id}/join",
        headers={"Authorization": f"Bearer {f2_tok}"},
        json={"listing_id": str(l2.id), "contributed_quantity": "60.000"},
    ).status_code == 200
    assert client.post(f"/api/v1/pools/{pool_id}/open-bidding", headers={"Authorization": f"Bearer {f1_tok}"}).status_code == 200

    b_res = client.post(
        f"/api/v1/pools/{pool_id}/bids",
        headers={"Authorization": f"Bearer {b_tok}"},
        json={"offered_price_per_unit": "2250.00", "quantity_requested": "100.000"},
    )
    bid_id = b_res.json()["bids"][0]["id"]
    acc = client.post(f"/api/v1/pools/{pool_id}/bids/{bid_id}/accept", headers={"Authorization": f"Bearer {f1_tok}"})
    assert acc.status_code == 200
    order_id = acc.json()["orders"][0]["id"]
    allocs = acc.json()["allocations"]
    assert len(allocs) == 1
    admin_allocs = client.get(
        f"/api/v1/pools/{pool_id}",
        headers={"Authorization": f"Bearer {admin_tok}"},
    ).json()["allocations"]
    assert len(admin_allocs) == 2

    # Unpaid allocation cannot be settled yet
    unpaid_settle = client.post(
        f"/api/v1/admin/pools/allocations/{allocs[0]['id']}/settle",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={"settlement_reference": "NEFT-EARLY-01"},
    )
    assert unpaid_settle.status_code == 409
    assert unpaid_settle.json()["code"] == "ALLOCATION_NOT_READY_FOR_SETTLEMENT"

    # Simulate verified captured buyer payment -> allocations become ready_for_manual_payout
    order_row = db_session.get(Order, _UUID(order_id))
    assert order_row is not None
    order_row.payment_status = "paid"
    pay_row = Payment(
        payment_reference="PAY-A3-SETTLE-01",
        order_id=order_row.id,
        buyer_id=buyer.id,
        amount=order_row.total_amount,
        amount_paise=int(order_row.total_amount * 100),
        currency="INR",
        status="captured",
        is_primary_capture=True,
        gateway_signature_verified=True,
    )
    db_session.add(pay_row)
    for a in db_session.scalars(select(GroupOrderAllocation).where(GroupOrderAllocation.order_id == order_row.id)).all():
        a.payout_status = "ready_for_manual_payout"
        db_session.add(a)
    db_session.commit()

    # Rollback test: failure during audit recording leaves zero partial settled state
    def _boom(*_args, **_kwargs):
        raise RuntimeError("Simulated audit write failure")

    monkeypatch.setattr(audit_service, "record_admin_audit", _boom)
    with pytest.raises(RuntimeError, match="Simulated audit write failure"):
        pool_service.settle_allocation_manually(
            db_session,
            allocation_id=_UUID(allocs[0]["id"]),
            admin=db_session.scalar(select(User).where(User.role == "admin")),  # type: ignore[arg-type]
            payload=AllocationSettleRequest(settlement_reference="NEFT-FAIL-ROLLBACK"),
        )
    db_session.rollback()
    alloc0_after_rb = db_session.get(GroupOrderAllocation, _UUID(allocs[0]["id"]))
    assert alloc0_after_rb is not None
    assert alloc0_after_rb.payout_status == "ready_for_manual_payout"
    assert alloc0_after_rb.settled_at is None
    monkeypatch.undo()

    # Successful manual settlement on alloc 0
    s_ok = client.post(
        f"/api/v1/admin/pools/allocations/{allocs[0]['id']}/settle",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={"settlement_reference": "NEFT-2026-9001", "settlement_note": "Verified bank transfer"},
    )
    assert s_ok.status_code == 200
    assert s_ok.json()["payout_status"] == "settled_manually"

    # Duplicate settlement attempt rejected cleanly
    s_dup = client.post(
        f"/api/v1/admin/pools/allocations/{allocs[0]['id']}/settle",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={"settlement_reference": "NEFT-2026-9002"},
    )
    assert s_dup.status_code == 409
    assert s_dup.json()["code"] == "ALLOCATION_ALREADY_SETTLED"
    assert len(db_session.scalars(select(AdminAuditLog).where(AdminAuditLog.action == "pool_allocation_settled_manually")).all()) == 1

    # Settled collective order CANNOT be cancelled by buyer or farmer, nor refunded by admin
    c_buyer = client.post(
        f"/api/v1/orders/{order_id}/cancel",
        headers={"Authorization": f"Bearer {b_tok}"},
        json={"reason": "Attempt post-settlement cancel"},
    )
    assert c_buyer.status_code == 409
    assert c_buyer.json()["code"] == "SETTLED_ORDER_CANCELLATION_FORBIDDEN"

    c_farmer = client.post(
        f"/api/v1/orders/{order_id}/cancel",
        headers={"Authorization": f"Bearer {f1_tok}"},
        json={"reason": "Attempt farmer post-settlement cancel"},
    )
    assert c_farmer.status_code == 409
    assert c_farmer.json()["code"] == "SETTLED_ORDER_CANCELLATION_FORBIDDEN"

    r_admin = client.post(
        f"/api/v1/payments/{pay_row.id}/refunds",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={"amount": "100.00", "reason": "Attempt post-settlement refund"},
    )
    assert r_admin.status_code == 409
    assert r_admin.json()["code"] == "SETTLED_ORDER_REFUND_FORBIDDEN"

    # Order, pool, and allocations remain intact; zero refunds created
    pool_final = client.get(f"/api/v1/pools/{pool_id}", headers={"Authorization": f"Bearer {f1_tok}"}).json()
    assert Decimal(pool_final["allocated_quantity"]) == Decimal("100.000")
    assert pool_final["allocations"][0]["payout_status"] == "settled_manually"
    assert db_session.scalars(select(PaymentRefund)).all() == []


def test_collective_pool_refund_authorization_creator_allowed_member_forbidden(
    client: TestClient, db_session: Session
):
    from app.services.payment_providers import get_payment_provider
    from app.models.payment import Payment, PaymentRefund
    from app.services.payment_providers.base import (
        GatewayOrderResult,
        GatewayPaymentResult,
        GatewayRefundResult,
        PaymentProvider,
    )

    class _FakeRefundGateway(PaymentProvider):
        provider_name = "razorpay"

        def require_configured(self) -> None:
            return None

        def require_webhook_secret(self) -> None:
            return None

        def get_public_key_id(self) -> str:
            return "rzp_test_a10_mock"

        def create_order(self, *, amount_paise: int, currency: str, receipt: str, notes=None) -> GatewayOrderResult:
            raise AssertionError("Not expected")

        def fetch_payment(self, gateway_payment_id: str) -> GatewayPaymentResult:
            raise AssertionError("Not expected")

        def verify_payment_signature(self, *, gateway_order_id: str, gateway_payment_id: str, signature: str) -> bool:
            return True

        def verify_webhook_signature(self, *, raw_body: bytes, signature: str) -> bool:
            return True

        def create_refund(self, *, gateway_payment_id: str, amount_paise: int, receipt: str, notes=None) -> GatewayRefundResult:
            return GatewayRefundResult(
                provider="razorpay",
                gateway_refund_id="rfnd_a10_creator_001",
                gateway_payment_id=gateway_payment_id,
                amount_paise=amount_paise,
                currency="INR",
                status="processed",
                sanitized_payload={"receipt": receipt},
            )

        def fetch_refund(self, gateway_refund_id: str) -> GatewayRefundResult:
            raise AssertionError("Not expected")

    f1, f1_tok = _register_user(db_session, full_name="Farmer One", phone="9877780001", role="farmer", district="Nashik")
    f2, f2_tok = _register_user(db_session, full_name="Farmer Two", phone="9877780002", role="farmer", district="Nashik")
    _, f3_tok = _register_user(db_session, full_name="Farmer Three", phone="9877780003", role="farmer", district="Pune")
    buyer, b_tok = _register_user(db_session, full_name="Buyer One", phone="9877780004", role="buyer", district="Pune")

    c1 = _create_listing(db_session, f1, crop_name="Onion", quantity=Decimal("60.000"), price=Decimal("2000.00"))
    c2 = _create_listing(db_session, f2, crop_name="Onion", quantity=Decimal("60.000"), price=Decimal("2000.00"))
    db_session.commit()

    pool_res = client.post(
        "/api/v1/pools",
        headers={"Authorization": f"Bearer {f1_tok}"},
        json={
            "title": "A10 Refund Auth Pool",
            "crop_name": "Onion",
            "category": "Vegetables",
            "quality_grade": "A",
            "unit": "quintal",
            "target_quantity": "100.000",
            "target_price_per_unit": "2300.00",
            "state": "Maharashtra",
            "district": "Nashik",
            "deadline_at": _future_dt(8).isoformat(),
            "initial_status": "open",
            "initial_listing_id": str(c1.id),
            "initial_contribution_quantity": "50.000",
        },
    )
    assert pool_res.status_code == 201, pool_res.text
    pool_id = pool_res.json()["id"]

    join_res = client.post(
        f"/api/v1/pools/{pool_id}/join",
        headers={"Authorization": f"Bearer {f2_tok}"},
        json={"listing_id": str(c2.id), "contributed_quantity": "50.000"},
    )
    assert join_res.status_code == 200, join_res.text

    assert client.post(
        f"/api/v1/pools/{pool_id}/open-bidding",
        headers={"Authorization": f"Bearer {f1_tok}"},
    ).status_code == 200

    bid_res = client.post(
        f"/api/v1/pools/{pool_id}/bids",
        headers={"Authorization": f"Bearer {b_tok}"},
        json={"offered_price_per_unit": "2300.00", "quantity_requested": "100.000"},
    )
    assert bid_res.status_code in (200, 201), bid_res.text
    bid_id = bid_res.json()["bids"][0]["id"]

    acc_res = client.post(
        f"/api/v1/pools/{pool_id}/bids/{bid_id}/accept",
        headers={"Authorization": f"Bearer {f1_tok}"},
    )
    assert acc_res.status_code == 200, acc_res.text
    order_id = acc_res.json()["orders"][0]["id"]

    # Cancel unsettled collective order so refund eligibility applies
    assert client.post(
        f"/api/v1/orders/{order_id}/cancel",
        headers={"Authorization": f"Bearer {f1_tok}"},
        json={"reason": "Pool cancelled before dispatch"},
    ).status_code == 200

    from uuid import UUID as _UUID

    pay_row = Payment(
        order_id=_UUID(order_id),
        buyer_id=buyer.id,
        payment_reference="PAY-A10-POOL-001",
        provider="razorpay",
        gateway_order_id="order_a10_pool_001",
        gateway_payment_id="pay_a10_pool_001",
        amount=Decimal("230000.00"),
        amount_paise=23000000,
        currency="INR",
        status="captured",
        is_primary_capture=True,
        gateway_signature_verified=True,
    )
    db_session.add(pay_row)
    db_session.commit()
    db_session.refresh(pay_row)

    client.app.dependency_overrides[get_payment_provider] = lambda: _FakeRefundGateway()
    try:
        # Member-only farmer (not pool creator) is forbidden
        r_member = client.post(
            f"/api/v1/payments/{pay_row.id}/refunds",
            headers={"Authorization": f"Bearer {f2_tok}"},
            json={"amount": "1000.00", "reason": "Unauthorized member refund"},
        )
        assert r_member.status_code == 403
        assert r_member.json()["code"] == "FORBIDDEN"

        # Unrelated farmer is forbidden
        r_other = client.post(
            f"/api/v1/payments/{pay_row.id}/refunds",
            headers={"Authorization": f"Bearer {f3_tok}"},
            json={"amount": "1000.00", "reason": "Unauthorized other farmer refund"},
        )
        assert r_other.status_code == 403
        assert r_other.json()["code"] == "FORBIDDEN"

        # Pool creator farmer is authorized
        r_creator = client.post(
            f"/api/v1/payments/{pay_row.id}/refunds",
            headers={"Authorization": f"Bearer {f1_tok}"},
            json={"amount": "1000.00", "reason": "Creator refund on cancelled pool order"},
        )
        assert r_creator.status_code == 200, r_creator.text
        assert r_creator.json()["status"] == "processed"
        assert len(db_session.scalars(select(PaymentRefund)).all()) == 1
    finally:
        client.app.dependency_overrides.pop(get_payment_provider, None)
