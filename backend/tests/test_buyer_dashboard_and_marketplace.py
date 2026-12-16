from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import json
import uuid

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models import CropListing, FarmerProfile, Mandi, MandiPrice, User


def _register_user(
    client: TestClient,
    phone: str,
    role: str = "farmer",
    full_name: str = "Test User",
    state: str = "Maharashtra",
    district: str = "Nashik",
    business_name: str | None = None,
    business_type: str | None = None,
) -> dict:
    payload: dict = {
        "full_name": full_name,
        "phone": phone,
        "password": "StrongPassword@123",
        "role": role,
        "state": state,
        "district": district,
    }
    if role == "buyer":
        payload["business_name"] = business_name or "Sahyadri Agro Traders"
        payload["business_type"] = business_type or "wholesaler"
    res = client.post("/api/v1/auth/register", json=payload)
    assert res.status_code == 201, res.text
    return res.json()


def _create_crop_api(
    client: TestClient,
    token: str,
    **overrides,
) -> dict:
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
        "description": "Cured onion graded for wholesale buyers.",
        "state": "Maharashtra",
        "district": "Nashik",
        "latitude": "20.097500",
        "longitude": "74.106500",
        "image_urls": ["https://example.com/onion.jpg"],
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


def test_marketplace_eligibility_search_filters_sorting_and_pagination(
    client: TestClient, db_session: Session
):
    farmer1 = _register_user(
        client,
        "9844444401",
        role="farmer",
        full_name="Ramesh Shinde",
        state="Maharashtra",
        district="Nashik",
    )
    farmer2 = _register_user(
        client,
        "9844444402",
        role="farmer",
        full_name="Sunita Deshmukh",
        state="Maharashtra",
        district="Latur",
    )
    inactive_farmer = _register_user(
        client,
        "9844444403",
        role="farmer",
        full_name="Inactive Farmer",
        state="Maharashtra",
        district="Solapur",
    )
    buyer = _register_user(client, "9844444404", role="buyer", full_name="Vikram Traders")

    f1_token = farmer1["access_token"]
    f2_token = farmer2["access_token"]
    buyer_headers = {"Authorization": f"Bearer {buyer['access_token']}"}

    # Unauthenticated access rejected
    assert client.get("/api/v1/marketplace/crops").status_code == 401
    assert client.get("/api/v1/marketplace/categories").status_code == 401

    # Eligible active listings with deterministic distinct timestamps
    onion = _create_crop_api(
        client,
        f1_token,
        crop_name="Onion",
        category="Vegetables",
        quantity="20.000",
        min_price_per_unit="2200.00",
        harvest_date="2026-12-01",
        state="Maharashtra",
        district="Nashik",
    )
    wheat = _create_crop_api(
        client,
        f1_token,
        crop_name="Wheat",
        category="Grains",
        variety="Lokwan",
        quantity="50.000",
        min_price_per_unit="2800.00",
        harvest_date="2026-12-05",
        state="Maharashtra",
        district="Pune",
    )
    soybean = _create_crop_api(
        client,
        f2_token,
        crop_name="Soybean",
        category="Oilseeds",
        variety="JS-335",
        quantity="35.000",
        min_price_per_unit="4600.00",
        harvest_date="2026-12-10",
        state="Maharashtra",
        district="Latur",
    )

    # Adjust created_at deterministically in DB for newest/oldest assertions
    base_time = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)
    db_onion = db_session.get(CropListing, uuid.UUID(onion["id"]))
    db_wheat = db_session.get(CropListing, uuid.UUID(wheat["id"]))
    db_soybean = db_session.get(CropListing, uuid.UUID(soybean["id"]))
    assert db_onion and db_wheat and db_soybean
    db_onion.created_at = base_time
    db_wheat.created_at = base_time + timedelta(hours=1)
    db_soybean.created_at = base_time + timedelta(hours=2)

    # Ineligible listings (draft, archived, sold, expired, reserved, in_pool, depleted, inactive farmer)
    _create_crop_api(client, f1_token, crop_name="Draft Tomato", status="draft")
    arch = _create_crop_api(client, f1_token, crop_name="Archived Potato", status="active")
    client.patch(
        f"/api/v1/crops/{arch['id']}/status",
        headers={"Authorization": f"Bearer {f1_token}"},
        json={"status": "archived"},
    )
    for idx, ineligible_status in enumerate(("sold", "expired", "reserved", "in_pool")):
        db_session.add(
            CropListing(
                farmer_id=uuid.UUID(farmer1["user"]["id"]),
                crop_name=f"Excluded {ineligible_status}",
                category="Vegetables",
                quantity=Decimal("10.000"),
                initial_quantity=Decimal("10.000"),
                unit="quintal",
                min_price_per_unit=Decimal("2000.00"),
                quality_grade="A",
                harvest_date=date(2026, 12, 1),
                state="Maharashtra",
                district="Nashik",
                status=ineligible_status,
                is_demo=False,
            )
        )
    db_session.add(
        CropListing(
            farmer_id=uuid.UUID(farmer1["user"]["id"]),
            crop_name="Depleted Carrot",
            category="Vegetables",
            quantity=Decimal("0.000"),
            initial_quantity=Decimal("10.000"),
            unit="quintal",
            min_price_per_unit=Decimal("1500.00"),
            quality_grade="A",
            harvest_date=date(2026, 12, 1),
            state="Maharashtra",
            district="Nashik",
            status="active",
            is_demo=False,
        )
    )
    _create_crop_api(
        client, inactive_farmer["access_token"], crop_name="Inactive User Crop"
    )
    inactive_user = db_session.get(User, uuid.UUID(inactive_farmer["user"]["id"]))
    assert inactive_user is not None
    inactive_user.is_active = False
    db_session.commit()

    # Only 3 eligible listings appear
    all_res = client.get("/api/v1/marketplace/crops", headers=buyer_headers)
    assert all_res.status_code == 200
    assert all_res.json()["total"] == 3

    # Search (crop name, farmer name, location, whitespace trimming)
    assert (
        client.get("/api/v1/marketplace/crops?search=  sunita  ", headers=buyer_headers).json()["total"]
        == 1
    )
    assert (
        client.get("/api/v1/marketplace/crops?search=latur", headers=buyer_headers).json()["items"][0]["id"]
        == soybean["id"]
    )
    assert client.get("/api/v1/marketplace/crops?search=%20%20%20", headers=buyer_headers).json()["total"] == 3

    # Filters: category, price, quantity, location, harvest date, combined
    assert (
        client.get("/api/v1/marketplace/crops?category=Grains", headers=buyer_headers).json()["items"][0]["id"]
        == wheat["id"]
    )
    assert (
        client.get("/api/v1/marketplace/crops?min_price=2500&max_price=3000", headers=buyer_headers).json()[
            "items"
        ][0]["id"]
        == wheat["id"]
    )
    assert (
        client.get("/api/v1/marketplace/crops?min_quantity=30&max_quantity=40", headers=buyer_headers).json()[
            "items"
        ][0]["id"]
        == soybean["id"]
    )
    assert (
        client.get("/api/v1/marketplace/crops?location=Pune", headers=buyer_headers).json()["items"][0]["id"]
        == wheat["id"]
    )
    assert (
        client.get(
            "/api/v1/marketplace/crops?harvest_from=2026-12-04&harvest_to=2026-12-12",
            headers=buyer_headers,
        ).json()["total"]
        == 2
    )
    assert (
        client.get(
            "/api/v1/marketplace/crops?category=Vegetables&min_price=2000&max_price=2500&location=Nashik",
            headers=buyer_headers,
        ).json()["total"]
        == 1
    )

    # Invalid filter ranges & negative numbers rejected cleanly (422)
    assert (
        client.get("/api/v1/marketplace/crops?min_price=5000&max_price=1000", headers=buyer_headers).status_code
        == 422
    )
    assert (
        client.get(
            "/api/v1/marketplace/crops?min_quantity=100&max_quantity=10", headers=buyer_headers
        ).status_code
        == 422
    )
    assert (
        client.get(
            "/api/v1/marketplace/crops?harvest_from=2026-12-20&harvest_to=2026-12-01",
            headers=buyer_headers,
        ).status_code
        == 422
    )
    assert client.get("/api/v1/marketplace/crops?min_price=-10", headers=buyer_headers).status_code == 422
    assert client.get("/api/v1/marketplace/crops?min_quantity=-1", headers=buyer_headers).status_code == 422

    # Sorting
    newest_ids = [
        item["id"]
        for item in client.get("/api/v1/marketplace/crops?sort_by=newest", headers=buyer_headers).json()[
            "items"
        ]
    ]
    assert newest_ids == [soybean["id"], wheat["id"], onion["id"]]

    oldest_ids = [
        item["id"]
        for item in client.get("/api/v1/marketplace/crops?sort_by=oldest", headers=buyer_headers).json()[
            "items"
        ]
    ]
    assert oldest_ids == [onion["id"], wheat["id"], soybean["id"]]

    price_asc_ids = [
        item["id"]
        for item in client.get("/api/v1/marketplace/crops?sort_by=price_asc", headers=buyer_headers).json()[
            "items"
        ]
    ]
    assert price_asc_ids == [onion["id"], wheat["id"], soybean["id"]]

    price_desc_ids = [
        item["id"]
        for item in client.get("/api/v1/marketplace/crops?sort_by=price_desc", headers=buyer_headers).json()[
            "items"
        ]
    ]
    assert price_desc_ids == [soybean["id"], wheat["id"], onion["id"]]

    qty_desc_ids = [
        item["id"]
        for item in client.get(
            "/api/v1/marketplace/crops?sort_by=quantity_desc", headers=buyer_headers
        ).json()["items"]
    ]
    assert qty_desc_ids == [wheat["id"], soybean["id"], onion["id"]]

    qty_asc_ids = [
        item["id"]
        for item in client.get("/api/v1/marketplace/crops?sort_by=quantity_asc", headers=buyer_headers).json()[
            "items"
        ]
    ]
    assert qty_asc_ids == [onion["id"], soybean["id"], wheat["id"]]

    # Pagination
    p1 = client.get(
        "/api/v1/marketplace/crops?sort_by=oldest&page=1&page_size=2", headers=buyer_headers
    ).json()
    p2 = client.get(
        "/api/v1/marketplace/crops?sort_by=oldest&page=2&page_size=2", headers=buyer_headers
    ).json()
    assert p1["total"] == 3 and p1["total_pages"] == 2 and len(p1["items"]) == 2
    assert p2["total"] == 3 and p2["page"] == 2 and len(p2["items"]) == 1
    assert p1["items"][0]["id"] != p2["items"][0]["id"]
    assert p1["items"][1]["id"] != p2["items"][0]["id"]

    # Categories aggregation
    cats = client.get("/api/v1/marketplace/categories", headers=buyer_headers)
    assert cats.status_code == 200
    cat_map = {c["category"]: c for c in cats.json()}
    assert set(cat_map.keys()) == {"Vegetables", "Grains", "Oilseeds"}
    assert cat_map["Grains"]["listing_count"] == 1
    assert Decimal(cat_map["Grains"]["total_quantity"]) == Decimal("50.000")


