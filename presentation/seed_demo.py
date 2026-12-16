"""Reproducible demo data seeder for the isolated `agrimart_presentation_demo` database.

Safety guarantees:
- Refuses to run unless the target database is explicitly an isolated demo database
  (default: `agrimart_presentation_demo`) and NEVER writes to `mandimitra`.
- Uses the repository's real SQLAlchemy models, Pydantic schemas, Argon2id password
  hashing, and domain service workflows (never bypasses financial state guards).
- Reads the demo account password exclusively from `AGRIMART_DEMO_PASSWORD` at runtime
  so no credentials are stored in Git-tracked files.
"""
from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import os
from pathlib import Path
import sys
from urllib.parse import urlparse

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker

from app.models.bid import Bid
from app.models.crop import CropListing
from app.models.logistics import Delivery
from app.models.mandi import Mandi, MandiPrice, PriceAlert
from app.models.order import Order
from app.models.pool import GroupOrderAllocation, GroupPool
from app.models.system import AdminAuditLog
from app.models.user import BuyerProfile, FarmerProfile, User
from app.schemas.auth import RegisterRequest
from app.schemas.bid import PlaceBidRequest
from app.schemas.crop import CropCreateRequest
from app.schemas.logistics import (
    AdminAssignTransporterRequest,
    AdminCreateTransporterRequest,
    CreateDeliveryRequest,
    DeliveryActionNoteRequest,
    InlineDeliveryAddressInput,
)
from app.schemas.mandi import MandiCreateRequest, MandiPriceCreateRequest, PriceAlertCreateRequest
from app.schemas.order import ConvertBidToOrderRequest
from app.schemas.pool import (
    PoolAcceptBidRequest,
    PoolCreateRequest,
    PoolJoinRequest,
    PoolPlaceBidRequest,
)
from app.seed.create_admin import ensure_admin_user
from app.services import (
    admin_service,
    auth_service,
    bid_service,
    crop_service,
    logistics_service,
    mandi_service,
    order_service,
    pool_service,
)

def _assert_safe_demo_db(db_url: str) -> str:
    parsed = urlparse(db_url)
    db_name = (parsed.path or "").lstrip("/")
    hostname = (parsed.hostname or "").lower()

    if (
        db_name != "agrimart_presentation_demo"
        or hostname not in {"localhost", "127.0.0.1", "::1"}
        or parsed.scheme != "postgresql+psycopg"
    ):
        raise RuntimeError(
            "Safety abort: only local PostgreSQL database "
            "'agrimart_presentation_demo' is allowed."
        )

    return db_name


def _get_or_register_user(
    db: Session,
    *,
    full_name: str,
    phone: str,
    email: str,
    password: str,
    role: str,
    state: str,
    district: str,
    village_or_city: str,
    business_name: str | None = None,
    business_type: str | None = None,
) -> User:
    existing = db.scalar(select(User).where(User.phone == phone))
    if existing is not None:
        return existing

    tokens = auth_service.register_user(
        db,
        RegisterRequest(
            full_name=full_name,
            phone=phone,
            email=email,
            password=password,
            role=role,  # type: ignore[arg-type]
            preferred_language="en",
            state=state,
            district=district,
            village_or_city=village_or_city,
            business_name=business_name,
            business_type=business_type,  # type: ignore[arg-type]
        ),
    )
    user = db.get(User, tokens.user.id)
    assert user is not None
    return user


