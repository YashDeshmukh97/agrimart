from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import json
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, select, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker

from app.core.security import hash_password
from app.models import Base, Bid, BuyerProfile, CropListing, FarmerProfile, Order, User
from app.services import demand_service


def _create_user(
    db: Session,
    *,
    phone: str,
    full_name: str,
    role: str,
    state: str = "Maharashtra",
    district: str = "Nashik",
    is_active: bool = True,
) -> User:
    u = User(
        full_name=full_name,
        phone=phone,
        email=f"{role}_{phone}@agrimart.test",
        password_hash=hash_password("StrongPassword@123"),
        role=role,
        state=state,
        district=district,
        verification_status="verified",
        is_active=is_active,
    )
    db.add(u)
    db.flush()
    return u


def _auth_header(client: TestClient, phone: str) -> dict[str, str]:
    res = client.post(
        "/api/v1/auth/login",
        json={"identifier": phone, "password": "StrongPassword@123"},
    )
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_demand_rbac_empty_state_and_validation(client: TestClient, db_session: Session):
    # Unauthenticated -> 401
    assert client.get("/api/v1/demand/insights").status_code == 401
    assert client.get("/api/v1/demand/summary").status_code == 401

    _create_user(db_session, phone="9850000001", full_name="Farmer Empty", role="farmer")
    _create_user(db_session, phone="9850000002", full_name="Buyer Blocked", role="buyer")
    _create_user(db_session, phone="9850000003", full_name="Transporter Blocked", role="transporter")
    _create_user(db_session, phone="9850000004", full_name="Admin Allowed", role="admin")
    db_session.commit()

    f_hdr = _auth_header(client, "9850000001")
    b_hdr = _auth_header(client, "9850000002")
    t_hdr = _auth_header(client, "9850000003")
    a_hdr = _auth_header(client, "9850000004")

    assert client.get("/api/v1/demand/insights", headers=b_hdr).status_code == 403
    assert client.get("/api/v1/demand/insights", headers=t_hdr).status_code == 403
    assert client.get("/api/v1/demand/summary", headers=b_hdr).status_code == 403
    assert client.get("/api/v1/demand/summary", headers=a_hdr).status_code == 200

    # Empty dataset: honest data_sufficient=False and zero counts
    res = client.get("/api/v1/demand/insights", headers=f_hdr)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["overview"]["data_sufficient"] is False
    assert body["overview"]["open_bid_count"] == 0
    assert body["overview"]["confirmed_order_count"] == 0
    assert body["overview"]["qualifying_active_buyers"] == 0
    assert body["overview"]["registered_buyers_count"] == 1
    assert body["crop_demands"]["total"] == 0
    assert body["crop_demands"]["items"] == []
    assert body["recent_activity"] == []

    # Invalid date range -> 422
    bad_range = client.get(
        "/api/v1/demand/insights",
        headers=f_hdr,
        params={"date_from": "2026-12-10", "date_to": "2026-12-01"},
    )
    assert bad_range.status_code == 422
    assert bad_range.json()["code"] == "INVALID_FILTER_RANGE"