def test_marketplace_crop_detail_privacy_benchmarks_and_guards(
    client: TestClient, db_session: Session
):
    farmer = _register_user(
        client,
        "9844444410",
        role="farmer",
        full_name="Prakash Jadhav",
        state="Maharashtra",
        district="Nashik",
    )
    farmer_id = uuid.UUID(farmer["user"]["id"])
    farmer_user = db_session.get(User, farmer_id)
    assert farmer_user is not None
    farmer_user.email = "private.farmer@example.com"
    farmer_user.address = "Secret House No 42"
    fp = db_session.get(FarmerProfile, farmer_id)
    assert fp is not None
    fp.farm_size_acres = Decimal("6.50")
    fp.primary_crops = ["Onion", "Tomato"]
    fp.fpo_name = "Lasalgaon FPO"
    fp.upi_id = "prakash@upi"
    fp.bank_account_last4 = "9876"
    fp.kyc_doc_ref = "AADHAR-SECRET-123"

    mandi = Mandi(
        name="Lasalgaon APMC",
        market_code="MH-LSG",
        state="Maharashtra",
        district="Nashik",
        latitude=Decimal("20.142200"),
        longitude=Decimal("74.239200"),
    )
    db_session.add(mandi)
    db_session.flush()
    db_session.add(
        MandiPrice(
            mandi_id=mandi.id,
            crop_name="Onion",
            category="Vegetables",
            variety="Red",
            min_price=Decimal("1900.00"),
            modal_price=Decimal("2150.00"),
            max_price=Decimal("2450.00"),
            unit="quintal",
            recorded_date=date(2026, 12, 3),
            is_demo=True,
        )
    )
    db_session.commit()

    active_crop = _create_crop_api(client, farmer["access_token"], crop_name="Onion")
    draft_crop = _create_crop_api(
        client, farmer["access_token"], crop_name="Private Wheat", status="draft"
    )
    sold_crop = CropListing(
        farmer_id=farmer_id,
        crop_name="Sold Rice",
        category="Grains",
        quantity=Decimal("10.000"),
        initial_quantity=Decimal("10.000"),
        unit="quintal",
        min_price_per_unit=Decimal("3200.00"),
        quality_grade="A",
        harvest_date=date(2026, 12, 1),
        state="Maharashtra",
        district="Nashik",
        status="sold",
        is_demo=False,
    )
    db_session.add(sold_crop)
    db_session.commit()

    buyer = _register_user(client, "9844444411", role="buyer", full_name="Meera Foods")
    buyer_headers = {"Authorization": f"Bearer {buyer['access_token']}"}

    # Unauthenticated rejected
    assert client.get(f"/api/v1/marketplace/crops/{active_crop['id']}").status_code == 401

    # Valid active detail + safe non-PII + benchmark
    detail_res = client.get(
        f"/api/v1/marketplace/crops/{active_crop['id']}", headers=buyer_headers
    )
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert detail["crop_name"] == "Onion"
    assert detail["farmer"]["display_name"] == "Prakash Jadhav"
    assert detail["farmer"]["farm_name"] == "Lasalgaon FPO"
    assert detail["mandi_benchmark"]["mandi_name"] == "Lasalgaon APMC"
    assert Decimal(detail["mandi_benchmark"]["modal_price"]) == Decimal("2150.00")

    serialized = json.dumps(detail)
    assert "farmer_id" not in detail
    for secret in (
        "9844444410",
        "private.farmer@example.com",
        "Secret House No 42",
        "prakash@upi",
        "9876",
        "AADHAR-SECRET-123",
        str(farmer_id),
        "password_hash",
    ):
        assert secret not in serialized

    # Malformed UUID -> 422, Nonexistent UUID -> 404
    assert client.get("/api/v1/marketplace/crops/not-a-uuid", headers=buyer_headers).status_code == 422
    assert (
        client.get(f"/api/v1/marketplace/crops/{uuid.uuid4()}", headers=buyer_headers).status_code
        == 404
    )

    # Private draft listing -> 403, Sold listing -> 409
    assert (
        client.get(
            f"/api/v1/marketplace/crops/{draft_crop['id']}", headers=buyer_headers
        ).status_code
        == 403
    )
    assert (
        client.get(f"/api/v1/marketplace/crops/{sold_crop.id}", headers=buyer_headers).status_code
        == 409
    )