def run_seed(db_url: str, demo_password: str) -> dict[str, int]:
    _assert_safe_demo_db(db_url)

    if len(demo_password) < 8:
        raise ValueError(
            "AGRIMART_DEMO_PASSWORD must be at least 8 characters long."
        )

    engine = create_engine(db_url, future=True)
    SessionLocal = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
    )

    try:
        with SessionLocal() as db:

            # 1. Verify that the isolated presentation database is empty.
            existing_counts = _collect_counts(db)

            non_empty_tables = {
                name: count
                for name, count in existing_counts.items()
                if count > 0
            }

            if non_empty_tables:
                raise RuntimeError(
                    "Safety abort: presentation database is not empty. "
                    f"Existing records: {non_empty_tables}. "
                    "Use a fresh isolated presentation database."
                )

            # 2. Provision exactly one demo administrator.
            admin, _ = ensure_admin_user(
                full_name="Priya Patwardhan (Demo Admin)",
                phone="9911009001",
                password=demo_password,
                state="Maharashtra",
                district="Pune",
                email="admin.demo@agrimart.example",
                db=db,
            )

            # 3. Create two farmers and two buyers.
            farmer1 = _get_or_register_user(
                db,
                full_name="Ramesh Deshpande",
                phone="9911001001",
                email="ramesh.farmer@agrimart.example",
                password=demo_password,
                role="farmer",
                state="Maharashtra",
                district="Nashik",
                village_or_city="Lasalgaon",
            )

            farmer2 = _get_or_register_user(
                db,
                full_name="Sunita Pawar",
                phone="9911001002",
                email="sunita.farmer@agrimart.example",
                password=demo_password,
                role="farmer",
                state="Maharashtra",
                district="Solapur",
                village_or_city="Barshi",
            )

            buyer1 = _get_or_register_user(
                db,
                full_name="Vikram Kulkarni",
                phone="9911002001",
                email="vikram.buyer@agrimart.example",
                password=demo_password,
                role="buyer",
                state="Maharashtra",
                district="Pune",
                village_or_city="Gultekdi Market Yard",
                business_name="Deccan Fresh Produce Pvt Ltd",
                business_type="wholesaler",
            )

            buyer2 = _get_or_register_user(
                db,
                full_name="Meera Joshi",
                phone="9911002002",
                email="meera.buyer@agrimart.example",
                password=demo_password,
                role="buyer",
                state="Maharashtra",
                district="Ahmednagar",
                village_or_city="MIDC Agro Park",
                business_name="Sahyadri Grain Processors",
                business_type="processor",
            )

            # 4. Verify farmers through admin governance workflows.
            admin_service.moderate_farmer_verification(
                db,
                admin=admin,
                farmer_id=farmer1.id,
                action="verify",
                reason="Verified demo grower profile",
            )

            admin_service.moderate_farmer_verification(
                db,
                admin=admin,
                farmer_id=farmer2.id,
                action="verify",
                reason="Verified demo grower profile",
            )

            fp1 = db.get(FarmerProfile, farmer1.id)

            if fp1 is not None:
                fp1.fpo_name = "Sahyadri Onion & Grain Cooperative"
                fp1.farm_size_acres = Decimal("9.50")
                fp1.primary_crops = ["Onion", "Wheat", "Tomato"]
                db.add(fp1)

            fp2 = db.get(FarmerProfile, farmer2.id)

            if fp2 is not None:
                fp2.fpo_name = "Solapur Farmers Collective"
                fp2.farm_size_acres = Decimal("7.25")
                fp2.primary_crops = ["Onion", "Soybean", "Cotton"]
                db.add(fp2)

            buyer1.verification_status = "verified"
            buyer2.verification_status = "verified"

            db.add_all([buyer1, buyer2])
            db.commit()

            # 5. Onboard one transporter.
            tr_summary = logistics_service.admin_create_transporter(
                db,
                admin=admin,
                payload=AdminCreateTransporterRequest(
                    full_name="Santosh Jadhav",
                    phone="9911003001",
                    email="santosh.transport@agrimart.example",
                    password=demo_password,
                    state="Maharashtra",
                    district="Nashik",
                    village_or_city="Panchavati",
                    transport_business_name="Sahyadri Agri Logistics",
                    vehicle_type="mini_truck",
                    vehicle_registration_ref="MH15TR8844",
                    service_regions=[
                        "Nashik",
                        "Pune",
                        "Solapur",
                        "Ahmednagar",
                        "Maharashtra",
                    ],
                    availability_status="available",
                    activate_immediately=True,
                ),
            )

            # 6. Create regional mandis.
            mandis_spec = [
                ("Lasalgaon APMC", "MH-NAS-LAS", "Maharashtra", "Nashik"),
                ("Pune Gultekdi APMC", "MH-PUN-GUL", "Maharashtra", "Pune"),
                ("Ahmednagar APMC", "MH-AHM-NAG", "Maharashtra", "Ahmednagar"),
                ("Solapur APMC", "MH-SOL-SOL", "Maharashtra", "Solapur"),
            ]

            mandi_rows: dict[str, Mandi] = {}

            for m_name, m_code, m_state, m_dist in mandis_spec:
                resp = mandi_service.create_mandi(
                    db,
                    admin=admin,
                    payload=MandiCreateRequest(
                        name=m_name,
                        market_code=m_code,
                        state=m_state,
                        district=m_dist,
                        operating_days="Mon-Sat",
                        is_active=True,
                    ),
                )

                m_row = db.get(Mandi, resp.id)
                assert m_row is not None
                mandi_rows[m_dist] = m_row

            # 7. Create clearly identified demo mandi price observations.
            today = date.today()

            price_entries = [
                ("Nashik", "Onion", "Vegetables", "Red Nasik", 2050, 2320, 2580, today - timedelta(days=5)),
                ("Nashik", "Onion", "Vegetables", "Red Nasik", 2120, 2380, 2640, today - timedelta(days=2)),
                ("Nashik", "Onion", "Vegetables", "Red Nasik", 2180, 2450, 2720, today),
                ("Pune", "Onion", "Vegetables", "Red Nasik", 2250, 2520, 2800, today),
                ("Ahmednagar", "Tomato", "Vegetables", "Vaishali", 1450, 1720, 1980, today),
                ("Pune", "Tomato", "Vegetables", "Vaishali", 1550, 1810, 2050, today),
                ("Solapur", "Soybean", "Oilseeds", "JS-335", 4420, 4680, 4890, today),
                ("Ahmednagar", "Soybean", "Oilseeds", "JS-335", 4380, 4620, 4820, today),
                ("Nashik", "Wheat", "Grains", "Lokwan", 2520, 2710, 2900, today),
                ("Solapur", "Cotton", "Cash Crops", "Long Staple", 6850, 7180, 7450, today),
            ]

            for dist, crop_n, cat, var, pmin, pmod, pmax, rdate in price_entries:
                mandi_service.create_manual_mandi_price(
                    db,
                    admin=admin,
                    payload=MandiPriceCreateRequest(
                        mandi_id=mandi_rows[dist].id,
                        crop_name=crop_n,
                        category=cat,
                        variety=var,
                        min_price=Decimal(str(pmin)),
                        modal_price=Decimal(str(pmod)),
                        max_price=Decimal(str(pmax)),
                        unit="quintal",
                        arrival_quantity_tonnes=Decimal("42.50"),
                        recorded_date=rdate,
                        source_reference="demo_seed_presentation",
                        confirmed_verified=False,
                    ),
                )

            # 8. Create demo price alerts.
            mandi_service.create_price_alert(
                db,
                user=farmer1,
                payload=PriceAlertCreateRequest(
                    crop_name="Onion",
                    variety="Red Nasik",
                    mandi_id=mandi_rows["Nashik"].id,
                    state="Maharashtra",
                    district="Nashik",
                    target_price=Decimal("2500.00"),
                    condition="above",
                ),
            )

            mandi_service.create_price_alert(
                db,
                user=farmer1,
                payload=PriceAlertCreateRequest(
                    crop_name="Soybean",
                    state="Maharashtra",
                    district="Solapur",
                    target_price=Decimal("4750.00"),
                    condition="above",
                ),
            )

            # 9. Helper for creating demo crop listings.
            def _create_demo_crop(
                owner: User,
                req: CropCreateRequest,
            ) -> CropListing:
                created = crop_service.create_crop_listing(db, owner, req)
                row = db.get(CropListing, created.id)

                assert row is not None

                row.is_demo = True
                db.add(row)
                db.commit()
                db.refresh(row)

                return row

            # 10. Create farmer crop listings.
            c_f1_onion = _create_demo_crop(
                farmer1,
                CropCreateRequest(
                    crop_name="Onion",
                    category="Vegetables",
                    variety="Red Nasik",
                    quantity=Decimal("120.000"),
                    unit="quintal",
                    min_price_per_unit=Decimal("2250.00"),
                    quality_grade="A",
                    harvest_date=today - timedelta(days=3),
                    available_until=today + timedelta(days=25),
                    description="Cured Lasalgaon Red Nasik onions stored cleanly in ventilated chawl.",
                    state="Maharashtra",
                    district="Nashik",
                ),
            )

            c_f1_tomato = _create_demo_crop(
                farmer1,
                CropCreateRequest(
                    crop_name="Tomato",
                    category="Vegetables",
                    variety="Vaishali",
                    quantity=Decimal("60.000"),
                    unit="quintal",
                    min_price_per_unit=Decimal("1650.00"),
                    quality_grade="A",
                    harvest_date=today - timedelta(days=1),
                    available_until=today + timedelta(days=14),
                    description="Firm graded crate-packed tomatoes harvested this week.",
                    state="Maharashtra",
                    district="Nashik",
                ),
            )

            c_f1_wheat = _create_demo_crop(
                farmer1,
                CropCreateRequest(
                    crop_name="Wheat",
                    category="Grains",
                    variety="Lokwan",
                    quantity=Decimal("85.000"),
                    unit="quintal",
                    min_price_per_unit=Decimal("2680.00"),
                    quality_grade="organic",
                    harvest_date=today - timedelta(days=10),
                    available_until=today + timedelta(days=45),
                    description="Clean machine-threshed Lokwan wheat with low moisture content.",
                    state="Maharashtra",
                    district="Nashik",
                ),
            )

            c_f1_soybean = _create_demo_crop(
                farmer1,
                CropCreateRequest(
                    crop_name="Soybean",
                    category="Oilseeds",
                    variety="JS-335",
                    quantity=Decimal("75.000"),
                    unit="quintal",
                    min_price_per_unit=Decimal("4550.00"),
                    quality_grade="A",
                    harvest_date=today - timedelta(days=6),
                    available_until=today + timedelta(days=30),
                    description="High-oil JS-335 soybean cleaned and bagged in 50 kg sacks.",
                    state="Maharashtra",
                    district="Ahmednagar",
                ),
            )

            c_f2_onion = _create_demo_crop(
                farmer2,
                CropCreateRequest(
                    crop_name="Onion",
                    category="Vegetables",
                    variety="Red Nasik",
                    quantity=Decimal("90.000"),
                    unit="quintal",
                    min_price_per_unit=Decimal("2280.00"),
                    quality_grade="A",
                    harvest_date=today - timedelta(days=2),
                    available_until=today + timedelta(days=25),
                    description="Uniform dark-red medium-to-large bulbs from Solapur cooperative lot.",
                    state="Maharashtra",
                    district="Solapur",
                ),
            )

            c_f2_cotton = _create_demo_crop(
                farmer2,
                CropCreateRequest(
                    crop_name="Cotton",
                    category="Cash Crops",
                    variety="Long Staple",
                    quantity=Decimal("55.000"),
                    unit="quintal",
                    min_price_per_unit=Decimal("7050.00"),
                    quality_grade="B",
                    harvest_date=today - timedelta(days=8),
                    available_until=today + timedelta(days=40),
                    description="Clean hand-picked medium-long staple seed cotton ready for ginning.",
                    state="Maharashtra",
                    district="Solapur",
                ),
            )

            c_f2_soybean = _create_demo_crop(
                farmer2,
                CropCreateRequest(
                    crop_name="Soybean",
                    category="Oilseeds",
                    variety="JS-335",
                    quantity=Decimal("65.000"),
                    unit="quintal",
                    min_price_per_unit=Decimal("4580.00"),
                    quality_grade="A",
                    harvest_date=today - timedelta(days=4),
                    available_until=today + timedelta(days=30),
                    description="Sun-dried JS-335 soybean lot from Barshi cluster.",
                    state="Maharashtra",
                    district="Solapur",
                ),
            )

            # 11. Create marketplace bids and a direct order.
            bid_service.place_bid(
                db,
                buyer1,
                PlaceBidRequest(
                    listing_id=c_f1_tomato.id,
                    offered_price_per_unit=Decimal("1720.00"),
                    quantity_requested=Decimal("25.000"),
                    message="Pune retail cold-chain dispatch required within 48 hours.",
                ),
            )

            bid_service.place_bid(
                db,
                buyer2,
                PlaceBidRequest(
                    listing_id=c_f2_cotton.id,
                    offered_price_per_unit=Decimal("7150.00"),
                    quantity_requested=Decimal("30.000"),
                    message="Interested in long staple lint quality lot from Solapur.",
                ),
            )

            wheat_bid = bid_service.place_bid(
                db,
                buyer2,
                PlaceBidRequest(
                    listing_id=c_f1_wheat.id,
                    offered_price_per_unit=Decimal("2720.00"),
                    quantity_requested=Decimal("35.000"),
                    message="Organic Lokwan wheat procurement for Ahmednagar mill.",
                ),
            )

            bid_service.accept_bid_by_farmer(db, farmer1, wheat_bid.id)

            order_service.convert_bid_to_order(
                db,
                buyer2,
                wheat_bid.id,
                payload=ConvertBidToOrderRequest(
                    delivery_address="Plot 19, MIDC Agro Processing Zone, Ahmednagar",
                    delivery_district="Ahmednagar",
                    delivery_state="Maharashtra",
                    logistics_notes="Weighbridge verification at mill gate",
                ),
            )

            # 12. Create collective onion pool and accept buyer bid.
            deadline = datetime.now(timezone.utc) + timedelta(days=10)

            pool1 = pool_service.create_pool(
                db,
                creator=farmer1,
                payload=PoolCreateRequest(
                    title="Nashik-Solapur Red Onion Collective",
                    description="Combined Grade-A Red Nasik onion bulk lot across Lasalgaon and Barshi growers.",
                    crop_name="Onion",
                    category="Vegetables",
                    variety="Red Nasik",
                    quality_grade="A",
                    target_quantity=Decimal("100.000"),
                    unit="quintal",
                    target_price_per_unit=Decimal("2350.00"),
                    state="Maharashtra",
                    district="Nashik",
                    deadline_at=deadline,
                    initial_listing_id=c_f1_onion.id,
                    initial_contribution_quantity=Decimal("40.000"),
                ),
            )

            pool_service.join_pool(
                db,
                pool_id=pool1.id,
                farmer=farmer2,
                payload=PoolJoinRequest(
                    listing_id=c_f2_onion.id,
                    contributed_quantity=Decimal("60.000"),
                ),
            )

            pool_service.open_pool_bidding(
                db,
                pool_id=pool1.id,
                actor=farmer1,
            )

            p1_with_bid = pool_service.place_pool_bid(
                db,
                pool_id=pool1.id,
                buyer=buyer1,
                payload=PoolPlaceBidRequest(
                    offered_price_per_unit=Decimal("2420.00"),
                    quantity_requested=Decimal("100.000"),
                    message="Bulk APMC export dispatch; coordinate Lasalgaon & Barshi farm pickups.",
                ),
            )

            p1_accepted = pool_service.accept_pool_bid(
                db,
                pool_id=pool1.id,
                bid_id=p1_with_bid.bids[0].id,
                actor=farmer1,
                payload=PoolAcceptBidRequest(
                    delivery_address="Gate 3, Gultekdi Market Yard, Pune",
                    delivery_district="Pune",
                    delivery_state="Maharashtra",
                    logistics_notes="Two-origin pickup across Nashik (40q) and Solapur (60q)",
                ),
            )

            coll_order_id = p1_accepted.orders[0].id

            # Explicitly label collective pool and order as demo records.
            p1_row = db.get(GroupPool, pool1.id)

            if p1_row is not None:
                p1_row.is_demo = True
                db.add(p1_row)

            coll_order_row = db.get(Order, coll_order_id)

            if coll_order_row is not None:
                coll_order_row.is_demo = True
                db.add(coll_order_row)

            db.commit()

            # 13. Create multi-origin transporter delivery.
            delivery = logistics_service.create_delivery_for_order(
                db,
                buyer=buyer1,
                order_id=coll_order_id,
                payload=CreateDeliveryRequest(
                    delivery_method="transporter_delivery",
                    address=InlineDeliveryAddressInput(
                        label="Pune Cold Storage",
                        recipient_name="Vikram Kulkarni",
                        recipient_phone="9911002001",
                        address_line="Bay 14, Gultekdi Cold Hub",
                        locality="Market Yard",
                        city="Pune",
                        district="Pune",
                        state="Maharashtra",
                        postal_code="411037",
                        save_to_address_book=True,
                    ),
                    delivery_instructions="Collect 40q from Lasalgaon (Nashik) and 60q from Barshi (Solapur).",
                ),
            )

            logistics_service.admin_assign_transporter(
                db,
                admin=admin,
                delivery_id=delivery.id,
                payload=AdminAssignTransporterRequest(
                    transporter_id=tr_summary.user_id,
                    note="Assigned MH15TR8844 for Maharashtra collective route.",
                ),
            )

            logistics_service.mark_delivery_ready_by_farmer(
                db,
                farmer=farmer1,
                delivery_id=delivery.id,
                payload=DeliveryActionNoteRequest(
                    note="Collective onion sacks graded, weighed, and stacked for loading."
                ),
            )

            # 14. Create soybean pool open for buyer bidding.
            pool2 = pool_service.create_pool(
                db,
                creator=farmer1,
                payload=PoolCreateRequest(
                    title="Sahyadri JS-335 Soybean Cluster",
                    description="Dry oilseed soybean pool across Ahmednagar and Solapur farms open for millers.",
                    crop_name="Soybean",
                    category="Oilseeds",
                    variety="JS-335",
                    quality_grade="A",
                    target_quantity=Decimal("100.000"),
                    unit="quintal",
                    target_price_per_unit=Decimal("4650.00"),
                    state="Maharashtra",
                    district="Ahmednagar",
                    deadline_at=deadline + timedelta(days=4),
                    initial_listing_id=c_f1_soybean.id,
                    initial_contribution_quantity=Decimal("40.000"),
                ),
            )

            pool_service.join_pool(
                db,
                pool_id=pool2.id,
                farmer=farmer2,
                payload=PoolJoinRequest(
                    listing_id=c_f2_soybean.id,
                    contributed_quantity=Decimal("35.000"),
                ),
            )

            pool_service.open_pool_bidding(
                db,
                pool_id=pool2.id,
                actor=farmer1,
            )

            p2_row = db.get(GroupPool, pool2.id)

            if p2_row is not None:
                p2_row.is_demo = True
                db.add(p2_row)

            # 15. Create tomato pool open for farmer joining.
            pool3 = pool_service.create_pool(
                db,
                creator=farmer1,
                payload=PoolCreateRequest(
                    title="Nashik Fresh Crate Tomato Pool",
                    description="Open collective pool welcoming neighboring Nashik & Ahmednagar growers.",
                    crop_name="Tomato",
                    category="Vegetables",
                    variety="Vaishali",
                    quality_grade="A",
                    target_quantity=Decimal("80.000"),
                    unit="quintal",
                    target_price_per_unit=Decimal("1750.00"),
                    state="Maharashtra",
                    district="Nashik",
                    deadline_at=deadline + timedelta(days=2),
                    initial_listing_id=c_f1_tomato.id,
                    initial_contribution_quantity=Decimal("25.000"),
                ),
            )

            p3_row = db.get(GroupPool, pool3.id)

            if p3_row is not None:
                p3_row.is_demo = True
                db.add(p3_row)

            db.commit()

            # 16. Return final database counts before closing the session.
            return _collect_counts(db)

    finally:
        engine.dispose()


