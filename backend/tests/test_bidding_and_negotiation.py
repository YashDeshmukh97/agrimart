from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import json
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Bid, BidNegotiation, CropListing, Notification, Order


def _register(
    client: TestClient,
    phone: str,
    role: str = "farmer",
    full_name: str = "Test User",
    business_name: str | None = None,
) -> dict:
    payload: dict = {
        "full_name": full_name,
        "phone": phone,
        "password": "StrongPassword@123",
        "role": role,
        "state": "Maharashtra",
        "district": "Nashik",
    }
    if role == "buyer":
        payload["business_name"] = business_name or f"Business {phone[-4:]}"
        payload["business_type"] = "wholesaler"
    res = client.post("/api/v1/auth/register", json=payload)
    assert res.status_code == 201, res.text
    return res.json()


def _create_crop(client: TestClient, token: str, **overrides) -> dict:
    payload = {
        "crop_name": "Onion",
        "category": "Vegetables",
        "variety": "Red Nashik",
        "quantity": "25.000",
        "unit": "quintal",
        "min_price_per_unit": "2200.00",
        "quality_grade": "A",
        "harvest_date": "2026-12-01",
        "available_until": "2026-12-25",
        "description": "Cured Nashik onion bags.",
        "state": "Maharashtra",
        "district": "Nashik",
        "status": "active",
    }
    payload.update(overrides)
    res = client.post(
        "/api/v1/crops",
        headers={"Authorization": f"Bearer {token}"},
        json=payload,
    )
    assert res.status_code == 201, res.text
    return res.json()


def test_place_bid_validation_ineligible_listings_and_privacy(
    client: TestClient, db_session: Session
):
    farmer = _register(client, "9855555501", role="farmer", full_name="Farmer Owner")
    buyer = _register(
        client,
        "9855555502",
        role="buyer",
        full_name="Buyer One",
        business_name="Sahyadri Agro Pvt Ltd",
    )
    farmer_headers = {"Authorization": f"Bearer {farmer['access_token']}"}
    buyer_headers = {"Authorization": f"Bearer {buyer['access_token']}"}

    active_crop = _create_crop(client, farmer["access_token"], quantity="20.000")
    draft_crop = _create_crop(client, farmer["access_token"], crop_name="Draft Wheat", status="draft")
    archived_crop = _create_crop(client, farmer["access_token"], crop_name="Arch Wheat", status="active")
    client.patch(
        f"/api/v1/crops/{archived_crop['id']}/status",
        headers=farmer_headers,
        json={"status": "archived"},
    )

    farmer_uuid = uuid.UUID(farmer["user"]["id"])
    ineligible_crops = []
    for st in ("sold", "expired", "reserved", "in_pool"):
        c = CropListing(
            farmer_id=farmer_uuid,
            crop_name=f"Crop {st}",
            category="Grains",
            quantity=Decimal("10.000"),
            initial_quantity=Decimal("10.000"),
            unit="quintal",
            min_price_per_unit=Decimal("2500.00"),
            quality_grade="A",
            harvest_date=date(2026, 12, 1),
            state="Maharashtra",
            district="Nashik",
            status=st,
            is_demo=False,
        )
        db_session.add(c)
        ineligible_crops.append(c)
    depleted = CropListing(
        farmer_id=farmer_uuid,
        crop_name="Zero Onion",
        category="Vegetables",
        quantity=Decimal("0.000"),
        initial_quantity=Decimal("10.000"),
        unit="quintal",
        min_price_per_unit=Decimal("2000.00"),
        quality_grade="A",
        harvest_date=date(2026, 12, 1),
        state="Maharashtra",
        district="Nashik",
        status="active",
        is_demo=False,
    )
    db_session.add(depleted)
    db_session.commit()

    # Unauthenticated & Farmer blocked from placing bids
    assert (
        client.post(
            "/api/v1/bids",
            json={
                "listing_id": active_crop["id"],
                "offered_price_per_unit": "2000.00",
                "quantity_requested": "5.000",
            },
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/v1/bids",
            headers=farmer_headers,
            json={
                "listing_id": active_crop["id"],
                "offered_price_per_unit": "2000.00",
                "quantity_requested": "5.000",
            },
        ).status_code
        == 403
    )

    # Draft, archived, sold, expired, reserved, in_pool, depleted all rejected with 409
    for bad_id in [draft_crop["id"], archived_crop["id"], str(depleted.id)] + [
        str(c.id) for c in ineligible_crops
    ]:
        bad_res = client.post(
            "/api/v1/bids",
            headers=buyer_headers,
            json={
                "listing_id": bad_id,
                "offered_price_per_unit": "2100.00",
                "quantity_requested": "5.000",
            },
        )
        assert bad_res.status_code == 409

    # Over-quantity & non-positive values rejected with 422
    assert (
        client.post(
            "/api/v1/bids",
            headers=buyer_headers,
            json={
                "listing_id": active_crop["id"],
                "offered_price_per_unit": "2100.00",
                "quantity_requested": "25.000",
            },
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/bids",
            headers=buyer_headers,
            json={
                "listing_id": active_crop["id"],
                "offered_price_per_unit": "-100.00",
                "quantity_requested": "5.000",
            },
        ).status_code
        == 422
    )

    # Valid bid creation
    ok_res = client.post(
        "/api/v1/bids",
        headers=buyer_headers,
        json={
            "listing_id": active_crop["id"],
            "offered_price_per_unit": "2050.50",
            "quantity_requested": "10.000",
            "message": "Pickup from Nashik mandi gate",
        },
    )
    assert ok_res.status_code == 201, ok_res.text
    bid_data = ok_res.json()
    assert bid_data["status"] == "pending"
    assert bid_data["last_actor_role"] == "buyer"
    assert Decimal(bid_data["total_amount"]) == Decimal("20505.00")
    assert bid_data["awaiting_order_processing"] is False
    assert len(bid_data["negotiation_history"]) == 1
    assert bid_data["negotiation_history"][0]["action"] == "offer"
    assert bid_data["negotiation_history"][0]["actor_role"] == "buyer"

    # Privacy checks: no phone numbers exposed to counterparty
    buyer_json = json.dumps(bid_data)
    assert "9855555501" not in buyer_json

    farmer_bid = client.get(f"/api/v1/farmer/bids/{bid_data['id']}", headers=farmer_headers).json()
    farmer_json = json.dumps(farmer_bid)
    assert "9855555502" not in farmer_json
    assert farmer_bid["buyer"]["business_name"] == "Sahyadri Agro Pvt Ltd"