def test_buyer_dashboard_summary_rbac_and_empty_state(
    client: TestClient, db_session: Session
):
    farmer = _register_user(client, "9844444420", role="farmer", full_name="Ganesh More")
    buyer_a = _register_user(
        client,
        "9844444421",
        role="buyer",
        full_name="Anita Kulkarni",
        business_name="Deccan Procurement Co",
        business_type="processor",
    )
    buyer_b = _register_user(
        client,
        "9844444422",
        role="buyer",
        full_name="Other Buyer",
        business_name="Other Agro LLP",
        business_type="retailer",
    )

    # Unauthenticated & Farmer blocked from buyer dashboard endpoints
    assert client.get("/api/v1/buyer/dashboard/summary").status_code == 401
    assert (
        client.get(
            "/api/v1/buyer/dashboard/summary",
            headers={"Authorization": f"Bearer {farmer['access_token']}"},
        ).status_code
        == 403
    )
    assert (
        client.get(
            "/api/v1/buyer/dashboard/recent-crops",
            headers={"Authorization": f"Bearer {farmer['access_token']}"},
        ).status_code
        == 403
    )

    buyer_a_headers = {"Authorization": f"Bearer {buyer_a['access_token']}"}
    buyer_b_headers = {"Authorization": f"Bearer {buyer_b['access_token']}"}

    # Empty marketplace returns exact zero metrics + buyer profile identity
    empty_res = client.get("/api/v1/buyer/dashboard/summary", headers=buyer_a_headers)
    assert empty_res.status_code == 200
    empty_data = empty_res.json()
    assert empty_data["buyer_name"] == "Anita Kulkarni"
    assert empty_data["business_name"] == "Deccan Procurement Co"
    assert empty_data["business_type"] == "processor"
    assert empty_data["available_crop_listings"] == 0
    assert empty_data["available_crop_categories"] == 0
    assert empty_data["active_farmers"] == 0
    assert Decimal(empty_data["available_crop_quantity"]) == Decimal("0.000")
    assert empty_data["category_breakdown"] == []
    assert empty_data["recent_crops"] == []

    # Add 2 active crops for farmer1, 1 active for farmer2, plus 1 draft & 1 depleted
    farmer2 = _register_user(client, "9844444423", role="farmer", full_name="SanjayKale")
    _create_crop_api(
        client, farmer["access_token"], crop_name="Onion", category="Vegetables", quantity="12.500"
    )
    _create_crop_api(
        client, farmer["access_token"], crop_name="Wheat", category="Grains", quantity="30.000"
    )
    _create_crop_api(
        client, farmer2["access_token"], crop_name="Tomato", category="Vegetables", quantity="7.500"
    )
    _create_crop_api(
        client, farmer["access_token"], crop_name="Draft Millet", category="Grains", status="draft"
    )
    db_session.add(
        CropListing(
            farmer_id=uuid.UUID(farmer["user"]["id"]),
            crop_name="Zero Onion",
            category="Vegetables",
            quantity=Decimal("0.000"),
            initial_quantity=Decimal("5.000"),
            unit="quintal",
            min_price_per_unit=Decimal("2000.00"),
            quality_grade="A",
            harvest_date=date(2026, 12, 1),
            state="Maharashtra",
            district="Nashik",
            status="active",
            is_demo=False,
        )
    )
    db_session.commit()

    populated = client.get("/api/v1/buyer/dashboard/summary", headers=buyer_a_headers).json()
    assert populated["available_crop_listings"] == 3
    assert populated["available_crop_categories"] == 2
    assert populated["active_farmers"] == 2
    assert Decimal(populated["available_crop_quantity"]) == Decimal("50.000")
    assert len(populated["recent_crops"]) == 3
    assert all(c["status"] == "active" for c in populated["recent_crops"])
    assert "9844444420" not in json.dumps(populated)

    # Buyer A profile update persists without touching Buyer B
    upd = client.put(
        "/api/v1/profile/buyer",
        headers=buyer_a_headers,
        json={
            "business_name": "Deccan Fresh Procurement",
            "business_type": "exporter",
            "gst_number": "27AAACD1234E1Z5",
            "mandi_license_no": "MH-LIC-9988",
            "preferred_categories": ["Vegetables", "Oilseeds"],
        },
    )
    assert upd.status_code == 200
    summary_after = client.get("/api/v1/buyer/dashboard/summary", headers=buyer_a_headers).json()
    assert summary_after["business_name"] == "Deccan Fresh Procurement"
    assert summary_after["business_type"] == "exporter"
    assert summary_after["preferred_categories"] == ["Vegetables", "Oilseeds"]

    buyer_b_profile = client.get("/api/v1/profile", headers=buyer_b_headers).json()
    assert buyer_b_profile["buyer_profile"]["business_name"] == "Other Agro LLP"


