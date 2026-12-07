from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import uuid

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Bid, CropListing, GroupPool, GroupPoolMember, Order


def _register(client: TestClient, phone: str, role: str = "farmer") -> dict:
    res = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": f"Test {role.title()} {phone[-4:]}",
            "phone": phone,
            "password": "StrongPassword@123",
            "role": role,
            "state": "Maharashtra",
            "district": "Nashik",
        },
    )
    assert res.status_code == 201
    return res.json()


def _sample_crop_payload(**overrides) -> dict:
    base = {
        "crop_name": "Onion",
        "category": "Vegetables",
        "variety": "Red Nashik",
        "quantity": "25.000",
        "unit": "quintal",
        "min_price_per_unit": "2150.00",
        "quality_grade": "A",
        "harvest_date": "2026-12-01",
        "available_until": "2026-12-20",
        "description": "Cured Rabi onion in 50kg mesh bags.",
        "state": "Maharashtra",
        "district": "Nashik",
        "latitude": "20.097500",
        "longitude": "74.106500",
        "image_urls": ["https://example.com/onion.jpg"],
        "status": "active",
    }
    base.update(overrides)
    return base


def test_farmer_crop_crud_filters_and_validation(client: TestClient):
    farmer = _register(client, "9833333301", role="farmer")
    headers = {"Authorization": f"Bearer {farmer['access_token']}"}

    # Invalid payload: available_until < harvest_date & bad image URL -> 422
    bad_dates = client.post(
        "/api/v1/crops",
        headers=headers,
        json=_sample_crop_payload(harvest_date="2026-12-10", available_until="2026-12-05"),
    )
    assert bad_dates.status_code == 422

    bad_url = client.post(
        "/api/v1/crops",
        headers=headers,
        json=_sample_crop_payload(image_urls=["ftp://invalid-scheme.test/a.jpg"]),
    )
    assert bad_url.status_code == 422

    # Create active Onion listing
    res_active = client.post("/api/v1/crops", headers=headers, json=_sample_crop_payload())
    assert res_active.status_code == 201
    onion = res_active.json()
    assert onion["crop_name"] == "Onion"
    assert onion["initial_quantity"] == "25.000"
    assert onion["is_demo"] is False

    # Create draft Wheat listing
    res_draft = client.post(
        "/api/v1/crops",
        headers=headers,
        json=_sample_crop_payload(
            crop_name="Wheat",
            category="Grains",
            variety="Lokwan",
            quantity="40.000",
            min_price_per_unit="2700.00",
            status="draft",
        ),
    )
    assert res_draft.status_code == 201
    wheat_id = res_draft.json()["id"]

    # List & filter own crops
    all_my = client.get("/api/v1/crops/my", headers=headers)
    assert all_my.status_code == 200
    assert all_my.json()["total"] == 2

    only_drafts = client.get("/api/v1/crops/my?status=draft", headers=headers)
    assert only_drafts.status_code == 200
    assert only_drafts.json()["total"] == 1
    assert only_drafts.json()["items"][0]["crop_name"] == "Wheat"

    search_onion = client.get("/api/v1/crops/my?q=nashik&category=Vegetables", headers=headers)
    assert search_onion.status_code == 200
    assert search_onion.json()["total"] == 1

    # Update draft Wheat listing
    put_res = client.put(
        f"/api/v1/crops/{wheat_id}",
        headers=headers,
        json=_sample_crop_payload(
            crop_name="Wheat",
            category="Grains",
            variety="Sharbati",
            quantity="45.000",
            min_price_per_unit="2850.00",
        ),
    )
    assert put_res.status_code == 200
    assert put_res.json()["variety"] == "Sharbati"
    assert put_res.json()["quantity"] == "45.000"
    assert put_res.json()["initial_quantity"] == "45.000"

    # Transition draft -> active -> archived (manual) -> draft -> active
    assert (
        client.patch(
            f"/api/v1/crops/{wheat_id}/status",
            headers=headers,
            json={"status": "active"},
        ).json()["status"]
        == "active"
    )
    archived_resp = client.patch(
        f"/api/v1/crops/{wheat_id}/status",
        headers=headers,
        json={"status": "archived"},
    )
    assert archived_resp.status_code == 200
    assert archived_resp.json()["status"] == "archived"
    assert archived_resp.json()["archive_reason"] == "manual"
    assert archived_resp.json()["archived_at"] is not None

    # Direct archived -> active must be rejected
    assert (
        client.patch(
            f"/api/v1/crops/{wheat_id}/status",
            headers=headers,
            json={"status": "active"},
        ).status_code
        == 409
    )

    restored_draft = client.patch(
        f"/api/v1/crops/{wheat_id}/status",
        headers=headers,
        json={"status": "draft"},
    )
    assert restored_draft.status_code == 200
    assert restored_draft.json()["status"] == "draft"
    assert restored_draft.json()["archive_reason"] is None
    assert restored_draft.json()["archived_at"] is None

    republished = client.patch(
        f"/api/v1/crops/{wheat_id}/status",
        headers=headers,
        json={"status": "active"},
    )
    assert republished.status_code == 200
    assert republished.json()["status"] == "active"

    # Unpublish back to draft before deleting unreferenced listing
    assert (
        client.patch(
            f"/api/v1/crops/{wheat_id}/status",
            headers=headers,
            json={"status": "draft"},
        ).status_code
        == 200
    )

    # Delete unreferenced draft listing
    del_res = client.delete(f"/api/v1/crops/{wheat_id}", headers=headers)
    assert del_res.status_code == 200
    assert client.get(f"/api/v1/crops/{wheat_id}", headers=headers).status_code == 404