def test_full_negotiation_history_farmer_accept_and_notifications(
    client: TestClient, db_session: Session
):
    farmer = _register(client, "9855555510", role="farmer", full_name="Kisan Patil")
    buyer = _register(
        client,
        "9855555511",
        role="buyer",
        full_name="Priya Deshmukh",
        business_name="Deccan Agro",
    )
    other_farmer = _register(client, "9855555512", role="farmer", full_name="Other Farmer")
    other_buyer = _register(client, "9855555513", role="buyer", full_name="Other Buyer")

    farmer_headers = {"Authorization": f"Bearer {farmer['access_token']}"}
    buyer_headers = {"Authorization": f"Bearer {buyer['access_token']}"}
    other_farmer_headers = {"Authorization": f"Bearer {other_farmer['access_token']}"}
    other_buyer_headers = {"Authorization": f"Bearer {other_buyer['access_token']}"}

    crop = _create_crop(client, farmer["access_token"], quantity="25.000", min_price_per_unit="2200.00")

    # 1. Buyer places initial offer (₹2000)
    b_res = client.post(
        "/api/v1/bids",
        headers=buyer_headers,
        json={
            "listing_id": crop["id"],
            "offered_price_per_unit": "2000.00",
            "quantity_requested": "10.000",
            "message": "Initial Offer",
        },
    )
    assert b_res.status_code == 201
    bid_id = b_res.json()["id"]

    # Cross-party isolation
    assert client.get(f"/api/v1/farmer/bids/{bid_id}", headers=other_farmer_headers).status_code == 403
    assert client.get(f"/api/v1/bids/{bid_id}", headers=other_buyer_headers).status_code == 403
    assert client.get(f"/api/v1/bids/{bid_id}/history", headers=other_buyer_headers).status_code == 403

    # Farmer received notification
    f_notifs = client.get("/api/v1/notifications", headers=farmer_headers).json()
    assert f_notifs["unread_count"] == 1
    assert f_notifs["items"][0]["type"] == "bid_placed"

    # 2. Farmer sends counteroffer (₹2200)
    c1 = client.post(
        f"/api/v1/farmer/bids/{bid_id}/counteroffers",
        headers=farmer_headers,
        json={"proposed_price_per_unit": "2200.00", "message": "Grade A cured stock"},
    )
    assert c1.status_code == 200
    assert c1.json()["status"] == "countered"
    assert c1.json()["last_actor_role"] == "farmer"

    # Farmer cannot accept or counter twice while waiting for buyer
    assert (
        client.post(f"/api/v1/farmer/bids/{bid_id}/accept", headers=farmer_headers).status_code
        == 409
    )
    assert (
        client.post(
            f"/api/v1/farmer/bids/{bid_id}/counteroffers",
            headers=farmer_headers,
            json={"proposed_price_per_unit": "2250.00"},
        ).status_code
        == 409
    )

    # 3. Buyer sends revised offer (₹2100 for 12 quintals)
    c2 = client.post(
        f"/api/v1/bids/{bid_id}/counteroffers",
        headers=buyer_headers,
        json={
            "proposed_price_per_unit": "2100.00",
            "proposed_quantity": "12.000",
            "message": "Revised Offer for 12q",
        },
    )
    assert c2.status_code == 200
    assert c2.json()["status"] == "countered"
    assert c2.json()["last_actor_role"] == "buyer"
    assert Decimal(c2.json()["total_amount"]) == Decimal("25200.00")

    # 4. Farmer accepts buyer's revised offer (no Order created, no inventory deducted)
    acc = client.post(
        f"/api/v1/farmer/bids/{bid_id}/accept",
        headers=farmer_headers,
        json={"message": "Deal agreed at ₹2100"},
    )
    assert acc.status_code == 200
    accepted = acc.json()
    assert accepted["status"] == "accepted"
    assert accepted["awaiting_order_processing"] is True
    assert Decimal(accepted["offered_price_per_unit"]) == Decimal("2100.00")
    assert Decimal(accepted["quantity_requested"]) == Decimal("12.000")

    # Verify immutable 4-step negotiation history
    hist = client.get(f"/api/v1/bids/{bid_id}/history", headers=buyer_headers).json()
    assert [h["action"] for h in hist] == ["offer", "counter", "counter", "accept"]
    assert [Decimal(h["proposed_price_per_unit"]) for h in hist] == [
        Decimal("2000.00"),
        Decimal("2200.00"),
        Decimal("2100.00"),
        Decimal("2100.00"),
    ]

    # Verify zero orders created and crop quantity preserved (awaiting Phase 7)
    assert db_session.scalar(select(Order).where(Order.bid_id == uuid.UUID(bid_id))) is None
    crop_row = db_session.get(CropListing, uuid.UUID(crop["id"]))
    assert crop_row is not None
    assert crop_row.quantity == Decimal("25.000")

    # Terminal bid rejects any further state change
    assert client.post(f"/api/v1/bids/{bid_id}/withdraw", headers=buyer_headers).status_code == 409
    assert client.post(f"/api/v1/farmer/bids/{bid_id}/reject", headers=farmer_headers).status_code == 409

    # Buyer notifications check & mark read
    b_notifs = client.get("/api/v1/notifications", headers=buyer_headers).json()
    assert b_notifs["unread_count"] == 2
    assert any(n["type"] == "bid_accepted" for n in b_notifs["items"])
    # Cross-user notification mark-read rejected
    assert (
        client.patch(
            f"/api/v1/notifications/{b_notifs['items'][0]['id']}/read",
            headers=farmer_headers,
        ).status_code
        == 403
    )
    assert (
        client.post("/api/v1/notifications/read-all", headers=buyer_headers).status_code == 200
    )
    assert client.get("/api/v1/notifications", headers=buyer_headers).json()["unread_count"] == 0


