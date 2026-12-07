from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import json
import uuid

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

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