def _collect_counts(db: Session) -> dict[str, int]:
    return {
        "users": int(db.scalar(select(func.count(User.id))) or 0),
        "farmer_profiles": int(db.scalar(select(func.count(FarmerProfile.user_id))) or 0),
        "buyer_profiles": int(db.scalar(select(func.count(BuyerProfile.user_id))) or 0),
        "crop_listings": int(db.scalar(select(func.count(CropListing.id))) or 0),
        "mandis": int(db.scalar(select(func.count(Mandi.id))) or 0),
        "mandi_prices": int(db.scalar(select(func.count(MandiPrice.id))) or 0),
        "price_alerts": int(db.scalar(select(func.count(PriceAlert.id))) or 0),
        "bids": int(db.scalar(select(func.count(Bid.id))) or 0),
        "group_pools": int(db.scalar(select(func.count(GroupPool.id))) or 0),
        "orders": int(db.scalar(select(func.count(Order.id))) or 0),
        "group_order_allocations": int(db.scalar(select(func.count(GroupOrderAllocation.id))) or 0),
        "deliveries": int(db.scalar(select(func.count(Delivery.id))) or 0),
        "admin_audit_logs": int(db.scalar(select(func.count(AdminAuditLog.id))) or 0),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed isolated Agrimart presentation demo database.")
    parser.add_argument(
        "--database-url",
        default=os.environ.get(
            "DATABASE_URL",
            "postgresql+psycopg://mandimitra:mandimitra_dev_only@127.0.0.1:5432/agrimart_presentation_demo",
        ),
    )
    args = parser.parse_args()
    demo_pw = os.environ.get("AGRIMART_DEMO_PASSWORD")
    if not demo_pw:
        print("Error: set AGRIMART_DEMO_PASSWORD environment variable before running seed_demo.py.", file=sys.stderr)
        return 1

    counts = run_seed(args.database_url, demo_pw)
    print("DEMO_SEED_COMPLETE:", counts)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
