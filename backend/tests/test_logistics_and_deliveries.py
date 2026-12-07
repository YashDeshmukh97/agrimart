from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models import (
    AdminAuditLog,
    CropListing,
    Delivery,
    DeliveryHistory,
    DeliveryProof,
    Notification,
    Order,
    User,
)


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


def _create_admin(db_session: Session, client: TestClient, phone: str = "9810000001") -> dict:
    admin_user = User(
        full_name="Platform Admin",
        phone=phone,
        email="admin-logistics@mandimitra.in",
        password_hash=hash_password("StrongAdmin@123"),
        role="admin",
        state="Maharashtra",
        district="Pune",
        verification_status="verified",
        is_active=True,
    )
    db_session.add(admin_user)
    db_session.commit()
    res = client.post(
        "/api/v1/auth/login",
        json={"identifier": phone, "password": "StrongAdmin@123"},
    )
    assert res.status_code == 200, res.text
    return res.json()


def _create_order(client: TestClient, farmer_tok: str, buyer_tok: str, qty: str = "10.000") -> dict:
    f_hdrs = {"Authorization": f"Bearer {farmer_tok}"}
    b_hdrs = {"Authorization": f"Bearer {buyer_tok}"}
    crop = client.post(
        "/api/v1/crops",
        headers=f_hdrs,
        json={
            "crop_name": "Pomegranate",
            "category": "Fruits",
            "variety": "Bhagwa",
            "quantity": "25.000",
            "unit": "quintal",
            "min_price_per_unit": "4500.00",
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
        json={
            "listing_id": crop["id"],
            "offered_price_per_unit": "4600.00",
            "quantity_requested": qty,
        },
    ).json()
    assert client.post(f"/api/v1/farmer/bids/{bid['id']}/accept", headers=f_hdrs).status_code == 200
    ord_res = client.post(f"/api/v1/orders/from-bid/{bid['id']}", headers=b_hdrs)
    assert ord_res.status_code == 200, ord_res.text
    return ord_res.json()


def test_buyer_pickup_full_lifecycle_security_and_isolation(client: TestClient, db_session: Session):
    farmer = _register(client, "9833330001", role="farmer", full_name="Farmer Pickup")
    buyer = _register(client, "9833330002", role="buyer", full_name="Buyer Pickup")
    other_buyer = _register(client, "9833330003", role="buyer", full_name="Other Buyer")
    f_hdrs = {"Authorization": f"Bearer {farmer['access_token']}"}
    b_hdrs = {"Authorization": f"Bearer {buyer['access_token']}"}
    o_hdrs = {"Authorization": f"Bearer {other_buyer['access_token']}"}

    # Public registration must reject transporter role
    bad_reg = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Rogue Driver",
            "phone": "9833330099",
            "password": "StrongPassword@123",
            "role": "transporter",
            "state": "Maharashtra",
            "district": "Pune",
        },
    )
    assert bad_reg.status_code == 422

    order = _create_order(client, farmer["access_token"], buyer["access_token"], qty="8.000")

    # Unrelated buyer & farmer cannot create buyer delivery
    assert (
        client.post(
            f"/api/v1/orders/{order['id']}/delivery",
            headers=o_hdrs,
            json={"delivery_method": "buyer_pickup"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/orders/{order['id']}/delivery",
            headers=f_hdrs,
            json={"delivery_method": "buyer_pickup"},
        ).status_code
        == 403
    )

    # Past schedule rejected cleanly
    past_dt = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    assert (
        client.post(
            f"/api/v1/orders/{order['id']}/delivery",
            headers=b_hdrs,
            json={"delivery_method": "buyer_pickup", "scheduled_pickup_at": past_dt},
        ).status_code
        == 422
    )

    # Create valid buyer pickup request
    future_pickup = (datetime.now(timezone.utc) + timedelta(hours=6)).isoformat()
    d_res = client.post(
        f"/api/v1/orders/{order['id']}/delivery",
        headers=b_hdrs,
        json={
            "delivery_method": "buyer_pickup",
            "scheduled_pickup_at": future_pickup,
            "delivery_instructions": "Sending mini pickup at noon.",
        },
    )
    assert d_res.status_code == 201, d_res.text
    del_data = d_res.json()
    del_id = del_data["id"]
    assert del_data["delivery_reference"].startswith("DEL-")
    assert del_data["status"] == "requested"
    assert del_data["pickup_address_snapshot"]["district"] == "Nashik"

    # Duplicate active delivery rejected
    assert (
        client.post(
            f"/api/v1/orders/{order['id']}/delivery",
            headers=b_hdrs,
            json={"delivery_method": "buyer_pickup"},
        ).status_code
        == 409
    )

    # Buyer cannot confirm receipt before farmer handover
    assert client.post(f"/api/v1/deliveries/{del_id}/confirm-receipt", headers=b_hdrs).status_code == 409
    # IDOR blocked
    assert client.get(f"/api/v1/deliveries/{del_id}", headers=o_hdrs).status_code == 403

    # Farmer marks ready & records handover (duplicate handover blocked!)
    r_ready = client.post(
        f"/api/v1/farmer/deliveries/{del_id}/ready",
        headers=f_hdrs,
        json={"note": "Crates stacked at farm gate"},
    )
    assert r_ready.status_code == 200
    assert r_ready.json()["status"] == "ready_for_pickup"

    # Farmer phone visibility check: buyer phone masked/hidden in farmer view
    f_view = client.get(f"/api/v1/farmer/deliveries/{del_id}", headers=f_hdrs).json()
    assert f_view["delivery_address_snapshot"]["recipient_phone"] is None

    r_ho = client.post(
        f"/api/v1/farmer/deliveries/{del_id}/handover",
        headers=f_hdrs,
        json={"reference_code": "GATE-HO-01", "note": "Buyer driver loaded crates"},
    )
    assert r_ho.status_code == 200
    assert r_ho.json()["status"] == "picked_up"
    assert client.post(f"/api/v1/farmer/deliveries/{del_id}/handover", headers=f_hdrs).status_code == 409

    # Buyer cannot cancel once picked up
    assert client.post(f"/api/v1/deliveries/{del_id}/cancel", headers=b_hdrs).status_code == 409

    # Buyer confirms receipt -> completed (duplicate completion blocked!) & payment stays 'pending'
    r_comp = client.post(
        f"/api/v1/deliveries/{del_id}/confirm-receipt",
        headers=b_hdrs,
        json={"note": "All crates received intact"},
    )
    assert r_comp.status_code == 200
    assert r_comp.json()["status"] == "completed"
    assert client.post(f"/api/v1/deliveries/{del_id}/confirm-receipt", headers=b_hdrs).status_code == 409

    final_order = client.get(f"/api/v1/orders/{order['id']}", headers=b_hdrs).json()
    assert final_order["status"] == "completed"
    assert final_order["payment_status"] == "pending"  # Never auto-paid by logistics!
    hist = client.get(f"/api/v1/deliveries/{del_id}/history", headers=b_hdrs).json()
    assert [h["new_status"] for h in hist] == ["requested", "ready_for_pickup", "picked_up", "completed"]


def test_transporter_delivery_assignment_proof_attempts_privacy_and_reassignment(
    client: TestClient, db_session: Session
):
    admin = _create_admin(db_session, client, phone="9810000010")
    farmer = _register(client, "9833330011", role="farmer", full_name="Farmer Logistics")
    buyer = _register(client, "9833330012", role="buyer", full_name="Buyer Logistics")
    a_hdrs = {"Authorization": f"Bearer {admin['access_token']}"}
    f_hdrs = {"Authorization": f"Bearer {farmer['access_token']}"}
    b_hdrs = {"Authorization": f"Bearer {buyer['access_token']}"}

    # Buyer saves address and verifies invalid PIN rejection
    bad_addr = client.post(
        "/api/v1/buyer/addresses",
        headers=b_hdrs,
        json={
            "label": "Bad PIN",
            "recipient_name": "Ramesh",
            "recipient_phone": "9833330012",
            "address_line": "Market Yard",
            "city": "Pune",
            "district": "Pune",
            "state": "Maharashtra",
            "postal_code": "0123",
        },
    )
    assert bad_addr.status_code == 422

    addr_res = client.post(
        "/api/v1/buyer/addresses",
        headers=b_hdrs,
        json={
            "label": "Pune APMC Cold Store",
            "recipient_name": "Priya Deshmukh",
            "recipient_phone": "9833330012",
            "address_line": "Gala 14, Market Yard",
            "locality": "Gultekdi",
            "city": "Pune",
            "district": "Pune",
            "state": "Maharashtra",
            "postal_code": "411037",
            "is_default": True,
        },
    )
    assert addr_res.status_code == 201
    addr_id = addr_res.json()["id"]

    order = _create_order(client, farmer["access_token"], buyer["access_token"], qty="12.000")

    # Admin onboards pending transporter + active mismatched region + two eligible active transporters
    assert (
        client.post(
            "/api/v1/admin/transporters",
            headers=b_hdrs,
            json={
                "full_name": "Fake",
                "phone": "9844440000",
                "password": "StrongPassword@123",
                "state": "Maharashtra",
                "district": "Nashik",
                "transport_business_name": "Unauth Logistics",
                "vehicle_type": "mini_truck",
                "vehicle_registration_ref": "MH-15-AA-0001",
            },
        ).status_code
        == 403
    )

    t_pending = client.post(
        "/api/v1/admin/transporters",
        headers=a_hdrs,
        json={
            "full_name": "Pending Driver",
            "phone": "9844440001",
            "password": "StrongPassword@123",
            "state": "Maharashtra",
            "district": "Nashik",
            "transport_business_name": "Pending Haulers",
            "vehicle_type": "mini_truck",
            "vehicle_registration_ref": "MH-15-AB-1001",
            "service_regions": ["Nashik", "Pune"],
            "activate_immediately": False,
        },
    ).json()

    t_other_state = client.post(
        "/api/v1/admin/transporters",
        headers=a_hdrs,
        json={
            "full_name": "Gujarat Driver",
            "phone": "9844440002",
            "password": "StrongPassword@123",
            "state": "Gujarat",
            "district": "Surat",
            "transport_business_name": "Surat Freight",
            "vehicle_type": "heavy_truck",
            "vehicle_registration_ref": "GJ-05-CD-2002",
            "service_regions": ["Surat", "Gujarat"],
            "activate_immediately": True,
        },
    ).json()

    t1 = client.post(
        "/api/v1/admin/transporters",
        headers=a_hdrs,
        json={
            "full_name": "Suresh Transport",
            "phone": "9844440003",
            "password": "StrongPassword@123",
            "state": "Maharashtra",
            "district": "Nashik",
            "transport_business_name": "Sahyadri Cargo",
            "vehicle_type": "pickup_van",
            "vehicle_registration_ref": "MH-15-XY-3003",
            "service_regions": ["Nashik", "Pune"],
            "activate_immediately": True,
        },
    ).json()

    t2 = client.post(
        "/api/v1/admin/transporters",
        headers=a_hdrs,
        json={
            "full_name": "Ganesh Fleet",
            "phone": "9844440004",
            "password": "StrongPassword@123",
            "state": "Maharashtra",
            "district": "Pune",
            "transport_business_name": "Deccan Freight",
            "vehicle_type": "mini_truck",
            "vehicle_registration_ref": "MH-12-ZZ-4004",
            "service_regions": ["Pune", "Maharashtra"],
            "activate_immediately": True,
        },
    ).json()

    t1_login = client.post(
        "/api/v1/auth/login",
        json={"identifier": "9844440003", "password": "StrongPassword@123"},
    ).json()
    t2_login = client.post(
        "/api/v1/auth/login",
        json={"identifier": "9844440004", "password": "StrongPassword@123"},
    ).json()
    t1_hdrs = {"Authorization": f"Bearer {t1_login['access_token']}"}
    t2_hdrs = {"Authorization": f"Bearer {t2_login['access_token']}"}

    # Buyer creates transporter delivery using saved address
    d_res = client.post(
        f"/api/v1/orders/{order['id']}/delivery",
        headers=b_hdrs,
        json={"delivery_method": "transporter_delivery", "address_id": addr_id},
    )
    assert d_res.status_code == 201, d_res.text
    del_id = d_res.json()["id"]
    assert d_res.json()["status"] == "awaiting_transporter"

    # Mutating saved address MUST NOT change existing delivery snapshot!
    client.patch(
        f"/api/v1/buyer/addresses/{addr_id}",
        headers=b_hdrs,
        json={
            "label": "Moved Warehouse",
            "recipient_name": "Changed Name",
            "recipient_phone": "9833330012",
            "address_line": "New Address 999",
            "city": "Mumbai",
            "district": "Mumbai",
            "state": "Maharashtra",
            "postal_code": "400001",
            "is_default": True,
        },
    )
    assert client.get(f"/api/v1/deliveries/{del_id}", headers=b_hdrs).json()["delivery_address_snapshot"]["postal_code"] == "411037"

    # Admin assignment validations: pending transporter -> 409, region mismatch -> 409, non-admin -> 403
    slot_p = (datetime.now(timezone.utc) + timedelta(hours=4)).isoformat()
    slot_d = (datetime.now(timezone.utc) + timedelta(hours=12)).isoformat()
    assert (
        client.post(
            f"/api/v1/admin/deliveries/{del_id}/assign",
            headers=a_hdrs,
            json={"transporter_id": t_pending["user_id"]},
        ).status_code
        == 409
    )
    assert (
        client.post(
            f"/api/v1/admin/deliveries/{del_id}/assign",
            headers=a_hdrs,
            json={"transporter_id": t_other_state["user_id"]},
        ).status_code
        == 409
    )

    # Assign T1 with schedule
    a1 = client.post(
        f"/api/v1/admin/deliveries/{del_id}/assign",
        headers=a_hdrs,
        json={
            "transporter_id": t1["user_id"],
            "scheduled_pickup_at": slot_p,
            "scheduled_delivery_at": slot_d,
        },
    )
    assert a1.status_code == 200
    assert a1.json()["status"] == "pickup_scheduled"

    # T2 cannot view/modify T1's delivery
    assert client.get(f"/api/v1/transporter/deliveries/{del_id}", headers=t2_hdrs).status_code == 403

    # Admin reassigns to T2 cleanly -> T1 loses access, T2 gains access!
    ra = client.post(
        f"/api/v1/admin/deliveries/{del_id}/reassign",
        headers=a_hdrs,
        json={"transporter_id": t2["user_id"], "note": "Closer to Pune dropoff"},
    )
    assert ra.status_code == 200
    assert ra.json()["transporter"]["user_id"] == t2["user_id"]
    assert client.get(f"/api/v1/transporter/deliveries/{del_id}", headers=t1_hdrs).status_code == 403

    # Transporter payload privacy check: agreed bid price/total amount absent!
    t2_detail = client.get(f"/api/v1/transporter/deliveries/{del_id}", headers=t2_hdrs).json()
    assert "agreed_price_per_unit" not in json.dumps(t2_detail)
    assert "payment_status" not in json.dumps(t2_detail)

    # T2 acknowledges -> Farmer marks ready & hands over -> T2 confirms pickup -> in_transit -> attempt -> unsafe proof rejected -> valid proof -> Buyer confirms receipt
    assert client.post(f"/api/v1/transporter/deliveries/{del_id}/acknowledge", headers=t2_hdrs).status_code == 200
    assert client.post(f"/api/v1/farmer/deliveries/{del_id}/ready", headers=f_hdrs).json()["status"] == "ready_for_pickup"
    assert client.post(f"/api/v1/farmer/deliveries/{del_id}/handover", headers=f_hdrs).status_code == 200

    assert client.post(f"/api/v1/transporter/deliveries/{del_id}/pickup", headers=t2_hdrs).json()["status"] == "picked_up"
    # Duplicate pickup confirmation blocked!
    assert client.post(f"/api/v1/transporter/deliveries/{del_id}/pickup", headers=t2_hdrs).status_code == 409

    assert client.post(f"/api/v1/transporter/deliveries/{del_id}/in-transit", headers=t2_hdrs).json()["status"] == "in_transit"
    att = client.post(
        f"/api/v1/transporter/deliveries/{del_id}/attempt",
        headers=t2_hdrs,
        json={"outcome": "attempted_failed", "note": "Market gate closed; retrying morning"},
    )
    assert att.status_code == 200
    assert att.json()["status"] == "delivery_attempted"

    # Reject path-traversal / javascript URI in storage_reference
    bad_proof = client.post(
        f"/api/v1/transporter/deliveries/{del_id}/proof",
        headers=t2_hdrs,
        json={"reference_code": "POD-100", "storage_reference": "../../etc/passwd"},
    )
    assert bad_proof.status_code == 422

    ok_proof = client.post(
        f"/api/v1/transporter/deliveries/{del_id}/proof",
        headers=t2_hdrs,
        json={"reference_code": "POD-PUNE-88", "note": "Signed gate pass"},
    )
    assert ok_proof.status_code == 200
    assert ok_proof.json()["status"] == "delivered"
    # Order stays 'delivered' (NOT completed) until Buyer explicitly confirms receipt!
    assert client.get(f"/api/v1/orders/{order['id']}", headers=b_hdrs).json()["status"] == "delivered"

    comp = client.post(f"/api/v1/deliveries/{del_id}/confirm-receipt", headers=b_hdrs)
    assert comp.status_code == 200
    assert comp.json()["status"] == "completed"
    assert client.get(f"/api/v1/orders/{order['id']}", headers=b_hdrs).json()["status"] == "completed"

    # Admin KPIs & Audit Logs recorded
    summary = client.get("/api/v1/admin/logistics/summary", headers=a_hdrs).json()
    assert summary["completed_deliveries"] == 1
    assert summary["active_transporters"] == 3
    assert summary["pending_transporter_verification"] == 1
    assert len(db_session.scalars(select(AdminAuditLog)).all()) >= 6

    # Suspend T1 -> active refresh token immediately revoked & cannot assign
    susp = client.patch(
        f"/api/v1/admin/transporters/{t1['user_id']}/status",
        headers=a_hdrs,
        json={"account_status": "suspended", "note": "Document expired"},
    )
    assert susp.status_code == 200
    assert (
        client.post(
            "/api/v1/auth/refresh", json={"refresh_token": t1_login["refresh_token"]}
        ).status_code
        == 401
    )


def test_failed_and_cancelled_delivery_never_corrupts_inventory_or_order(
    client: TestClient, db_session: Session
):
    admin = _create_admin(db_session, client, phone="9810000020")
    farmer = _register(client, "9833330021", role="farmer", full_name="Farmer Edge")
    buyer = _register(client, "9833330022", role="buyer", full_name="Buyer Edge")
    a_hdrs = {"Authorization": f"Bearer {admin['access_token']}"}
    f_hdrs = {"Authorization": f"Bearer {farmer['access_token']}"}
    b_hdrs = {"Authorization": f"Bearer {buyer['access_token']}"}

    t = client.post(
        "/api/v1/admin/transporters",
        headers=a_hdrs,
        json={
            "full_name": "Edge Transporter",
            "phone": "9844440021",
            "password": "StrongPassword@123",
            "state": "Maharashtra",
            "district": "Nashik",
            "transport_business_name": "Edge Cargo",
            "vehicle_type": "tempo",
            "vehicle_registration_ref": "MH-15-ED-9000",
            "service_regions": ["Nashik", "Maharashtra"],
            "activate_immediately": True,
        },
    ).json()
    t_hdrs = {
        "Authorization": f"Bearer {client.post('/api/v1/auth/login', json={'identifier': '9844440021', 'password': 'StrongPassword@123'}).json()['access_token']}"
    }

    order = _create_order(client, farmer["access_token"], buyer["access_token"], qty="5.000")
    listing_id = uuid.UUID(order["listing_id"])
    assert db_session.get(CropListing, listing_id).quantity == Decimal("20.000")

    # 1. Cancel delivery request -> crop inventory MUST stay 20.000 (not restored!) & buyer can create new delivery!
    d1 = client.post(
        f"/api/v1/orders/{order['id']}/delivery",
        headers=b_hdrs,
        json={"delivery_method": "buyer_pickup"},
    ).json()
    c1 = client.post(
        f"/api/v1/deliveries/{d1['id']}/cancel",
        headers=b_hdrs,
        json={"reason": "Switching to transporter delivery"},
    )
    assert c1.status_code == 200
    assert c1.json()["status"] == "cancelled"
    assert db_session.get(CropListing, listing_id).quantity == Decimal("20.000")

    # 2. New transporter delivery fails permanently -> parent Order MUST NOT cancel, and history preserved!
    d2 = client.post(
        f"/api/v1/orders/{order['id']}/delivery",
        headers=b_hdrs,
        json={
            "delivery_method": "transporter_delivery",
            "address": {
                "label": "Yard 1",
                "recipient_name": "Buyer Edge",
                "recipient_phone": "9833330022",
                "address_line": "APMC Gate 2",
                "city": "Nashik",
                "district": "Nashik",
                "state": "Maharashtra",
                "postal_code": "422003",
            },
        },
    ).json()
    client.post(f"/api/v1/admin/deliveries/{d2['id']}/assign", headers=a_hdrs, json={"transporter_id": t["user_id"]})
    client.post(f"/api/v1/farmer/deliveries/{d2['id']}/ready", headers=f_hdrs)
    client.post(f"/api/v1/transporter/deliveries/{d2['id']}/pickup", headers=t_hdrs)
    client.post(f"/api/v1/transporter/deliveries/{d2['id']}/in-transit", headers=t_hdrs)
    f_res = client.post(
        f"/api/v1/transporter/deliveries/{d2['id']}/attempt",
        headers=t_hdrs,
        json={"outcome": "permanently_failed", "note": "Road blocked / buyer unreachable"},
    )
    assert f_res.status_code == 200
    assert f_res.json()["status"] == "failed"

    # Order stays active (dispatched, NOT cancelled!), inventory stays 20.000
    ord_after = client.get(f"/api/v1/orders/{order['id']}", headers=b_hdrs).json()
    assert ord_after["status"] == "dispatched"
    assert db_session.get(CropListing, listing_id).quantity == Decimal("20.000")

    # Previous cancelled + failed deliveries preserved cleanly while allowing retry
    d3 = client.post(
        f"/api/v1/orders/{order['id']}/delivery",
        headers=b_hdrs,
        json={"delivery_method": "buyer_pickup"},
    )
    assert d3.status_code == 201
    assert (
        len(
            db_session.scalars(
                select(Delivery).where(Delivery.order_id == uuid.UUID(order["id"]))
            ).all()
        )
        == 3
    )