def test_buyer_counteroffer_accept_reject_withdraw_and_expiry_rules(
    client: TestClient, db_session: Session
):
    farmer = _register(client, "9855555520", role="farmer", full_name="Farmer Two")
    buyer = _register(client, "9855555521", role="buyer", full_name="Buyer Two")
    farmer_headers = {"Authorization": f"Bearer {farmer['access_token']}"}
    buyer_headers = {"Authorization": f"Bearer {buyer['access_token']}"}
    crop = _create_crop(client, farmer["access_token"], quantity="30.000")

    # Case A: Buyer accepts farmer counteroffer using specific negotiation_id
    b1 = client.post(
        "/api/v1/bids",
        headers=buyer_headers,
        json={"listing_id": crop["id"], "offered_price_per_unit": "1950.00", "quantity_requested": "5.000"},
    ).json()
    c_f = client.post(
        f"/api/v1/farmer/bids/{b1['id']}/counteroffers",
        headers=farmer_headers,
        json={"proposed_price_per_unit": "2150.00", "message": "Best price"},
    ).json()
    neg_id = c_f["latest_negotiation_id"]
    # Initial offer negotiation_id is stale and must return 409
    stale_neg_id = b1["latest_negotiation_id"]
    assert (
        client.post(
            f"/api/v1/bids/{b1['id']}/counteroffers/{stale_neg_id}/accept",
            headers=buyer_headers,
        ).status_code
        == 409
    )

    acc_counter = client.post(
        f"/api/v1/bids/{b1['id']}/counteroffers/{neg_id}/accept",
        headers=buyer_headers,
        json={"message": "Agreed"},
    )
    assert acc_counter.status_code == 200
    assert acc_counter.json()["status"] == "accepted"

    # Case B: Buyer rejects farmer counteroffer
    b2 = client.post(
        "/api/v1/bids",
        headers=buyer_headers,
        json={"listing_id": crop["id"], "offered_price_per_unit": "1900.00", "quantity_requested": "4.000"},
    ).json()
    c_f2 = client.post(
        f"/api/v1/farmer/bids/{b2['id']}/counteroffers",
        headers=farmer_headers,
        json={"proposed_price_per_unit": "2300.00"},
    ).json()
    rej_counter = client.post(
        f"/api/v1/bids/{b2['id']}/counteroffers/{c_f2['latest_negotiation_id']}/reject",
        headers=buyer_headers,
        json={"message": "Too high"},
    )
    assert rej_counter.status_code == 200
    assert rej_counter.json()["status"] == "rejected"
    assert client.post(f"/api/v1/farmer/bids/{b2['id']}/accept", headers=farmer_headers).status_code == 409

    # Case C: Buyer withdraws pending bid & Farmer rejects another bid
    b3 = client.post(
        "/api/v1/bids",
        headers=buyer_headers,
        json={"listing_id": crop["id"], "offered_price_per_unit": "2000.00", "quantity_requested": "4.000"},
    ).json()
    wd = client.post(
        f"/api/v1/bids/{b3['id']}/withdraw",
        headers=buyer_headers,
        json={"message": "Sourced elsewhere"},
    )
    assert wd.status_code == 200
    assert wd.json()["status"] == "withdrawn"

    b4 = client.post(
        "/api/v1/bids",
        headers=buyer_headers,
        json={"listing_id": crop["id"], "offered_price_per_unit": "1800.00", "quantity_requested": "4.000"},
    ).json()
    f_rej = client.post(
        f"/api/v1/farmer/bids/{b4['id']}/reject",
        headers=farmer_headers,
        json={"message": "Below reserve"},
    )
    assert f_rej.status_code == 200
    assert f_rej.json()["status"] == "rejected"
    assert client.post(f"/api/v1/farmer/bids/{b4['id']}/accept", headers=farmer_headers).status_code == 409

    # Case D: Expired bid check
    b5 = client.post(
        "/api/v1/bids",
        headers=buyer_headers,
        json={"listing_id": crop["id"], "offered_price_per_unit": "2050.00", "quantity_requested": "3.000"},
    ).json()
    bid5_row = db_session.get(Bid, uuid.UUID(b5["id"]))
    assert bid5_row is not None
    bid5_row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=5)
    db_session.commit()

    exp_res = client.post(f"/api/v1/farmer/bids/{b5['id']}/accept", headers=farmer_headers)
    assert exp_res.status_code == 409
    assert exp_res.json()["code"] == "BID_EXPIRED"
    assert (
        client.get("/api/v1/bids/my?status=expired", headers=buyer_headers).json()["total"] == 1
    )

    # Filter checks on /bids/my and /farmer/bids
    assert client.get("/api/v1/bids/my?status=accepted", headers=buyer_headers).json()["total"] == 1
    assert client.get("/api/v1/farmer/bids?status=rejected", headers=farmer_headers).json()["total"] == 2