def test_crop_rbac_and_cross_farmer_ownership_isolation(client: TestClient):
    farmer_a = _register(client, "9833333302", role="farmer")
    farmer_b = _register(client, "9833333303", role="farmer")
    buyer = _register(client, "9833333304", role="buyer")

    headers_a = {"Authorization": f"Bearer {farmer_a['access_token']}"}
    headers_b = {"Authorization": f"Bearer {farmer_b['access_token']}"}
    headers_buyer = {"Authorization": f"Bearer {buyer['access_token']}"}

    # Buyer blocked from farmer crop endpoints -> 403
    assert client.post("/api/v1/crops", headers=headers_buyer, json=_sample_crop_payload()).status_code == 403
    assert client.get("/api/v1/crops/my", headers=headers_buyer).status_code == 403
    assert client.get("/api/v1/crops/dashboard/summary", headers=headers_buyer).status_code == 403

    # Farmer A creates active and draft crops
    active_id = client.post("/api/v1/crops", headers=headers_a, json=_sample_crop_payload()).json()["id"]
    draft_id = client.post(
        "/api/v1/crops",
        headers=headers_a,
        json=_sample_crop_payload(crop_name="Soybean", status="draft"),
    ).json()["id"]

    # Farmer B can view active crop, but NOT Farmer A's private draft
    assert client.get(f"/api/v1/crops/{active_id}", headers=headers_b).status_code == 200
    assert client.get(f"/api/v1/crops/{draft_id}", headers=headers_b).status_code == 403

    # Farmer B cannot update, change status, or delete Farmer A's crop
    assert (
        client.put(
            f"/api/v1/crops/{active_id}", headers=headers_b, json=_sample_crop_payload()
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/v1/crops/{active_id}/status",
            headers=headers_b,
            json={"status": "archived"},
        ).status_code
        == 403
    )
    assert client.delete(f"/api/v1/crops/{active_id}", headers=headers_b).status_code == 403

    # Farmer B's /crops/my shows 0 items
    assert client.get("/api/v1/crops/my", headers=headers_b).json()["total"] == 0


