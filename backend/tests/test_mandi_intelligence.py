from datetime import date, timedelta
from decimal import Decimal
import io
import json
import uuid

from fastapi.testclient import TestClient
import httpx
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import create_access_token, hash_password
from app.models import Mandi, MandiPrice, User
from app.services import mandi_service


def _register_user(client: TestClient, phone: str, role: str = "farmer") -> dict:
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
    assert res.status_code == 201, res.text
    return res.json()


def _create_admin_headers(db_session: Session, phone: str = "9890000101") -> dict[str, str]:
    admin = User(
        full_name="D1 Test Admin",
        phone=phone,
        password_hash=hash_password("StrongAdmin@123"),
        role="admin",
        verification_status="verified",
        is_active=True,
        state="Maharashtra",
        district="Pune",
    )
    db_session.add(admin)
    db_session.commit()
    db_session.refresh(admin)
    token = create_access_token(subject=str(admin.id), role="admin")
    return {"Authorization": f"Bearer {token}"}


def test_mandi_directory_rbac_filters_and_price_freshness(
    client: TestClient, db_session: Session
):
    farmer = _register_user(client, "9855500001", role="farmer")
    farmer_headers = {"Authorization": f"Bearer {farmer['access_token']}"}
    admin_headers = _create_admin_headers(db_session, "9890000102")

    # Empty state returns honest UNAVAILABLE summary without fabricated prices
    empty_summary = client.get("/api/v1/mandi-prices/summary")
    assert empty_summary.status_code == 200
    assert empty_summary.json()["freshness_status"] == "UNAVAILABLE"
    assert empty_summary.json()["latest_prices"] == []
    assert empty_summary.json()["trend"] == []

    # Farmer cannot create mandi or manual prices -> 403
    assert (
        client.post(
            "/api/v1/admin/mandis",
            headers=farmer_headers,
            json={"name": "Unauthorized APMC", "state": "Maharashtra", "district": "Nashik"},
        ).status_code
        == 403
    )

    # Admin creates two mandis
    m1 = client.post(
        "/api/v1/admin/mandis",
        headers=admin_headers,
        json={
            "name": "Lasalgaon APMC",
            "market_code": "MH-LSG",
            "state": "Maharashtra",
            "district": "Nashik",
        },
    )
    assert m1.status_code == 201, m1.text
    mandi1 = m1.json()

    m2 = client.post(
        "/api/v1/admin/mandis",
        headers=admin_headers,
        json={
            "name": "Pune Gultekdi",
            "market_code": "MH-PUN",
            "state": "Maharashtra",
            "district": "Pune",
        },
    )
    assert m2.status_code == 201, m2.text
    mandi2 = m2.json()

    # Duplicate code rejected -> 409
    assert (
        client.post(
            "/api/v1/admin/mandis",
            headers=admin_headers,
            json={
                "name": "Duplicate Code APMC",
                "market_code": "MH-LSG",
                "state": "Maharashtra",
                "district": "Nashik",
            },
        ).status_code
        == 409
    )

    # Search, district filter, and pagination on GET /api/v1/mandis
    list_res = client.get("/api/v1/mandis?district=Nashik&page=1&page_size=10")
    assert list_res.status_code == 200
    assert list_res.json()["total"] == 1
    assert list_res.json()["items"][0]["name"] == "Lasalgaon APMC"

    # Invalid price ordering & future date rejected -> 422
    today = date.today()
    bad_order = client.post(
        "/api/v1/admin/mandi-prices",
        headers=admin_headers,
        json={
            "mandi_id": mandi1["id"],
            "crop_name": "Onion",
            "category": "Vegetables",
            "min_price": "2400.00",
            "modal_price": "2100.00",
            "max_price": "2600.00",
            "recorded_date": today.isoformat(),
            "confirmed_verified": True,
        },
    )
    assert bad_order.status_code == 422

    future_res = client.post(
        "/api/v1/admin/mandi-prices",
        headers=admin_headers,
        json={
            "mandi_id": mandi1["id"],
            "crop_name": "Onion",
            "category": "Vegetables",
            "min_price": "1900.00",
            "modal_price": "2100.00",
            "max_price": "2400.00",
            "recorded_date": (today + timedelta(days=2)).isoformat(),
            "confirmed_verified": True,
        },
    )
    assert future_res.status_code == 422

    # Insert FRESH (today), RECENT (4 days ago), STALE (10 days ago), and DEMO (today, confirmed_verified=False)
    fresh_res = client.post(
        "/api/v1/admin/mandi-prices",
        headers=admin_headers,
        json={
            "mandi_id": mandi1["id"],
            "crop_name": "Onion",
            "category": "Vegetables",
            "variety": "Red Nashik",
            "min_price": "2000.00",
            "modal_price": "2250.00",
            "max_price": "2500.00",
            "recorded_date": today.isoformat(),
            "confirmed_verified": True,
        },
    )
    assert fresh_res.status_code == 201
    assert fresh_res.json()["freshness_status"] == "FRESH"
    assert fresh_res.json()["is_demo"] is False

    # Older verified entry for SAME mandi+crop+variety is rejected -> 409
    older_res = client.post(
        "/api/v1/admin/mandi-prices",
        headers=admin_headers,
        json={
            "mandi_id": mandi1["id"],
            "crop_name": "Onion",
            "category": "Vegetables",
            "variety": "Red Nashik",
            "min_price": "1800.00",
            "modal_price": "2000.00",
            "max_price": "2200.00",
            "recorded_date": (today - timedelta(days=5)).isoformat(),
            "confirmed_verified": True,
        },
    )
    assert older_res.status_code == 409

    # Insert RECENT & STALE for Pune & a DEMO entry cleanly
    assert (
        client.post(
            "/api/v1/admin/mandi-prices",
            headers=admin_headers,
            json={
                "mandi_id": mandi2["id"],
                "crop_name": "Onion",
                "category": "Vegetables",
                "variety": "Pune Red",
                "min_price": "2100.00",
                "modal_price": "2300.00",
                "max_price": "2550.00",
                "recorded_date": (today - timedelta(days=4)).isoformat(),
                "confirmed_verified": True,
            },
        ).status_code
        == 201
    )
    stale_crop = client.post(
        "/api/v1/admin/mandi-prices",
        headers=admin_headers,
        json={
            "mandi_id": mandi2["id"],
            "crop_name": "Wheat",
            "category": "Grains",
            "variety": "Lokwan",
            "min_price": "2400.00",
            "modal_price": "2550.00",
            "max_price": "2700.00",
            "recorded_date": (today - timedelta(days=12)).isoformat(),
            "confirmed_verified": True,
        },
    )
    assert stale_crop.status_code == 201
    assert stale_crop.json()["freshness_status"] == "STALE"

    demo_entry = client.post(
        "/api/v1/admin/mandi-prices",
        headers=admin_headers,
        json={
            "mandi_id": mandi1["id"],
            "crop_name": "Tomato",
            "category": "Vegetables",
            "variety": "Hybrid",
            "min_price": "1200.00",
            "modal_price": "1400.00",
            "max_price": "1600.00",
            "recorded_date": today.isoformat(),
            "confirmed_verified": False,
        },
    )
    assert demo_entry.status_code == 201
    assert demo_entry.json()["is_demo"] is True
    assert demo_entry.json()["freshness_status"] == "DEMO"

    # Filter verified-only vs freshness filters & sorting
    verified_only = client.get("/api/v1/mandi-prices?include_demo=false&sort_by=modal_desc")
    assert verified_only.status_code == 200
    assert verified_only.json()["total"] == 3
    assert all(item["is_demo"] is False for item in verified_only.json()["items"])

    recent_only = client.get("/api/v1/mandi-prices?freshness=RECENT")
    assert recent_only.status_code == 200
    assert recent_only.json()["total"] == 1
    assert recent_only.json()["items"][0]["freshness_status"] == "RECENT"


