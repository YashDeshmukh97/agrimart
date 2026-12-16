from datetime import datetime, timezone
from decimal import Decimal
import json
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import CropListing, GroupOrderAllocation, GroupPool, Notification, Order, OrderHistory


def _register(
    client: TestClient,
    phone: str,
    role: str = "farmer",
    full_name: str = "Test User",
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
        payload["business_name"] = f"Agro Biz {phone[-4:]}"
        payload["business_type"] = "wholesaler"
    res = client.post("/api/v1/auth/register", json=payload)
    assert res.status_code == 201, res.text
    return res.json()


def _create_crop(client: TestClient, token: str, **overrides) -> dict:
    payload = {
        "crop_name": "Onion",
        "category": "Vegetables",
        "variety": "Red Nashik",
        "quantity": "20.000",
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


def _place_and_accept_bid(
    client: TestClient,
    buyer_token: str,
    farmer_token: str,
    listing_id: str,
    price: str = "2100.00",
    quantity: str = "8.000",
) -> str:
    b = client.post(
        "/api/v1/bids",
        headers={"Authorization": f"Bearer {buyer_token}"},
        json={
            "listing_id": listing_id,
            "offered_price_per_unit": price,
            "quantity_requested": quantity,
            "message": "Ready for dispatch",
        },
    )
    assert b.status_code == 201, b.text
    bid_id = b.json()["id"]
    acc = client.post(
        f"/api/v1/farmer/bids/{bid_id}/accept",
        headers={"Authorization": f"Bearer {farmer_token}"},
        json={"message": "Accepted"},
    )
    assert acc.status_code == 200, acc.text
    return bid_id


def test_order_conversion_inventory_deduction_snapshots_and_idempotency(
    client: TestClient, db_session: Session
):
    farmer = _register(client, "9866666601", role="farmer", full_name="Kisan Patil")
    buyer_a = _register(client, "9866666602", role="buyer", full_name="Buyer A")
    buyer_b = _register(client, "9866666603", role="buyer", full_name="Buyer B")
    f_headers = {"Authorization": f"Bearer {farmer['access_token']}"}
    ba_headers = {"Authorization": f"Bearer {buyer_a['access_token']}"}
    bb_headers = {"Authorization": f"Bearer {buyer_b['access_token']}"}

    crop = _create_crop(client, farmer["access_token"], quantity="20.000", min_price_per_unit="2200.00")

    # Accepted bids: A=8q, B=7q, C=6q (20 - 8 - 7 = 5 left -> C must fail!)
    bid_a = _place_and_accept_bid(
        client, buyer_a["access_token"], farmer["access_token"], crop["id"], price="2100.00", quantity="8.000"
    )
    bid_b = _place_and_accept_bid(
        client, buyer_b["access_token"], farmer["access_token"], crop["id"], price="2150.00", quantity="7.000"
    )
    bid_c = _place_and_accept_bid(
        client, buyer_a["access_token"], farmer["access_token"], crop["id"], price="2050.00", quantity="6.000"
    )
    # Pending bid cannot convert
    pending_bid = client.post(
        "/api/v1/bids",
        headers=ba_headers,
        json={"listing_id": crop["id"], "offered_price_per_unit": "2000.00", "quantity_requested": "2.000"},
    ).json()["id"]

    # Reject extra client-supplied financial/identity fields
    tampered = client.post(
        f"/api/v1/orders/from-bid/{bid_a}",
        headers=ba_headers,
        json={"agreed_price_per_unit": "1.00", "buyer_id": buyer_b["user"]["id"]},
    )
    assert tampered.status_code == 422

    # Pending & cross-buyer conversion rejected
    assert client.post(f"/api/v1/orders/from-bid/{pending_bid}", headers=ba_headers).status_code == 409
    assert client.post(f"/api/v1/orders/from-bid/{bid_a}", headers=bb_headers).status_code == 403
    assert client.post(f"/api/v1/orders/from-bid/{bid_a}", headers=f_headers).status_code == 403

    # Convert Bid A (8q @ ₹2100)
    ord_a_res = client.post(
        f"/api/v1/orders/from-bid/{bid_a}",
        headers=ba_headers,
        json={"delivery_address": "APMC Gate 3, Pune", "logistics_notes": "Morning pickup"},
    )
    assert ord_a_res.status_code == 200, ord_a_res.text
    ord_a = ord_a_res.json()
    assert ord_a["order_number"].startswith("MM-")
    assert ord_a["status"] == "placed"
    assert ord_a["payment_status"] == "pending"
    assert Decimal(ord_a["agreed_price_per_unit"]) == Decimal("2100.00")
    assert Decimal(ord_a["quantity"]) == Decimal("8.000")
    assert Decimal(ord_a["total_amount"]) == Decimal("16800.00")
    assert len(ord_a["history"]) == 1
    assert ord_a["history"][0]["action"] == "created"
    assert ord_a["history"][0]["new_status"] == "placed"

    # Verify stock deducted to 12.000 and Bid A updated awaiting_order_processing = False
    crop_row = db_session.get(CropListing, uuid.UUID(crop["id"]))
    assert crop_row is not None and crop_row.quantity == Decimal("12.000")
    bid_a_detail = client.get(f"/api/v1/bids/{bid_a}", headers=ba_headers).json()
    assert bid_a_detail["awaiting_order_processing"] is False
    assert bid_a_detail["order_number"] == ord_a["order_number"]

    # Idempotent retry returns same order without deducting stock again
    retry_a = client.post(f"/api/v1/orders/from-bid/{bid_a}", headers=ba_headers)
    assert retry_a.status_code == 200
    assert retry_a.json()["id"] == ord_a["id"]
    db_session.refresh(crop_row)
    assert crop_row.quantity == Decimal("12.000")

    # Convert Bid B (7q) -> remaining = 5.000
    ord_b_res = client.post(f"/api/v1/orders/from-bid/{bid_b}", headers=bb_headers)
    assert ord_b_res.status_code == 200
    assert ord_b_res.json()["order_number"] != ord_a["order_number"]
    db_session.refresh(crop_row)
    assert crop_row.quantity == Decimal("5.000")

    # Bid C (6q) must fail cleanly without altering stock
    ord_c_res = client.post(f"/api/v1/orders/from-bid/{bid_c}", headers=ba_headers)
    assert ord_c_res.status_code == 409
    assert ord_c_res.json()["code"] == "INSUFFICIENT_LISTING_QUANTITY"
    db_session.refresh(crop_row)
    assert crop_row.quantity == Decimal("5.000")

    # Farmer edits crop name/price on remaining lot -> Order A snapshot must stay immutable!
    put_crop = client.put(
        f"/api/v1/crops/{crop['id']}",
        headers=f_headers,
        json={
            "crop_name": "Updated Onion Lot",
            "category": "Vegetables",
            "variety": "Garwa",
            "quantity": "5.000",
            "unit": "quintal",
            "min_price_per_unit": "3500.00",
            "quality_grade": "organic",
            "harvest_date": "2026-12-01",
            "state": "Maharashtra",
            "district": "Nashik",
        },
    )
    assert put_crop.status_code == 200
    ord_a_after_edit = client.get(f"/api/v1/orders/{ord_a['id']}", headers=ba_headers).json()
    assert ord_a_after_edit["crop_name"] == "Onion"
    assert Decimal(ord_a_after_edit["agreed_price_per_unit"]) == Decimal("2100.00")

    # Privacy check: phone numbers absent from serialized order responses
    serialized = json.dumps(ord_a_after_edit)
    assert "9866666601" not in serialized
    assert "9866666602" not in serialized


def test_order_full_lifecycle_transitions_history_and_notifications(
    client: TestClient, db_session: Session
):
    farmer = _register(client, "9866666610", role="farmer", full_name="Farmer Fulfil")
    buyer = _register(client, "9866666611", role="buyer", full_name="Buyer Fulfil")
    other_buyer = _register(client, "9866666612", role="buyer", full_name="Intruder")
    f_headers = {"Authorization": f"Bearer {farmer['access_token']}"}
    b_headers = {"Authorization": f"Bearer {buyer['access_token']}"}
    o_headers = {"Authorization": f"Bearer {other_buyer['access_token']}"}

    # Exact 10q crop depleted to 0 on order conversion -> crop becomes 'sold'
    crop = _create_crop(client, farmer["access_token"], quantity="10.000")
    bid_id = _place_and_accept_bid(
        client, buyer["access_token"], farmer["access_token"], crop["id"], price="2200.00", quantity="10.000"
    )
    order = client.post(f"/api/v1/orders/from-bid/{bid_id}", headers=b_headers).json()
    order_id = order["id"]

    # Idempotent retry STILL works even after crop hit 0 & status='sold'!
    assert (
        client.post(f"/api/v1/orders/from-bid/{bid_id}", headers=b_headers).json()["id"]
        == order_id
    )
    crop_row = db_session.get(CropListing, uuid.UUID(crop["id"]))
    assert crop_row is not None and crop_row.status == "sold" and crop_row.quantity == Decimal("0.000")

    # Buyer cannot bid on sold/depleted listing
    assert (
        client.post(
            "/api/v1/bids",
            headers=b_headers,
            json={"listing_id": crop["id"], "offered_price_per_unit": "2300.00", "quantity_requested": "1.000"},
        ).status_code
        == 409
    )

    # IDOR & Role guards
    assert client.get(f"/api/v1/orders/{order_id}", headers=o_headers).status_code == 403
    assert client.get(f"/api/v1/orders/{order_id}/history", headers=o_headers).status_code == 403
    assert client.post(f"/api/v1/farmer/orders/{order_id}/confirm", headers=b_headers).status_code == 403
    assert client.post(f"/api/v1/orders/{order_id}/confirm-receipt", headers=f_headers).status_code == 403
    assert client.get("/api/v1/orders/bad-uuid", headers=b_headers).status_code == 422

    # Invalid skip transition placed -> dispatched rejected
    assert (
        client.post(
            f"/api/v1/farmer/orders/{order_id}/status",
            headers=f_headers,
            json={"status": "dispatched"},
        ).status_code
        == 409
    )

    # Sequential lifecycle: placed -> confirmed -> processing -> ready_for_pickup -> dispatched -> delivered -> completed
    assert client.post(f"/api/v1/farmer/orders/{order_id}/confirm", headers=f_headers).json()["status"] == "confirmed"
    for next_st in ("processing", "ready_for_pickup", "dispatched", "delivered"):
        res = client.post(
            f"/api/v1/farmer/orders/{order_id}/status",
            headers=f_headers,
            json={"status": next_st, "note": f"Moved to {next_st}"},
        )
        assert res.status_code == 200, res.text
        assert res.json()["status"] == next_st

    # Ready for pickup / dispatched / delivered cannot be cancelled!
    cancel_late = client.post(f"/api/v1/orders/{order_id}/cancel", headers=b_headers)
    assert cancel_late.status_code == 409
    assert cancel_late.json()["code"] == "CANCELLATION_NOT_ALLOWED"

    # Buyer confirms receipt -> completed
    comp = client.post(
        f"/api/v1/orders/{order_id}/confirm-receipt",
        headers=b_headers,
        json={"note": "Received grade A bags"},
    )
    assert comp.status_code == 200
    assert comp.json()["status"] == "completed"

    # Completed order cannot be cancelled or transitioned further
    assert client.post(f"/api/v1/orders/{order_id}/cancel", headers=b_headers).status_code == 409
    assert (
        client.post(
            f"/api/v1/farmer/orders/{order_id}/status",
            headers=f_headers,
            json={"status": "delivered"},
        ).status_code
        == 409
    )

    # 7 immutable OrderHistory events recorded
    hist = client.get(f"/api/v1/orders/{order_id}/history", headers=b_headers).json()
    assert [h["new_status"] for h in hist] == [
        "placed",
        "confirmed",
        "processing",
        "ready_for_pickup",
        "dispatched",
        "delivered",
        "completed",
    ]

    # Farmer dashboard summary reflects real completed order value!
    f_dash = client.get("/api/v1/crops/dashboard/summary", headers=f_headers).json()
    assert f_dash["active_orders_count"] == 0
    assert Decimal(f_dash["completed_orders_value"]) == Decimal("22000.00")


def test_order_cancellation_restores_stock_once_and_respects_archive_lock(
    client: TestClient, db_session: Session
):
    farmer = _register(client, "9866666620", role="farmer", full_name="Farmer Cancel")
    buyer = _register(client, "9866666621", role="buyer", full_name="Buyer Cancel")
    f_headers = {"Authorization": f"Bearer {farmer['access_token']}"}
    b_headers = {"Authorization": f"Bearer {buyer['access_token']}"}

    # 1. Cancel restores stock from sold (10 -> 0 -> 10) and allows re-listing active
    crop1 = _create_crop(client, farmer["access_token"], quantity="10.000")
    bid1 = _place_and_accept_bid(
        client, buyer["access_token"], farmer["access_token"], crop1["id"], price="2100.00", quantity="10.000"
    )
    order1 = client.post(f"/api/v1/orders/from-bid/{bid1}", headers=b_headers).json()

    cancel1 = client.post(
        f"/api/v1/orders/{order1['id']}/cancel",
        headers=b_headers,
        json={"reason": "Logistics vehicle unavailable"},
    )
    assert cancel1.status_code == 200
    assert cancel1.json()["status"] == "cancelled"
    assert cancel1.json()["inventory_restored"] is True
    assert cancel1.json()["cancellation_reason"] == "Logistics vehicle unavailable"

    # Double cancel blocked (no double restoration)
    assert client.post(f"/api/v1/orders/{order1['id']}/cancel", headers=f_headers).status_code == 409

    c1_row = db_session.get(CropListing, uuid.UUID(crop1["id"]))
    assert c1_row is not None
    assert c1_row.quantity == Decimal("10.000")
    assert c1_row.status == "active"

    # 2. Cancelled order must NOT reactivate a manually/admin-archived listing!
    crop2 = _create_crop(client, farmer["access_token"], quantity="15.000")
    bid2 = _place_and_accept_bid(
        client, buyer["access_token"], farmer["access_token"], crop2["id"], price="2000.00", quantity="5.000"
    )
    order2 = client.post(f"/api/v1/orders/from-bid/{bid2}", headers=b_headers).json()

    c2_row = db_session.get(CropListing, uuid.UUID(crop2["id"]))
    assert c2_row is not None
    assert c2_row.quantity == Decimal("10.000")
    c2_row.status = "archived"
    c2_row.archive_reason = "manual"
    db_session.commit()

    cancel2 = client.post(
        f"/api/v1/orders/{order2['id']}/cancel",
        headers=f_headers,
        json={"reason": "Harvest delayed"},
    )
    assert cancel2.status_code == 200
    db_session.refresh(c2_row)
    assert c2_row.quantity == Decimal("15.000")
    assert c2_row.status == "archived"

    # Notifications recorded for buyer & farmer
    assert db_session.scalar(
        select(Notification).where(
            Notification.user_id == uuid.UUID(buyer["user"]["id"]),
            Notification.type == "order_cancelled",
            Notification.reference_id == uuid.UUID(order2["id"]),
        )
    ) is not None


def test_phase_a2_order_pagination_with_multiple_allocations(
    client: TestClient, db_session: Session
):
    farmer1 = _register(client, "9866667701", role="farmer", full_name="Order Page Farmer 1")
    farmer2 = _register(client, "9866667702", role="farmer", full_name="Order Page Farmer 2")
    buyer = _register(client, "9866667703", role="buyer", full_name="Order Page Buyer")
    f1_headers = {"Authorization": f"Bearer {farmer1['access_token']}"}
    b_headers = {"Authorization": f"Bearer {buyer['access_token']}"}

    crop = _create_crop(client, farmer1["access_token"], quantity="50.000")
    crop2 = _create_crop(client, farmer2["access_token"], quantity="20.000")
    f2_headers = {"Authorization": f"Bearer {farmer2['access_token']}"}
    order_ids: list[str] = []

    # Order 1: collective pool order with 2 farmer allocations (exercises to-many Order.allocations)
    p_res = client.post(
        "/api/v1/pools",
        headers=f1_headers,
        json={
            "title": "Pagination Pool",
            "crop_name": "Onion",
            "category": "Vegetables",
            "quality_grade": "A",
            "unit": "quintal",
            "target_quantity": "10.000",
            "target_price_per_unit": "2100.00",
            "state": "Maharashtra",
            "district": "Nashik",
            "deadline_at": "2026-12-30T18:00:00Z",
            "initial_status": "open",
            "initial_listing_id": crop["id"],
            "initial_contribution_quantity": "5.000",
        },
    )
    assert p_res.status_code == 201
    pool_id = p_res.json()["id"]
    assert (
        client.post(
            f"/api/v1/pools/{pool_id}/join",
            headers=f2_headers,
            json={"listing_id": crop2["id"], "contributed_quantity": "5.000"},
        ).status_code
        == 200
    )
    assert client.post(f"/api/v1/pools/{pool_id}/open-bidding", headers=f1_headers).status_code == 200
    pb_res = client.post(
        f"/api/v1/pools/{pool_id}/bids",
        headers=b_headers,
        json={"offered_price_per_unit": "2150.00", "quantity_requested": "10.000"},
    )
    assert pb_res.status_code == 201
    p_bid_id = pb_res.json()["bids"][0]["id"]
    acc_pool = client.post(f"/api/v1/pools/{pool_id}/bids/{p_bid_id}/accept", headers=f1_headers)
    assert acc_pool.status_code == 200
    order_ids.append(acc_pool.json()["orders"][0]["id"])

    # Orders 2 & 3: standard individual orders
    for _ in range(2):
        bid_id = _place_and_accept_bid(
            client, buyer["access_token"], farmer1["access_token"], crop["id"], price="2100.00", quantity="5.000"
        )
        ord_res = client.post(f"/api/v1/orders/from-bid/{bid_id}", headers=b_headers)
        assert ord_res.status_code == 200
        order_ids.append(ord_res.json()["id"])

    for endpoint, hdrs in (("/api/v1/orders/my", b_headers), ("/api/v1/farmer/orders", f1_headers)):
        p1 = client.get(f"{endpoint}?page=1&page_size=2", headers=hdrs).json()
        p2 = client.get(f"{endpoint}?page=2&page_size=2", headers=hdrs).json()
        p3 = client.get(f"{endpoint}?page=3&page_size=2", headers=hdrs).json()
        assert p1["total"] == 3 and p1["total_pages"] == 2 and len(p1["items"]) == 2
        assert p2["total"] == 3 and p2["total_pages"] == 2 and len(p2["items"]) == 1
        assert p3["total"] == 3 and p3["items"] == []
        ids_p1 = [i["id"] for i in p1["items"]]
        ids_p2 = [i["id"] for i in p2["items"]]
        assert set(ids_p1).isdisjoint(set(ids_p2))
        assert set(ids_p1) | set(ids_p2) == set(order_ids)
        coll_item = next(i for i in p1["items"] + p2["items"] if i["id"] == order_ids[0])
        assert coll_item["is_group_order"] is True
        assert coll_item["pool_title"] == "Pagination Pool"