def test_crop_deletion_guards_locked_status_and_dashboard_summary(
    client: TestClient, db_session: Session
):
    farmer = _register(client, "9833333305", role="farmer")
    buyer = _register(client, "9833333306", role="buyer")
    farmer_id = uuid.UUID(farmer["user"]["id"])
    buyer_id = uuid.UUID(buyer["user"]["id"])
    headers = {"Authorization": f"Bearer {farmer['access_token']}"}

    c1 = client.post(
        "/api/v1/crops",
        headers=headers,
        json=_sample_crop_payload(quantity="10.000", min_price_per_unit="2000.00"),
    ).json()
    c2 = client.post(
        "/api/v1/crops",
        headers=headers,
        json=_sample_crop_payload(
            crop_name="Wheat", category="Grains", quantity="5.000", min_price_per_unit="3000.00"
        ),
    ).json()
    client.post(
        "/api/v1/crops",
        headers=headers,
        json=_sample_crop_payload(crop_name="Tomato", status="draft"),
    )

    # Attach an active pending bid to c1 -> blocks delete & archive
    bid = Bid(
        listing_id=uuid.UUID(c1["id"]),
        buyer_id=buyer_id,
        quantity_requested=Decimal("5.000"),
        offered_price_per_unit=Decimal("2100.00"),
        total_amount=Decimal("10500.00"),
        status="pending",
    )
    db_session.add(bid)

    # Attach a completed historical order to c2 -> delete soft-archives c2
    order = Order(
        order_number="MM-TEST-0001",
        buyer_id=buyer_id,
        farmer_id=farmer_id,
        listing_id=uuid.UUID(c2["id"]),
        crop_name="Wheat",
        quantity=Decimal("5.000"),
        unit="quintal",
        agreed_price_per_unit=Decimal("3000.00"),
        total_amount=Decimal("15000.00"),
        delivery_address="Pune Market",
        delivery_district="Pune",
        delivery_state="Maharashtra",
        status="completed",
    )
    db_session.add(order)

    # Add a pool membership for farmer
    pool = GroupPool(
        creator_id=farmer_id,
        title="Test Pool",
        crop_name="Onion",
        category="Vegetables",
        quality_grade="A",
        target_quantity=Decimal("100.000"),
        unit="quintal",
        target_price_per_unit=Decimal("2200.00"),
        state="Maharashtra",
        district="Nashik",
        deadline_at=datetime.now(timezone.utc) + timedelta(days=5),
    )
    db_session.add(pool)
    db_session.flush()
    db_session.add(
        GroupPoolMember(
            pool_id=pool.id,
            farmer_id=farmer_id,
            contributed_quantity=Decimal("10.000"),
            share_percentage=Decimal("10.00"),
            status="joined",
        )
    )
    db_session.commit()

    # c1 has active bid -> delete & archive blocked with 409
    assert client.delete(f"/api/v1/crops/{c1['id']}", headers=headers).status_code == 409
    assert (
        client.patch(
            f"/api/v1/crops/{c1['id']}/status",
            headers=headers,
            json={"status": "archived"},
        ).status_code
        == 409
    )

    # c2 has completed historical order -> delete soft-archives c2 with historical reason
    del_c2 = client.delete(f"/api/v1/crops/{c2['id']}", headers=headers)
    assert del_c2.status_code == 200
    assert "archived" in del_c2.json()["message"].lower()
    c2_after = client.get(f"/api/v1/crops/{c2['id']}", headers=headers).json()
    assert c2_after["status"] == "archived"
    assert c2_after["archive_reason"] == "historical_records"
    assert c2_after["archived_at"] is not None

    # Historical soft-archived crop cannot be restored to draft or active, and order stays intact
    restore_c2 = client.patch(
        f"/api/v1/crops/{c2['id']}/status", headers=headers, json={"status": "draft"}
    )
    assert restore_c2.status_code == 409
    assert restore_c2.json()["code"] == "HISTORICAL_LISTING_LOCKED"
    assert (
        client.patch(
            f"/api/v1/crops/{c2['id']}/status", headers=headers, json={"status": "active"}
        ).status_code
        == 409
    )
    persisted_order = db_session.get(Order, order.id)
    assert persisted_order is not None
    assert persisted_order.listing_id == uuid.UUID(c2["id"])
    assert persisted_order.status == "completed"

    # Locked status 'archived' cannot be edited directly with PUT -> 409
    assert (
        client.put(
            f"/api/v1/crops/{c2['id']}", headers=headers, json=_sample_crop_payload()
        ).status_code
        == 409
    )

    # Verify real dashboard summary aggregates (category_breakdown covers ONLY active crops)
    summary = client.get("/api/v1/crops/dashboard/summary", headers=headers).json()
    assert summary["total_listings"] == 3
    assert summary["active_listings"] == 1
    assert summary["draft_listings"] == 1
    assert summary["archived_or_sold_listings"] == 1
    assert Decimal(summary["estimated_active_value"]) == Decimal("20000.00")
    assert summary["incoming_open_bids"] == 1
    assert summary["active_pool_memberships"] == 1
    assert summary["active_orders_count"] == 0
    assert Decimal(summary["completed_orders_value"]) == Decimal("15000.00")
    assert len(summary["recent_listings"]) == 3
    assert len(summary["category_breakdown"]) == 1
    assert summary["category_breakdown"][0]["category"] == "Vegetables"