def test_price_alert_crud_and_cross_user_isolation(client: TestClient, db_session: Session):
    farmer_a = _register_user(client, "9855500011", role="farmer")
    farmer_b = _register_user(client, "9855500012", role="farmer")
    headers_a = {"Authorization": f"Bearer {farmer_a['access_token']}"}
    headers_b = {"Authorization": f"Bearer {farmer_b['access_token']}"}

    # Unauthenticated blocked
    assert client.get("/api/v1/price-alerts").status_code == 401

    mandi = Mandi(name="Pimpalgaon APMC", state="Maharashtra", district="Nashik")
    db_session.add(mandi)
    db_session.commit()
    db_session.refresh(mandi)

    # Nonexistent mandi rejected -> 404
    assert (
        client.post(
            "/api/v1/price-alerts",
            headers=headers_a,
            json={
                "mandi_id": str(uuid.uuid4()),
                "crop_name": "Onion",
                "target_price": "2500.00",
                "condition": "above",
            },
        ).status_code
        == 404
    )

    created = client.post(
        "/api/v1/price-alerts",
        headers=headers_a,
        json={
            "mandi_id": str(mandi.id),
            "crop_name": "Onion",
            "variety": "Red",
            "target_price": "2500.00",
            "condition": "above",
            "note": "Sell 20 quintals when modal crosses 2500",
        },
    )
    assert created.status_code == 201, created.text
    alert = created.json()
    assert alert["mandi_name"] == "Pimpalgaon APMC"
    assert alert["is_active"] is True

    listed_a = client.get("/api/v1/price-alerts", headers=headers_a)
    assert listed_a.status_code == 200
    assert listed_a.json()["auto_trigger_active"] is False
    assert "not active yet" in listed_a.json()["trigger_status_note"].lower()
    assert len(listed_a.json()["items"]) == 1

    # Farmer B cannot view, toggle, or delete Farmer A's alert
    assert len(client.get("/api/v1/price-alerts", headers=headers_b).json()["items"]) == 0
    assert (
        client.patch(
            f"/api/v1/price-alerts/{alert['id']}",
            headers=headers_b,
            json={"is_active": False},
        ).status_code
        == 403
    )
    assert (
        client.delete(f"/api/v1/price-alerts/{alert['id']}", headers=headers_b).status_code
        == 403
    )

    # Farmer A toggles off and deletes cleanly
    toggled = client.patch(
        f"/api/v1/price-alerts/{alert['id']}",
        headers=headers_a,
        json={"is_active": False, "target_price": "2650.00"},
    )
    assert toggled.status_code == 200
    assert toggled.json()["is_active"] is False
    assert Decimal(toggled.json()["target_price"]) == Decimal("2650.00")

    assert client.delete(f"/api/v1/price-alerts/{alert['id']}", headers=headers_a).status_code == 204
    assert len(client.get("/api/v1/price-alerts", headers=headers_a).json()["items"]) == 0