def test_marketplace_excludes_moderated_and_ineligible_listings(
    client: TestClient, db_session: Session
):
    from app.services import ai_service

    farmer = _register_user(client, "9844444430", role="farmer", full_name="Kiran Pawar")
    inactive_farmer = _register_user(
        client, "9844444431", role="farmer", full_name="Suspended Farmer"
    )
    buyer = _register_user(client, "9844444432", role="buyer", full_name="Sahyadri Buyer")

    inactive_user = db_session.get(User, uuid.UUID(inactive_farmer["user"]["id"]))
    assert inactive_user is not None
    inactive_user.is_active = False
    db_session.commit()

    f_token = farmer["access_token"]
    b_headers = {"Authorization": f"Bearer {buyer['access_token']}"}
    farmer_id = uuid.UUID(farmer["user"]["id"])

    clear_active = _create_crop_api(
        client, f_token, crop_name="Clear Onion", category="Vegetables", quantity="25.000"
    )
    flagged_active = _create_crop_api(
        client, f_token, crop_name="Flagged Onion", category="Vegetables", quantity="15.000"
    )
    under_review_active = _create_crop_api(
        client, f_token, crop_name="Review Wheat", category="Grains", quantity="30.000"
    )
    archived_clear = _create_crop_api(
        client, f_token, crop_name="Archived Tomato", category="Vegetables", quantity="12.000"
    )
    client.patch(
        f"/api/v1/crops/{archived_clear['id']}/status",
        headers={"Authorization": f"Bearer {f_token}"},
        json={"status": "archived"},
    )

    # Mark moderated statuses directly on active listings (simulating admin flag/review actions)
    flagged_row = db_session.get(CropListing, uuid.UUID(flagged_active["id"]))
    review_row = db_session.get(CropListing, uuid.UUID(under_review_active["id"]))
    assert flagged_row is not None and review_row is not None
    flagged_row.moderation_status = "flagged"
    review_row.moderation_status = "under_review"

    db_session.add_all(
        [
            CropListing(
                farmer_id=farmer_id,
                crop_name="Zero Clear Chili",
                category="Spices",
                quantity=Decimal("0.000"),
                initial_quantity=Decimal("10.000"),
                unit="quintal",
                min_price_per_unit=Decimal("8000.00"),
                quality_grade="A",
                harvest_date=date(2026, 12, 1),
                state="Maharashtra",
                district="Nashik",
                status="active",
                moderation_status="clear",
                is_demo=False,
            ),
            CropListing(
                farmer_id=inactive_user.id,
                crop_name="Inactive Seller Onion",
                category="Vegetables",
                quantity=Decimal("40.000"),
                initial_quantity=Decimal("40.000"),
                unit="quintal",
                min_price_per_unit=Decimal("2000.00"),
                quality_grade="A",
                harvest_date=date(2026, 12, 1),
                state="Maharashtra",
                district="Nashik",
                status="active",
                moderation_status="clear",
                is_demo=False,
            ),
        ]
    )
    db_session.commit()

    # Only the single clear + active + >0 quantity + active farmer listing is visible
    mp_res = client.get("/api/v1/marketplace/crops?page=1&page_size=2", headers=b_headers)
    assert mp_res.status_code == 200
    mp_data = mp_res.json()
    assert mp_data["total"] == 1
    assert mp_data["total_pages"] == 1
    assert [item["crop_name"] for item in mp_data["items"]] == ["Clear Onion"]

    # Categories & Buyer Dashboard counts must match cleanly without leaking Grains/Spices
    cat_res = client.get("/api/v1/marketplace/categories", headers=b_headers)
    assert cat_res.status_code == 200
    cats = cat_res.json()
    assert len(cats) == 1
    assert cats[0]["category"] == "Vegetables"
    assert cats[0]["listing_count"] == 1
    assert Decimal(cats[0]["total_quantity"]) == Decimal("25.000")

    dash_res = client.get("/api/v1/buyer/dashboard/summary", headers=b_headers)
    assert dash_res.status_code == 200
    dash = dash_res.json()
    assert dash["available_crop_listings"] == 1
    assert dash["available_crop_categories"] == 1
    assert Decimal(dash["available_crop_quantity"]) == Decimal("25.000")
    assert [c["crop_name"] for c in dash["recent_crops"]] == ["Clear Onion"]

    # Direct detail lookup: clear -> 200; flagged / under_review / archived -> 403
    assert (
        client.get(f"/api/v1/marketplace/crops/{clear_active['id']}", headers=b_headers).status_code
        == 200
    )
    assert (
        client.get(f"/api/v1/marketplace/crops/{flagged_active['id']}", headers=b_headers).status_code
        == 403
    )
    assert (
        client.get(
            f"/api/v1/marketplace/crops/{under_review_active['id']}", headers=b_headers
        ).status_code
        == 403
    )
    assert (
        client.get(
            f"/api/v1/marketplace/crops/{archived_clear['id']}", headers=b_headers
        ).status_code
        == 403
    )

    # AI marketplace search must return the exact same clear listing set
    buyer_user = db_session.get(User, uuid.UUID(buyer["user"]["id"]))
    assert buyer_user is not None
    ai_res, _, _ = ai_service._exec_query_marketplace_listings(db_session, buyer_user, {"limit": 10})
    assert [r["crop_name"] for r in ai_res["records"]] == ["Clear Onion"]