def test_demand_lifecycle_dedup_units_filters_and_non_pii(
    client: TestClient, db_session: Session
):
    now = datetime.now(timezone.utc)
    today = now.date()

    farmer = _create_user(
        db_session,
        phone="9850000101",
        full_name="Match Farmer",
        role="farmer",
        state="Maharashtra",
        district="Nashik",
    )
    db_session.add(FarmerProfile(user_id=farmer.id, primary_crops=["Wheat"]))

    buyer1 = _create_user(
        db_session,
        phone="9850000102",
        full_name="Secret Buyer One",
        role="buyer",
        state="Maharashtra",
        district="Pune",
    )
    db_session.add(
        BuyerProfile(
            user_id=buyer1.id,
            business_name="Confidential Pune Mart Pvt Ltd",
            business_type="wholesaler",
            gst_number="27SECRETGST1234",
            mandi_license_no="LIC-SECRET-99",
            preferred_categories=["Vegetables", "Grains"],
        )
    )

    buyer2 = _create_user(
        db_session,
        phone="9850000103",
        full_name="Secret Buyer Two",
        role="buyer",
        state="Karnataka",
        district="Bengaluru",
    )
    db_session.add(
        BuyerProfile(
            user_id=buyer2.id,
            business_name="Bangalore Fresh Processors",
            business_type="processor",
            preferred_categories=["Oilseeds"],
        )
    )

    inactive_buyer = _create_user(
        db_session,
        phone="9850000104",
        full_name="Inactive Buyer",
        role="buyer",
        state="Maharashtra",
        district="Pune",
        is_active=False,
    )

    # Clear active crop listings (Onion quintal + Onion kg + Wheat quintal)
    onion_q = CropListing(
        farmer_id=farmer.id,
        crop_name="Onion",
        category="Vegetables",
        variety="Red Nashik",
        initial_quantity=Decimal("100.000"),
        quantity=Decimal("100.000"),
        unit="quintal",
        min_price_per_unit=Decimal("2000.00"),
        quality_grade="A",
        harvest_date=today,
        state="Maharashtra",
        district="Nashik",
        status="active",
        moderation_status="clear",
    )
    onion_kg = CropListing(
        farmer_id=farmer.id,
        crop_name="Onion",
        category="Vegetables",
        variety="Garva",
        initial_quantity=Decimal("500.000"),
        quantity=Decimal("500.000"),
        unit="kg",
        min_price_per_unit=Decimal("22.00"),
        quality_grade="A",
        harvest_date=today,
        state="Maharashtra",
        district="Nashik",
        status="active",
        moderation_status="clear",
    )
    soybean_q = CropListing(
        farmer_id=farmer.id,
        crop_name="Soybean",
        category="Oilseeds",
        variety="JS-335",
        initial_quantity=Decimal("80.000"),
        quantity=Decimal("80.000"),
        unit="quintal",
        min_price_per_unit=Decimal("4300.00"),
        quality_grade="A",
        harvest_date=today,
        state="Maharashtra",
        district="Latur",
        status="active",
        moderation_status="clear",
    )
    db_session.add_all([onion_q, onion_kg, soybean_q])
    db_session.flush()

    # Open bids: 1 pending + 1 countered + 1 accepted-unconverted; plus expired/rejected/withdrawn/inactive
    b_open_1 = Bid(
        listing_id=onion_q.id,
        buyer_id=buyer1.id,
        quantity_requested=Decimal("20.000"),
        offered_price_per_unit=Decimal("2200.00"),
        total_amount=Decimal("44000.00"),
        status="pending",
        expires_at=now + timedelta(days=3),
    )
    b_open_2 = Bid(
        listing_id=onion_kg.id,
        buyer_id=buyer2.id,
        quantity_requested=Decimal("150.000"),
        offered_price_per_unit=Decimal("24.00"),
        total_amount=Decimal("3600.00"),
        status="countered",
        last_actor_role="farmer",
        expires_at=now + timedelta(days=2),
    )
    b_converted = Bid(
        listing_id=soybean_q.id,
        buyer_id=buyer2.id,
        quantity_requested=Decimal("25.000"),
        offered_price_per_unit=Decimal("4400.00"),
        total_amount=Decimal("110000.00"),
        status="accepted",
        last_actor_role="farmer",
    )
    b_expired_ts = Bid(
        listing_id=onion_q.id,
        buyer_id=buyer1.id,
        quantity_requested=Decimal("99.000"),
        offered_price_per_unit=Decimal("1900.00"),
        total_amount=Decimal("188100.00"),
        status="pending",
        expires_at=now - timedelta(hours=1),
    )
    b_rejected = Bid(
        listing_id=onion_q.id,
        buyer_id=buyer1.id,
        quantity_requested=Decimal("88.000"),
        offered_price_per_unit=Decimal("1800.00"),
        total_amount=Decimal("158400.00"),
        status="rejected",
    )
    b_withdrawn = Bid(
        listing_id=onion_q.id,
        buyer_id=buyer1.id,
        quantity_requested=Decimal("77.000"),
        offered_price_per_unit=Decimal("1850.00"),
        total_amount=Decimal("142450.00"),
        status="withdrawn",
    )
    b_inactive_buyer = Bid(
        listing_id=onion_q.id,
        buyer_id=inactive_buyer.id,
        quantity_requested=Decimal("66.000"),
        offered_price_per_unit=Decimal("2100.00"),
        total_amount=Decimal("138600.00"),
        status="pending",
    )
    db_session.add_all(
        [b_open_1, b_open_2, b_converted, b_expired_ts, b_rejected, b_withdrawn, b_inactive_buyer]
    )
    db_session.flush()

    # Orders:
    # - 1 confirmed order converted from b_converted (must count ONLY as order, NOT open bid!)
    # - 1 cancelled order (must be EXCLUDED!)
    o_confirmed = Order(
        order_number="MM-2026-990001",
        buyer_id=buyer2.id,
        farmer_id=farmer.id,
        listing_id=soybean_q.id,
        bid_id=b_converted.id,
        crop_name="Soybean",
        crop_category="Oilseeds",
        crop_variety="JS-335",
        crop_quality_grade="A",
        quantity=Decimal("25.000"),
        unit="quintal",
        agreed_price_per_unit=Decimal("4400.00"),
        total_amount=Decimal("110000.00"),
        delivery_address="Plot 42 Secret Road Bengaluru",
        delivery_district="Bengaluru",
        delivery_state="Karnataka",
        status="confirmed",
        payment_status="pending",
    )
    o_cancelled = Order(
        order_number="MM-2026-990002",
        buyer_id=buyer1.id,
        farmer_id=farmer.id,
        listing_id=onion_q.id,
        crop_name="Onion",
        crop_category="Vegetables",
        crop_variety="Red Nashik",
        crop_quality_grade="A",
        quantity=Decimal("40.000"),
        unit="quintal",
        agreed_price_per_unit=Decimal("2150.00"),
        total_amount=Decimal("86000.00"),
        delivery_address="Secret Pune Address 99",
        delivery_district="Pune",
        delivery_state="Maharashtra",
        status="cancelled",
        payment_status="pending",
    )
    db_session.add_all([o_confirmed, o_cancelled])
    db_session.commit()

    f_hdr = _auth_header(client, "9850000101")
    res = client.get("/api/v1/demand/insights", headers=f_hdr)
    assert res.status_code == 200, res.text
    body = res.json()

    # Strict separation & dedup assertions:
    # Open bids = 2 (Onion quintal 20 + Onion kg 150). b_converted is NOT in open bids!
    assert body["overview"]["open_bid_count"] == 2
    assert body["overview"]["confirmed_order_count"] == 1
    assert body["overview"]["qualifying_active_buyers"] == 2
    assert body["overview"]["registered_buyers_count"] == 2
    assert body["overview"]["data_sufficient"] is True

    # Units NEVER merged into a single misleading figure
    bid_vols = {v["unit"]: Decimal(str(v["quantity"])) for v in body["overview"]["bid_volume_by_unit"]}
    order_vols = {v["unit"]: Decimal(str(v["quantity"])) for v in body["overview"]["order_volume_by_unit"]}
    assert bid_vols == {"kg": Decimal("150.000"), "quintal": Decimal("20.000")}
    assert order_vols == {"quintal": Decimal("25.000")}

    # Soybean row shows ONLY confirmed order (0 open bids!)
    rows_by_key = {(r["crop_name"], r["unit"]): r for r in body["crop_demands"]["items"]}
    soy_row = rows_by_key[("Soybean", "quintal")]
    assert soy_row["open_bid_count"] == 0
    assert Decimal(str(soy_row["open_bid_quantity"])) == Decimal("0.000")
    assert soy_row["confirmed_order_count"] == 1
    assert Decimal(str(soy_row["confirmed_order_quantity"])) == Decimal("25.000")

    # Onion units kept as separate rows (kg vs quintal)
    assert Decimal(str(rows_by_key[("Onion", "quintal")]["open_bid_quantity"])) == Decimal("20.000")
    assert Decimal(str(rows_by_key[("Onion", "kg")]["open_bid_quantity"])) == Decimal("150.000")

    # Farmer personalized matches returned cleanly
    assert len(body["farmer_matches"]) >= 1

    # State/district/category SQL filters
    ka_res = client.get("/api/v1/demand/insights", headers=f_hdr, params={"state": "Karnataka"}).json()
    assert ka_res["overview"]["open_bid_count"] == 1  # buyer2's kg bid
    assert ka_res["overview"]["confirmed_order_count"] == 1  # buyer2's Karnataka order
    assert ka_res["overview"]["registered_buyers_count"] == 1

    # Zero buyer PII leaked anywhere in serialized JSON
    raw_json = json.dumps(body)
    for secret_str in (
        "9850000102",
        "9850000103",
        "Secret Buyer One",
        "Secret Buyer Two",
        "Confidential Pune Mart Pvt Ltd",
        "Bangalore Fresh Processors",
        "27SECRETGST1234",
        "LIC-SECRET-99",
        "Plot 42 Secret Road Bengaluru",
        "Secret Pune Address 99",
    ):
        assert secret_str not in raw_json