def test_admin_csv_dry_run_transaction_safety_and_commit(
    client: TestClient, db_session: Session
):
    admin_headers = _create_admin_headers(db_session, "9890000103")
    today_iso = date.today().isoformat()

    # Invalid CSV with one broken price row -> commit=false & zero partial inserts
    bad_csv = (
        "mandi_name,state,district,crop_name,category,variety,min_price,modal_price,max_price,unit,recorded_date\n"
        f"Lasalgaon APMC,Maharashtra,Nashik,Onion,Vegetables,Red,1900,2200,2500,quintal,{today_iso}\n"
        f"Pune APMC,Maharashtra,Pune,Tomato,Vegetables,Hybrid,2000,1500,1800,quintal,{today_iso}\n"
    ).encode("utf-8")

    bad_res = client.post(
        "/api/v1/admin/mandi-prices/import-csv",
        headers=admin_headers,
        data={"dry_run": "false", "confirmed_verified": "true"},
        files={"file": ("prices.csv", io.BytesIO(bad_csv), "text/csv")},
    )
    assert bad_res.status_code == 200, bad_res.text
    bad_summary = bad_res.json()
    assert bad_summary["error_count"] == 1
    assert bad_summary["inserted_count"] == 0
    assert client.get("/api/v1/mandi-prices").json()["total"] == 0

    # Dry-run on valid CSV -> zero inserts
    good_csv = (
        "mandi_name,state,district,crop_name,category,variety,min_price,modal_price,max_price,unit,recorded_date\n"
        f"Lasalgaon APMC,Maharashtra,Nashik,Onion,Vegetables,Red,1900,2200,2500,quintal,{today_iso}\n"
        f"Lasalgaon APMC,Maharashtra,Nashik,Onion,Vegetables,Red,1900,2200,2500,quintal,{today_iso}\n"
        f"Solapur APMC,Maharashtra,Solapur,Soybean,Oilseeds,JS-335,4300,4550,4700,quintal,{today_iso}\n"
    ).encode("utf-8")

    dry_res = client.post(
        "/api/v1/admin/mandi-prices/import-csv",
        headers=admin_headers,
        data={"dry_run": "true", "confirmed_verified": "true"},
        files={"file": ("prices.csv", io.BytesIO(good_csv), "text/csv")},
    )
    assert dry_res.status_code == 200
    assert dry_res.json()["dry_run"] is True
    assert dry_res.json()["valid_rows"] == 2
    assert dry_res.json()["skipped_duplicate_count"] == 1
    assert client.get("/api/v1/mandi-prices").json()["total"] == 0

    # Actual commit -> 2 inserted cleanly as verified admin_csv_import records
    commit_res = client.post(
        "/api/v1/admin/mandi-prices/import-csv",
        headers=admin_headers,
        data={"dry_run": "false", "confirmed_verified": "true"},
        files={"file": ("prices.csv", io.BytesIO(good_csv), "text/csv")},
    )
    assert commit_res.status_code == 200
    committed = commit_res.json()
    assert committed["inserted_count"] == 2
    assert committed["skipped_duplicate_count"] == 1
    assert committed["error_count"] == 0

    stored = client.get("/api/v1/mandi-prices?include_demo=false").json()
    assert stored["total"] == 2
    assert all(row["source"] == "admin_csv_import" and row["is_demo"] is False for row in stored["items"])