def test_phase_a1_moderation_and_inactive_farmer_guards(
    client: TestClient, db_session: Session
):
    farmer = _register_user(client, "9811112201", role="farmer", full_name="Active Farmer")
    buyer = _register_user(client, "9811112202", role="buyer", full_name="Buyer Viewer")
    f_headers = {"Authorization": f"Bearer {farmer['access_token']}"}
    b_headers = {"Authorization": f"Bearer {buyer['access_token']}"}

    admin_user = User(
        full_name="Moderation Admin",
        phone="9811112299",
        password_hash=hash_password("AdminPass@2026"),
        role="admin",
        preferred_language="en",
        verification_status="verified",
        is_active=True,
        state="Maharashtra",
        district="Pune",
    )
    db_session.add(admin_user)
    db_session.commit()
    admin_login = client.post(
        "/api/v1/auth/login",
        json={"identifier": "9811112299", "password": "AdminPass@2026"},
    )
    assert admin_login.status_code == 200
    a_headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}

    clear_crop = _create_crop_api(client, farmer["access_token"], crop_name="Clear Tomato")
    flagged_crop = _create_crop_api(client, farmer["access_token"], crop_name="Flagged Tomato")
    review_crop = _create_crop_api(client, farmer["access_token"], crop_name="Review Tomato")

    flagged_row = db_session.get(CropListing, uuid.UUID(flagged_crop["id"]))
    review_row = db_session.get(CropListing, uuid.UUID(review_crop["id"]))
    assert flagged_row is not None and review_row is not None
    flagged_row.moderation_status = "flagged"
    review_row.moderation_status = "under_review"
    db_session.commit()

    # 1 & 2. Buyers cannot retrieve flagged or under_review listings directly by UUID
    for blocked_id in (flagged_crop["id"], review_crop["id"]):
        assert client.get(f"/api/v1/crops/{blocked_id}", headers=b_headers).status_code == 403
        assert (
            client.get(f"/api/v1/marketplace/crops/{blocked_id}", headers=b_headers).status_code
            == 403
        )

    # Clear listing remains directly accessible to buyers
    assert client.get(f"/api/v1/crops/{clear_crop['id']}", headers=b_headers).status_code == 200

    # 3. Buyer cannot bid on moderated listings
    for blocked_id in (flagged_crop["id"], review_crop["id"]):
        bid_res = client.post(
            "/api/v1/bids",
            headers=b_headers,
            json={
                "listing_id": blocked_id,
                "offered_price_per_unit": "2100.00",
                "quantity_requested": "5.000",
            },
        )
        assert bid_res.status_code == 409
        assert bid_res.json()["code"] == "LISTING_UNAVAILABLE"

    # 5. Admin can still access moderated listings via direct lookup and admin moderation API
    assert client.get(f"/api/v1/crops/{flagged_crop['id']}", headers=a_headers).status_code == 200
    assert client.get(f"/api/v1/crops/{review_crop['id']}", headers=a_headers).status_code == 200
    admin_crops = client.get("/api/v1/admin/crops?moderation_status=flagged", headers=a_headers)
    assert admin_crops.status_code == 200
    assert [c["id"] for c in admin_crops.json()["items"]] == [flagged_crop["id"]]

    # 4. Inactive farmer cannot receive new bids (nor can buyers inspect their clear listing)
    farmer_row = db_session.get(User, uuid.UUID(farmer["user"]["id"]))
    assert farmer_row is not None
    farmer_row.is_active = False
    db_session.commit()

    assert client.get(f"/api/v1/crops/{clear_crop['id']}", headers=b_headers).status_code == 403
    inactive_bid = client.post(
        "/api/v1/bids",
        headers=b_headers,
        json={
            "listing_id": clear_crop["id"],
            "offered_price_per_unit": "2100.00",
            "quantity_requested": "5.000",
        },
    )
    assert inactive_bid.status_code == 409
    assert inactive_bid.json()["code"] == "LISTING_UNAVAILABLE"
    assert client.get(f"/api/v1/crops/{clear_crop['id']}", headers=f_headers).status_code == 401
