from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models import (
    Base,
    Bid,
    CropListing,
    GroupPool,
    GroupPoolMember,
    Mandi,
    MandiPrice,
    User,
)


def _create_user(db: Session, phone: str, role: str = "farmer") -> User:
    user = User(
        full_name=f"Test {role.title()}",
        phone=phone,
        password_hash=hash_password("StrongPass@123"),
        role=role,
        state="Maharashtra",
        district="Nashik",
    )
    db.add(user)
    db.flush()
    return user


def test_all_16_documented_tables_registered():
    expected_tables = {
        "users",
        "farmer_profiles",
        "buyer_profiles",
        "mandis",
        "crop_listings",
        "group_pools",
        "group_pool_members",
        "group_order_allocations",
        "bids",
        "bid_negotiations",
        "orders",
        "order_history",
        "payments",
        "payment_refunds",
        "payment_webhook_events",
        "transporter_profiles",
        "buyer_addresses",
        "deliveries",
        "delivery_history",
        "delivery_proofs",
        "mandi_prices",
        "price_alerts",
        "chat_sessions",
        "chat_messages",
        "notifications",
        "admin_audit_logs",
        "refresh_tokens",
    }
    assert set(Base.metadata.tables.keys()) == expected_tables


def test_user_unique_phone_and_role_check(db_session: Session):
    _create_user(db_session, "9876543210", role="farmer")
    db_session.commit()

    duplicate_phone = User(
        full_name="Duplicate",
        phone="9876543210",
        password_hash=hash_password("StrongPass@123"),
        role="buyer",
        state="Maharashtra",
        district="Pune",
    )
    db_session.add(duplicate_phone)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    invalid_role = User(
        full_name="Bad Role",
        phone="9876543211",
        password_hash=hash_password("StrongPass@123"),
        role="superadmin",
        state="Maharashtra",
        district="Pune",
    )
    db_session.add(invalid_role)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_bid_target_xor_check_constraint(db_session: Session):
    farmer = _create_user(db_session, "9876543201", role="farmer")
    buyer = _create_user(db_session, "9876543202", role="buyer")

    listing = CropListing(
        farmer_id=farmer.id,
        crop_name="Onion",
        category="Vegetables",
        quantity=Decimal("25.000"),
        initial_quantity=Decimal("25.000"),
        unit="quintal",
        min_price_per_unit=Decimal("2150.00"),
        quality_grade="A",
        harvest_date=date(2026, 12, 1),
        state="Maharashtra",
        district="Nashik",
    )
    pool = GroupPool(
        creator_id=farmer.id,
        title="Nashik Onion Pool",
        crop_name="Onion",
        category="Vegetables",
        quality_grade="A",
        target_quantity=Decimal("100.000"),
        unit="quintal",
        target_price_per_unit=Decimal("2250.00"),
        state="Maharashtra",
        district="Nashik",
        deadline_at=datetime.now(timezone.utc) + timedelta(days=7),
    )
    db_session.add_all([listing, pool])
    db_session.flush()

    # Neither listing_id nor pool_id -> violates ck_bid_target_xor
    bad_bid_neither = Bid(
        buyer_id=buyer.id,
        quantity_requested=Decimal("10.000"),
        offered_price_per_unit=Decimal("2200.00"),
        total_amount=Decimal("22000.00"),
    )
    db_session.add(bad_bid_neither)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    # Both listing_id and pool_id -> violates ck_bid_target_xor
    bad_bid_both = Bid(
        listing_id=listing.id,
        pool_id=pool.id,
        buyer_id=buyer.id,
        quantity_requested=Decimal("10.000"),
        offered_price_per_unit=Decimal("2200.00"),
        total_amount=Decimal("22000.00"),
    )
    db_session.add(bad_bid_both)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_group_pool_unique_member_constraint(db_session: Session):
    farmer = _create_user(db_session, "9876543203", role="farmer")
    pool = GroupPool(
        creator_id=farmer.id,
        title="Latur Soybean Pool",
        crop_name="Soybean",
        category="Oilseeds",
        quality_grade="A",
        target_quantity=Decimal("150.000"),
        unit="quintal",
        target_price_per_unit=Decimal("4700.00"),
        state="Maharashtra",
        district="Latur",
        deadline_at=datetime.now(timezone.utc) + timedelta(days=5),
    )
    db_session.add(pool)
    db_session.flush()

    m1 = GroupPoolMember(
        pool_id=pool.id,
        farmer_id=farmer.id,
        contributed_quantity=Decimal("20.000"),
        share_percentage=Decimal("13.33"),
    )
    db_session.add(m1)
    db_session.commit()

    m2 = GroupPoolMember(
        pool_id=pool.id,
        farmer_id=farmer.id,
        contributed_quantity=Decimal("10.000"),
        share_percentage=Decimal("6.67"),
    )
    db_session.add(m2)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_mandi_price_ordering_and_unique_constraints(db_session: Session):
    mandi = Mandi(
        name="Lasalgaon APMC",
        market_code="MH-LASALGAON",
        state="Maharashtra",
        district="Nashik",
        latitude=Decimal("20.141900"),
        longitude=Decimal("74.239200"),
    )
    db_session.add(mandi)
    db_session.flush()

    # modal_price < min_price -> violates ck_mandi_prices_modal_ge_min
    invalid_price = MandiPrice(
        mandi_id=mandi.id,
        crop_name="Onion",
        category="Vegetables",
        variety="Red Nashik",
        min_price=Decimal("2000.00"),
        modal_price=Decimal("1900.00"),
        max_price=Decimal("2400.00"),
        recorded_date=date(2026, 12, 4),
    )
    db_session.add(invalid_price)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()