def test_data_gov_sync_missing_key_errors_and_idempotency(
    client: TestClient, db_session: Session, monkeypatch
):
    admin_headers = _create_admin_headers(db_session, "9890000104")

    # Missing key -> 503 fail closed
    monkeypatch.setattr(settings, "DATA_GOV_API_KEY", "")
    missing_res = client.post(
        "/api/v1/admin/mandi-prices/sync-data-gov",
        headers=admin_headers,
        json={"state": "Maharashtra"},
    )
    assert missing_res.status_code == 503
    assert missing_res.json()["code"] == "DATA_GOV_NOT_CONFIGURED"

    monkeypatch.setattr(settings, "DATA_GOV_API_KEY", "dummy-data-gov-key-secret")
    monkeypatch.setattr(settings, "DATA_GOV_MAX_RETRIES", 0)

    # Timeout -> 504 (via real _fetch_data_gov_page + httpx.Client mock)
    class _TimeoutHttpClient:
        def __init__(self, **_kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def get(self, *_args, **_kwargs):
            raise httpx.ReadTimeout("Upstream read timeout")

    monkeypatch.setattr(mandi_service.httpx, "Client", _TimeoutHttpClient)
    timeout_res = client.post(
        "/api/v1/admin/mandi-prices/sync-data-gov",
        headers=admin_headers,
        json={"state": "Maharashtra"},
    )
    assert timeout_res.status_code == 504
    assert timeout_res.json()["code"] == "DATA_GOV_TIMEOUT"

    # Malformed upstream JSON -> 502 (via real _fetch_data_gov_page)
    class _MalformedHttpClient:
        def __init__(self, **_kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def get(self, *_args, **_kwargs):
            return httpx.Response(200, json={"unexpected": "shape"})

    monkeypatch.setattr(mandi_service.httpx, "Client", _MalformedHttpClient)
    bad_shape_res = client.post(
        "/api/v1/admin/mandi-prices/sync-data-gov",
        headers=admin_headers,
        json={"state": "Maharashtra"},
    )
    assert bad_shape_res.status_code == 502
    assert bad_shape_res.json()["code"] == "DATA_GOV_MALFORMED_RESPONSE"

    today_str = date.today().strftime("%d/%m/%Y")
    older_str = (date.today() - timedelta(days=4)).strftime("%d/%m/%Y")

    sample_records = [
        {
            "state": "Maharashtra",
            "district": "Nashik",
            "market": "Lasalgaon(Niphad)",
            "commodity": "Onion",
            "variety": "Red",
            "arrival_date": today_str,
            "min_price": "1950",
            "modal_price": "2220",
            "max_price": "2490",
        },
        {
            "state": "Maharashtra",
            "district": "Nashik",
            "market": "Lasalgaon(Niphad)",
            "commodity": "Onion",
            "variety": "Red",
            "arrival_date": older_str,
            "min_price": "1700",
            "modal_price": "1850",
            "max_price": "2000",
        },
        {
            "state": "Maharashtra",
            "district": "Pune",
            "market": "Pune",
            "commodity": "Wheat",
            "variety": "Lokwan",
            "arrival_date": today_str,
            "min_price": "3000",
            "modal_price": "2500",  # invalid order -> skipped_invalid
            "max_price": "3200",
        },
    ]

    class _SuccessHttpClient:
        def __init__(self, **_kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def get(self, *_args, **_kwargs):
            return httpx.Response(200, json={"records": sample_records})

    monkeypatch.setattr(mandi_service.httpx, "Client", _SuccessHttpClient)

    sync1 = client.post(
        "/api/v1/admin/mandi-prices/sync-data-gov",
        headers=admin_headers,
        json={"state": "Maharashtra", "max_pages": 1, "page_limit": 50},
    )
    assert sync1.status_code == 200, sync1.text
    s1 = sync1.json()
    assert s1["inserted_count"] == 1
    assert s1["skipped_older_count"] == 1
    assert s1["skipped_invalid_count"] == 1
    assert s1["source"] == "data_gov_agmarknet"
    assert "dummy-data-gov-key-secret" not in json.dumps(s1)

    # Idempotent repeat run -> zero duplicate inserts
    sync2 = client.post(
        "/api/v1/admin/mandi-prices/sync-data-gov",
        headers=admin_headers,
        json={"state": "Maharashtra", "max_pages": 1, "page_limit": 50},
    )
    assert sync2.status_code == 200
    s2 = sync2.json()
    assert s2["inserted_count"] == 0
    assert s2["skipped_duplicate_count"] == 1
    assert s2["skipped_older_count"] == 1
    assert s2["skipped_invalid_count"] == 1


def test_crop_detail_prefers_verified_benchmark_over_demo_and_no_fake_fallback(
    client: TestClient, db_session: Session
):
    farmer = _register_user(client, "9855500021", role="farmer")
    buyer = _register_user(client, "9855500022", role="buyer")
    f_headers = {"Authorization": f"Bearer {farmer['access_token']}"}
    b_headers = {"Authorization": f"Bearer {buyer['access_token']}"}

    crop = client.post(
        "/api/v1/crops",
        headers=f_headers,
        json={
            "crop_name": "Onion",
            "category": "Vegetables",
            "variety": "Red",
            "quantity": "15.000",
            "unit": "quintal",
            "min_price_per_unit": "2200.00",
            "quality_grade": "A",
            "harvest_date": date.today().isoformat(),
            "state": "Maharashtra",
            "district": "Nashik",
            "status": "active",
        },
    ).json()

    # Without mandi records -> benchmark must be None (no fake fallback)
    no_bench = client.get(f"/api/v1/marketplace/crops/{crop['id']}", headers=b_headers).json()
    assert no_bench["mandi_benchmark"] is None

    # Seed both a newer DEMO record and a verified FRESH record -> verified must win
    mandi = Mandi(name="Lasalgaon APMC", state="Maharashtra", district="Nashik")
    db_session.add(mandi)
    db_session.flush()
    db_session.add_all(
        [
            MandiPrice(
                mandi_id=mandi.id,
                crop_name="Onion",
                category="Vegetables",
                variety="DemoRed",
                min_price=Decimal("1000.00"),
                modal_price=Decimal("1100.00"),
                max_price=Decimal("1200.00"),
                recorded_date=date.today(),
                source="demo_seed",
                is_demo=True,
            ),
            MandiPrice(
                mandi_id=mandi.id,
                crop_name="Onion",
                category="Vegetables",
                variety="Red",
                min_price=Decimal("2050.00"),
                modal_price=Decimal("2280.00"),
                max_price=Decimal("2510.00"),
                recorded_date=date.today() - timedelta(days=1),
                source="data_gov_agmarknet",
                is_demo=False,
            ),
        ]
    )
    db_session.commit()

    with_bench = client.get(f"/api/v1/marketplace/crops/{crop['id']}", headers=b_headers).json()
    bench = with_bench["mandi_benchmark"]
    assert bench is not None
    assert bench["is_demo"] is False
    assert bench["source"] == "data_gov_agmarknet"
    assert bench["freshness_status"] == "FRESH"
    assert Decimal(bench["modal_price"]) == Decimal("2280.00")