def test_historical_bid_pool_and_depleted_quantity_restoration_restrictions(
    client: TestClient, db_session: Session
):
    farmer = _register(client, "9833333307", role="farmer")
    buyer = _register(client, "9833333308", role="buyer")
    farmer_id = uuid.UUID(farmer["user"]["id"])
    buyer_id = uuid.UUID(buyer["user"]["id"])
    headers = {"Authorization": f"Bearer {farmer['access_token']}"}

    # 1. Listing with historical rejected bid -> manual archive records historical_records & locks restore
    bid_crop = client.post("/api/v1/crops", headers=headers, json=_sample_crop_payload()).json()
    db_session.add(
        Bid(
            listing_id=uuid.UUID(bid_crop["id"]),
            buyer_id=buyer_id,
            quantity_requested=Decimal("10.000"),
            offered_price_per_unit=Decimal("1900.00"),
            total_amount=Decimal("19000.00"),
            status="rejected",
        )
    )
    db_session.commit()

    arch_bid_crop = client.patch(
        f"/api/v1/crops/{bid_crop['id']}/status",
        headers=headers,
        json={"status": "archived"},
    )
    assert arch_bid_crop.status_code == 200
    assert arch_bid_crop.json()["archive_reason"] == "historical_records"

    restore_blocked = client.patch(
        f"/api/v1/crops/{bid_crop['id']}/status",
        headers=headers,
        json={"status": "draft"},
    )
    assert restore_blocked.status_code == 409
    assert restore_blocked.json()["code"] == "HISTORICAL_LISTING_LOCKED"

    # 2. Listing with historical withdrawn pool membership -> soft-archive via delete cannot be restored
    pool_crop = client.post(
        "/api/v1/crops",
        headers=headers,
        json=_sample_crop_payload(crop_name="Tomato"),
    ).json()
    pool = GroupPool(
        creator_id=farmer_id,
        title="Historical Pool",
        crop_name="Tomato",
        category="Vegetables",
        quality_grade="A",
        target_quantity=Decimal("100.000"),
        unit="quintal",
        target_price_per_unit=Decimal("1800.00"),
        state="Maharashtra",
        district="Nashik",
        deadline_at=datetime.now(timezone.utc) + timedelta(days=3),
    )
    db_session.add(pool)
    db_session.flush()
    db_session.add(
        GroupPoolMember(
            pool_id=pool.id,
            farmer_id=farmer_id,
            crop_listing_id=uuid.UUID(pool_crop["id"]),
            contributed_quantity=Decimal("10.000"),
            share_percentage=Decimal("10.00"),
            status="withdrawn",
        )
    )
    db_session.commit()

    del_pool_crop = client.delete(f"/api/v1/crops/{pool_crop['id']}", headers=headers)
    assert del_pool_crop.status_code == 200
    assert (
        client.patch(
            f"/api/v1/crops/{pool_crop['id']}/status",
            headers=headers,
            json={"status": "draft"},
        ).status_code
        == 409
    )

    # 3. Quantity depletion blocks restoring archived listing and blocks publishing draft listing
    depleted_archived = client.post(
        "/api/v1/crops",
        headers=headers,
        json=_sample_crop_payload(crop_name="Garlic", status="active"),
    ).json()
    assert (
        client.patch(
            f"/api/v1/crops/{depleted_archived['id']}/status",
            headers=headers,
            json={"status": "archived"},
        ).status_code
        == 200
    )
    depleted_row = db_session.get(CropListing, uuid.UUID(depleted_archived["id"]))
    assert depleted_row is not None
    depleted_row.quantity = Decimal("0.000")
    db_session.commit()

    restore_depleted = client.patch(
        f"/api/v1/crops/{depleted_archived['id']}/status",
        headers=headers,
        json={"status": "draft"},
    )
    assert restore_depleted.status_code == 409
    assert restore_depleted.json()["code"] == "CROP_QUANTITY_DEPLETED"

    depleted_draft = client.post(
        "/api/v1/crops",
        headers=headers,
        json=_sample_crop_payload(crop_name="Turmeric", status="draft"),
    ).json()
    draft_row = db_session.get(CropListing, uuid.UUID(depleted_draft["id"]))
    assert draft_row is not None
    draft_row.quantity = Decimal("0.000")
    db_session.commit()

    publish_depleted = client.patch(
        f"/api/v1/crops/{depleted_draft['id']}/status",
        headers=headers,
        json={"status": "active"},
    )
    assert publish_depleted.status_code == 409
    assert publish_depleted.json()["code"] == "CROP_QUANTITY_DEPLETED"

    # 4. Admin-moderated archived crop cannot be restored by farmer
    mod_crop = client.post(
        "/api/v1/crops",
        headers=headers,
        json=_sample_crop_payload(crop_name="Chilli", status="draft"),
    ).json()
    mod_row = db_session.get(CropListing, uuid.UUID(mod_crop["id"]))
    assert mod_row is not None
    mod_row.status = "archived"
    mod_row.archive_reason = "admin_moderation"
    db_session.commit()

    restore_mod = client.patch(
        f"/api/v1/crops/{mod_crop['id']}/status",
        headers=headers,
        json={"status": "draft"},
    )
    assert restore_mod.status_code == 409
    assert restore_mod.json()["code"] == "MODERATION_ARCHIVED_LOCKED"