def test_demand_excludes_moderated_archived_and_inactive_listings(
    client: TestClient, db_session: Session
):
    active_farmer = _create_user(db_session, phone="9850000201", full_name="Clear Farmer", role="farmer")
    inactive_farmer = _create_user(
        db_session, phone="9850000202", full_name="Inactive Farmer", role="farmer", is_active=False
    )
    buyer = _create_user(
        db_session,
        phone="9850000203",
        full_name="Test Buyer",
        role="buyer",
        state="Maharashtra",
        district="Pune",
    )

    def _mk_listing(f: User, name: str, *, status_v="active", mod="clear", qty="50.000") -> CropListing:
        c = CropListing(
            farmer_id=f.id,
            crop_name=name,
            category="Vegetables",
            variety="Std",
            initial_quantity=Decimal("50.000"),
            quantity=Decimal(qty),
            unit="quintal",
            min_price_per_unit=Decimal("2000.00"),
            quality_grade="A",
            harvest_date=date.today(),
            state="Maharashtra",
            district="Nashik",
            status=status_v,
            moderation_status=mod,
        )
        db_session.add(c)
        db_session.flush()
        db_session.add(
            Bid(
                listing_id=c.id,
                buyer_id=buyer.id,
                quantity_requested=Decimal("10.000"),
                offered_price_per_unit=Decimal("2050.00"),
                total_amount=Decimal("20500.00"),
                status="pending",
            )
        )
        return c

    _mk_listing(active_farmer, "ClearPotato", status_v="active", mod="clear", qty="50.000")
    flagged = _mk_listing(active_farmer, "FlaggedChilli", status_v="active", mod="flagged")
    _mk_listing(active_farmer, "ReviewGarlic", status_v="active", mod="under_review")
    _mk_listing(active_farmer, "ArchivedBrinjal", status_v="archived", mod="clear")
    _mk_listing(active_farmer, "DepletedPeas", status_v="active", mod="clear", qty="0.000")
    _mk_listing(inactive_farmer, "InactiveFarmerOkra", status_v="active", mod="clear")

    # Also test flagged-listing confirmed order exclusion
    db_session.add(
        Order(
            order_number="MM-2026-990105",
            buyer_id=buyer.id,
            farmer_id=active_farmer.id,
            listing_id=flagged.id,
            crop_name="FlaggedChilli",
            crop_category="Vegetables",
            crop_variety="Std",
            crop_quality_grade="A",
            quantity=Decimal("12.000"),
            unit="quintal",
            agreed_price_per_unit=Decimal("2000.00"),
            total_amount=Decimal("24000.00"),
            delivery_address="Pune Hub",
            delivery_district="Pune",
            delivery_state="Maharashtra",
            status="confirmed",
            payment_status="pending",
        )
    )
    db_session.commit()

    f_hdr = _auth_header(client, "9850000201")
    res = client.get("/api/v1/demand/insights", headers=f_hdr)
    assert res.status_code == 200
    body = res.json()

    assert body["overview"]["open_bid_count"] == 1
    assert body["overview"]["confirmed_order_count"] == 0
    assert body["overview"]["eligible_supply_listings"] == 1
    names = [r["crop_name"] for r in body["crop_demands"]["items"]]
    assert names == ["ClearPotato"]
    raw_json = json.dumps(body)
    for forbidden in ("FlaggedChilli", "ReviewGarlic", "ArchivedBrinjal", "DepletedPeas", "InactiveFarmerOkra"):
        assert forbidden not in raw_json


def test_demand_sql_pagination_and_no_50_record_buyer_truncation(
    client: TestClient, db_session: Session
):
    farmer = _create_user(db_session, phone="9850000301", full_name="Scale Farmer", role="farmer")
    # Create 60 active buyers (> 50) with preferred_categories=["Vegetables"] to verify SQL-level counting (no limit 50 truncation!)
    buyers: list[User] = []
    for i in range(60):
        b = User(
            full_name=f"Scale Buyer {i}",
            phone=f"985100{i:04d}",
            password_hash=hash_password("StrongPassword@123"),
            role="buyer",
            state="Maharashtra" if i % 2 == 0 else "Gujarat",
            district="Pune" if i % 2 == 0 else "Surat",
            verification_status="verified",
            is_active=True,
        )
        db_session.add(b)
        buyers.append(b)
    db_session.flush()
    for b in buyers:
        db_session.add(
            BuyerProfile(
                user_id=b.id,
                business_name=f"Biz {b.phone}",
                business_type="wholesaler",
                preferred_categories=["Vegetables", "Grains"],
            )
        )

    # Create 5 distinct crops so SQL pagination across 3 pages (page_size=2) is verified completely
    crop_names = ["CropAlpha", "CropBeta", "CropGamma", "CropDelta", "CropEpsilon"]
    for idx, cname in enumerate(crop_names):
        c = CropListing(
            farmer_id=farmer.id,
            crop_name=cname,
            category="Vegetables",
            variety="Std",
            initial_quantity=Decimal("100.000"),
            quantity=Decimal("100.000"),
            unit="quintal",
            min_price_per_unit=Decimal("1500.00"),
            quality_grade="A",
            harvest_date=date.today(),
            state="Maharashtra",
            district="Nashik",
            status="active",
            moderation_status="clear",
        )
        db_session.add(c)
        db_session.flush()
        db_session.add(
            Bid(
                listing_id=c.id,
                buyer_id=buyers[idx].id,
                quantity_requested=Decimal(str(5 + idx)),
                offered_price_per_unit=Decimal(str(1600 + idx * 50)),
                total_amount=Decimal(str((5 + idx) * (1600 + idx * 50))),
                status="pending",
            )
        )
    db_session.commit()

    f_hdr = _auth_header(client, "9850000301")
    p1 = client.get(
        "/api/v1/demand/insights",
        headers=f_hdr,
        params={"category": "Vegetables", "state": "Maharashtra", "page": 1, "page_size": 2},
    ).json()
    p2 = client.get(
        "/api/v1/demand/insights",
        headers=f_hdr,
        params={"category": "Vegetables", "state": "Maharashtra", "page": 2, "page_size": 2},
    ).json()
    p3 = client.get(
        "/api/v1/demand/insights",
        headers=f_hdr,
        params={"category": "Vegetables", "state": "Maharashtra", "page": 3, "page_size": 2},
    ).json()

    # All 30 Maharashtra buyers (> 50 total buyers overall, checking full SQL count)
    all_veg = client.get(
        "/api/v1/demand/insights", headers=f_hdr, params={"category": "Vegetables"}
    ).json()
    assert all_veg["overview"]["registered_buyers_count"] == 60
    assert p1["overview"]["registered_buyers_count"] == 30

    # Complete SQL pagination across filtered dataset (3 Maharashtra bids -> 2 pages at page_size=2, 0 items on page 3)
    assert p1["crop_demands"]["total"] == 3
    assert p1["crop_demands"]["total_pages"] == 2
    assert len(p1["crop_demands"]["items"]) == 2
    assert len(p2["crop_demands"]["items"]) == 1
    assert p3["crop_demands"]["items"] == []

    # Unfiltered pagination covers all 5 crops with zero overlap
    u1 = client.get("/api/v1/demand/insights", headers=f_hdr, params={"page": 1, "page_size": 2}).json()
    u2 = client.get("/api/v1/demand/insights", headers=f_hdr, params={"page": 2, "page_size": 2}).json()
    u3 = client.get("/api/v1/demand/insights", headers=f_hdr, params={"page": 3, "page_size": 2}).json()
    seen = [
        r["crop_name"]
        for page_body in (u1, u2, u3)
        for r in page_body["crop_demands"]["items"]
    ]
    assert u1["crop_demands"]["total"] == 5
    assert u1["crop_demands"]["total_pages"] == 3
    assert len(seen) == 5
    assert set(seen) == set(crop_names)