def test_dashboard_empty_state_and_active_category_semantics(
    client: TestClient, db_session: Session
):
    farmer = _register(client, "9833333309", role="farmer")
    buyer = _register(client, "9833333310", role="buyer")
    farmer_id = uuid.UUID(farmer["user"]["id"])
    buyer_id = uuid.UUID(buyer["user"]["id"])
    headers = {"Authorization": f"Bearer {farmer['access_token']}"}

    # Empty dashboard must return exact zero values and empty arrays
    empty_summary = client.get("/api/v1/crops/dashboard/summary", headers=headers)
    assert empty_summary.status_code == 200
    empty_data = empty_summary.json()
    assert empty_data["total_listings"] == 0
    assert empty_data["active_listings"] == 0
    assert empty_data["draft_listings"] == 0
    assert empty_data["archived_or_sold_listings"] == 0
    assert Decimal(empty_data["estimated_active_value"]) == Decimal("0.00")
    assert empty_data["incoming_open_bids"] == 0
    assert empty_data["active_pool_memberships"] == 0
    assert empty_data["active_orders_count"] == 0
    assert Decimal(empty_data["completed_orders_value"]) == Decimal("0.00")
    assert empty_data["category_breakdown"] == []
    assert empty_data["recent_listings"] == []

    # Seed listings across active, draft, expired, sold, and archived statuses
    active_veg = client.post(
        "/api/v1/crops",
        headers=headers,
        json=_sample_crop_payload(
            crop_name="Onion", category="Vegetables", quantity="10.000", min_price_per_unit="2000.00"
        ),
    ).json()
    client.post(
        "/api/v1/crops",
        headers=headers,
        json=_sample_crop_payload(
            crop_name="Wheat", category="Grains", quantity="4.000", min_price_per_unit="2500.00"
        ),
    )
    client.post(
        "/api/v1/crops",
        headers=headers,
        json=_sample_crop_payload(
            crop_name="Toor Dal",
            category="Pulses",
            quantity="50.000",
            min_price_per_unit="5000.00",
            status="draft",
        ),
    )
    expired_listing = CropListing(
        farmer_id=farmer_id,
        crop_name="Mango",
        category="Fruits",
        quantity=Decimal("30.000"),
        initial_quantity=Decimal("30.000"),
        unit="quintal",
        min_price_per_unit=Decimal("4000.00"),
        quality_grade="A",
        harvest_date=date(2026, 11, 1),
        state="Maharashtra",
        district="Nashik",
        status="expired",
        is_demo=False,
    )
    sold_listing = CropListing(
        farmer_id=farmer_id,
        crop_name="Turmeric",
        category="Spices",
        quantity=Decimal("10.000"),
        initial_quantity=Decimal("10.000"),
        unit="quintal",
        min_price_per_unit=Decimal("6000.00"),
        quality_grade="A",
        harvest_date=date(2026, 11, 5),
        state="Maharashtra",
        district="Nashik",
        status="sold",
        is_demo=False,
    )
    archived_listing = CropListing(
        farmer_id=farmer_id,
        crop_name="Potato",
        category="Vegetables",
        quantity=Decimal("20.000"),
        initial_quantity=Decimal("20.000"),
        unit="quintal",
        min_price_per_unit=Decimal("1000.00"),
        quality_grade="B",
        harvest_date=date(2026, 11, 6),
        state="Maharashtra",
        district="Nashik",
        status="archived",
        archive_reason="manual",
        archived_at=datetime.now(timezone.utc),
        is_demo=False,
    )
    db_session.add_all([expired_listing, sold_listing, archived_listing])
    db_session.flush()

    # Add open bid (counted), rejected bid (ignored), active order (counted), completed order (summed), cancelled order (ignored)
    db_session.add_all(
        [
            Bid(
                listing_id=uuid.UUID(active_veg["id"]),
                buyer_id=buyer_id,
                quantity_requested=Decimal("5.000"),
                offered_price_per_unit=Decimal("2100.00"),
                total_amount=Decimal("10500.00"),
                status="countered",
            ),
            Bid(
                listing_id=uuid.UUID(active_veg["id"]),
                buyer_id=buyer_id,
                quantity_requested=Decimal("2.000"),
                offered_price_per_unit=Decimal("1800.00"),
                total_amount=Decimal("3600.00"),
                status="rejected",
            ),
            Order(
                order_number="MM-ORD-ACT-1",
                buyer_id=buyer_id,
                farmer_id=farmer_id,
                listing_id=sold_listing.id,
                crop_name="Turmeric",
                quantity=Decimal("5.000"),
                unit="quintal",
                agreed_price_per_unit=Decimal("6000.00"),
                total_amount=Decimal("30000.00"),
                delivery_address="Pune",
                delivery_district="Pune",
                delivery_state="Maharashtra",
                status="in_transit",
            ),
            Order(
                order_number="MM-ORD-CMP-1",
                buyer_id=buyer_id,
                farmer_id=farmer_id,
                listing_id=sold_listing.id,
                crop_name="Turmeric",
                quantity=Decimal("5.000"),
                unit="quintal",
                agreed_price_per_unit=Decimal("6200.00"),
                total_amount=Decimal("31000.00"),
                delivery_address="Mumbai",
                delivery_district="Mumbai",
                delivery_state="Maharashtra",
                status="completed",
            ),
            Order(
                order_number="MM-ORD-CAN-1",
                buyer_id=buyer_id,
                farmer_id=farmer_id,
                listing_id=sold_listing.id,
                crop_name="Turmeric",
                quantity=Decimal("1.000"),
                unit="quintal",
                agreed_price_per_unit=Decimal("5000.00"),
                total_amount=Decimal("5000.00"),
                delivery_address="Nagpur",
                delivery_district="Nagpur",
                delivery_state="Maharashtra",
                status="cancelled",
            ),
        ]
    )
    db_session.commit()

    summary = client.get("/api/v1/crops/dashboard/summary", headers=headers).json()
    assert summary["total_listings"] == 6
    assert summary["active_listings"] == 2
    assert summary["draft_listings"] == 1
    assert summary["archived_or_sold_listings"] == 2
    assert Decimal(summary["estimated_active_value"]) == Decimal("30000.00")
    assert summary["incoming_open_bids"] == 1
    assert summary["active_orders_count"] == 1
    assert Decimal(summary["completed_orders_value"]) == Decimal("31000.00")
    assert len(summary["recent_listings"]) == 5

    # Active-only category breakdown: Grains + Vegetables ONLY (excludes draft Pulses, expired Fruits, sold Spices, archived Vegetables)
    categories = {row["category"]: row for row in summary["category_breakdown"]}
    assert set(categories.keys()) == {"Grains", "Vegetables"}
    assert categories["Grains"]["listing_count"] == 1
    assert Decimal(categories["Grains"]["total_quantity"]) == Decimal("4.000")
    assert Decimal(categories["Grains"]["estimated_value"]) == Decimal("10000.00")
    assert categories["Vegetables"]["listing_count"] == 1
    assert Decimal(categories["Vegetables"]["total_quantity"]) == Decimal("10.000")
    assert Decimal(categories["Vegetables"]["estimated_value"]) == Decimal("20000.00")
    assert sum(Decimal(row["estimated_value"]) for row in summary["category_breakdown"]) == Decimal(
        summary["estimated_active_value"]
    )