def test_demand_postgres_jsonb_sql_and_pagination():
    """Verify PostgreSQL 16 JSONB preference matching, UTC day casts, moderation filter, and pagination."""
    pg_host = "127.0.0.1"
    pg_admin_url = f"postgresql+psycopg://mandimitra:mandimitra_dev_only@{pg_host}:5432/postgres"
    pg_db_name = "mandimitra_test_d2_pg"
    pg_test_url = f"postgresql+psycopg://mandimitra:mandimitra_dev_only@{pg_host}:5432/{pg_db_name}"

    admin_engine = create_engine(pg_admin_url, isolation_level="AUTOCOMMIT", future=True)
    try:
        with admin_engine.connect() as conn:
            conn.execute(
                text(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    f"WHERE datname = '{pg_db_name}' AND pid <> pg_backend_pid()"
                )
            )
            conn.execute(text(f"DROP DATABASE IF EXISTS {pg_db_name}"))
            conn.execute(text(f"CREATE DATABASE {pg_db_name}"))
    except OperationalError:
        pytest.skip("PostgreSQL server not reachable on localhost:5432")
        return
    finally:
        admin_engine.dispose()

    pg_engine = create_engine(pg_test_url, future=True)
    SessionLocal = sessionmaker(bind=pg_engine, autocommit=False, autoflush=False, expire_on_commit=False)
    try:
        Base.metadata.create_all(bind=pg_engine)
        now = datetime.now(timezone.utc)
        today = now.date()
        with SessionLocal() as db:
            farmer = _create_user(db, phone="9852000001", full_name="PG D2 Farmer", role="farmer")
            buyer = _create_user(
                db,
                phone="9852000002",
                full_name="PG D2 Secret Buyer",
                role="buyer",
                state="Maharashtra",
                district="Nashik",
            )
            db.add(
                BuyerProfile(
                    user_id=buyer.id,
                    business_name="PG Confidential Corp",
                    business_type="wholesaler",
                    preferred_categories=["Vegetables", "Grains"],
                )
            )
            c_clear = CropListing(
                farmer_id=farmer.id,
                crop_name="Tomato",
                category="Vegetables",
                variety="Abhinav",
                initial_quantity=Decimal("50.000"),
                quantity=Decimal("50.000"),
                unit="quintal",
                min_price_per_unit=Decimal("1400.00"),
                quality_grade="A",
                harvest_date=today,
                state="Maharashtra",
                district="Nashik",
                status="active",
                moderation_status="clear",
            )
            c_flagged = CropListing(
                farmer_id=farmer.id,
                crop_name="FlaggedBean",
                category="Vegetables",
                variety="Std",
                initial_quantity=Decimal("30.000"),
                quantity=Decimal("30.000"),
                unit="quintal",
                min_price_per_unit=Decimal("1800.00"),
                quality_grade="A",
                harvest_date=today,
                state="Maharashtra",
                district="Nashik",
                status="active",
                moderation_status="flagged",
            )
            db.add_all([c_clear, c_flagged])
            db.flush()
            db.add_all(
                [
                    Bid(
                        listing_id=c_clear.id,
                        buyer_id=buyer.id,
                        quantity_requested=Decimal("12.000"),
                        offered_price_per_unit=Decimal("1550.00"),
                        total_amount=Decimal("18600.00"),
                        status="pending",
                    ),
                    Bid(
                        listing_id=c_flagged.id,
                        buyer_id=buyer.id,
                        quantity_requested=Decimal("15.000"),
                        offered_price_per_unit=Decimal("1850.00"),
                        total_amount=Decimal("27750.00"),
                        status="pending",
                    ),
                ]
            )
            db.commit()

            insights = demand_service.get_buyer_demand_insights(
                db, farmer, category="Vegetables", state="Maharashtra"
            )
            assert insights.overview.open_bid_count == 1
            assert insights.overview.registered_buyers_count == 1
            assert [r.crop_name for r in insights.crop_demands.items] == ["Tomato"]
            assert len(insights.trend) == 1
            assert insights.trend[0].open_bid_count == 1
            assert any(p.category == "Vegetables" and p.buyer_count == 1 for p in insights.buyer_preferences)
            raw = insights.model_dump_json()
            assert "PG Confidential Corp" not in raw
            assert "PG D2 Secret Buyer" not in raw
            assert "FlaggedBean" not in raw
    finally:
        pg_engine.dispose()
        cleanup_eng = create_engine(pg_admin_url, isolation_level="AUTOCOMMIT", future=True)
        try:
            with cleanup_eng.connect() as conn:
                conn.execute(
                    text(
                        "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                        f"WHERE datname = '{pg_db_name}' AND pid <> pg_backend_pid()"
                    )
                )
                conn.execute(text(f"DROP DATABASE IF EXISTS {pg_db_name}"))
        finally:
            cleanup_eng.dispose()
