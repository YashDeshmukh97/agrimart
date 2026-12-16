from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
import threading
import time

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, select, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import sessionmaker

from app.core.exceptions import AppException
from app.models import (
    Bid,
    BidNegotiation,
    CropListing,
    GroupPool,
    GroupPoolMember,
    Notification,
    Order,
    OrderHistory,
    Payment,
    PaymentRefund,
    PaymentWebhookEvent,
    RefreshToken,
    User,
)
from app.schemas.auth import RefreshRequest, RegisterRequest
from app.schemas.bid import BidDecisionRequest, CounterofferRequest, PlaceBidRequest
from app.schemas.crop import CropCreateRequest
from app.schemas.order import OrderCancelRequest
from app.schemas.payment import (
    CreateRefundRequest,
    VerifyPaymentRequest,
)
from app.services.auth_service import refresh_user_tokens, register_user
from app.services.bid_service import (
    accept_bid_by_farmer,
    place_bid,
    reject_bid_by_farmer,
    submit_buyer_counteroffer,
    submit_farmer_counteroffer,
    withdraw_bid,
)
from app.services.order_service import (
    cancel_order,
    confirm_order_by_farmer,
    convert_bid_to_order,
    update_order_status_by_farmer,
)
from app.services.payment_providers import RazorpayPaymentProvider
from app.services.payment_service import (
    initiate_order_payment,
    initiate_refund,
    process_webhook,
    verify_order_payment,
)
from app.services.crop_service import (
    create_crop_listing,
    delete_crop_listing,
    get_farmer_dashboard_summary,
    lock_crop_for_transaction,
    update_crop_status,
)
from app.services.marketplace_service import (
    get_buyer_dashboard_summary,
    get_marketplace_categories,
    get_marketplace_crop_detail,
    list_marketplace_crops,
)

PG_ADMIN_URL = "postgresql+psycopg://mandimitra:mandimitra_dev_only@localhost:5432/postgres"
PG_TEST_DB_NAME = "mandimitra_test_concurrency"
PG_TEST_DB_URL = (
    f"postgresql+psycopg://mandimitra:mandimitra_dev_only@localhost:5432/{PG_TEST_DB_NAME}"
)


def _create_isolated_postgres_db() -> bool:
    admin_engine = create_engine(PG_ADMIN_URL, isolation_level="AUTOCOMMIT", future=True)
    try:
        with admin_engine.connect() as conn:
            conn.execute(
                text(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    f"WHERE datname = '{PG_TEST_DB_NAME}' AND pid <> pg_backend_pid()"
                )
            )
            conn.execute(text(f"DROP DATABASE IF EXISTS {PG_TEST_DB_NAME}"))
            conn.execute(text(f"CREATE DATABASE {PG_TEST_DB_NAME}"))
        return True
    except OperationalError:
        return False
    finally:
        admin_engine.dispose()


def _drop_isolated_postgres_db() -> None:
    admin_engine = create_engine(PG_ADMIN_URL, isolation_level="AUTOCOMMIT", future=True)
    try:
        with admin_engine.connect() as conn:
            conn.execute(
                text(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    f"WHERE datname = '{PG_TEST_DB_NAME}' AND pid <> pg_backend_pid()"
                )
            )
            conn.execute(text(f"DROP DATABASE IF EXISTS {PG_TEST_DB_NAME}"))
    finally:
        admin_engine.dispose()


def test_postgresql_concurrent_refresh_rotation_and_replay_revocation():
    """Verify PostgreSQL SELECT FOR UPDATE + atomic rotation under concurrent threads."""
    if not _create_isolated_postgres_db():
        pytest.skip("PostgreSQL server not reachable on localhost:5432")

    alembic_ini = Path(__file__).resolve().parents[1] / "alembic.ini"
    cfg = Config(str(alembic_ini))
    cfg.set_main_option("sqlalchemy.url", PG_TEST_DB_URL)

    engine = create_engine(PG_TEST_DB_URL, pool_size=8, future=True)
    try:
        # Verify migrations upgrade -> downgrade -> upgrade on real PostgreSQL 16
        command.upgrade(cfg, "head")
        command.downgrade(cfg, "20261204_0001")
        command.upgrade(cfg, "head")

        SessionFactory = sessionmaker(bind=engine, autocommit=False, autoflush=False)

        with SessionFactory() as setup_db:
            tokens = register_user(
                setup_db,
                RegisterRequest(
                    full_name="Postgres Concurrency Farmer",
                    phone="9822222201",
                    password="StrongPassword@123",
                    role="farmer",
                    state="Maharashtra",
                    district="Nashik",
                ),
            )
            initial_refresh = tokens.refresh_token

        def _worker() -> tuple[str, str | None]:
            with SessionFactory() as worker_db:
                try:
                    rotated = refresh_user_tokens(
                        worker_db, RefreshRequest(refresh_token=initial_refresh)
                    )
                    return ("OK", rotated.refresh_token)
                except AppException as exc:
                    return (exc.code, None)

        with ThreadPoolExecutor(max_workers=4) as pool:
            futures = [pool.submit(_worker) for _ in range(4)]
            results = [f.result() for f in futures]

        ok_results = [r for r in results if r[0] == "OK"]
        replay_results = [r for r in results if r[0] == "REFRESH_TOKEN_REUSE_DETECTED"]

        assert len(ok_results) == 1, f"Expected exactly 1 winner, got {results}"
        assert len(replay_results) == 3, f"Expected 3 replay rejections, got {results}"

        # Because concurrent replay occurred, the winning replacement token must also be revoked
        winning_new_refresh = ok_results[0][1]
        assert winning_new_refresh is not None
        with SessionFactory() as verify_db:
            all_rows = verify_db.scalars(select(RefreshToken)).all()
            assert len(all_rows) == 2
            assert all(row.revoked_at is not None for row in all_rows)

            with pytest.raises(AppException) as exc_info:
                refresh_user_tokens(
                    verify_db, RefreshRequest(refresh_token=winning_new_refresh)
                )
            assert exc_info.value.code == "REFRESH_TOKEN_REUSE_DETECTED"
    finally:
        engine.dispose()
        _drop_isolated_postgres_db()
def test_postgresql_concurrent_crop_archive_delete_and_dashboard_sql():
    """Verify PostgreSQL row-level locking on crop_listings and SQL dashboard aggregations."""
    if not _create_isolated_postgres_db():
        pytest.skip("PostgreSQL server not reachable on localhost:5432")

    alembic_ini = Path(__file__).resolve().parents[1] / "alembic.ini"
    cfg = Config(str(alembic_ini))
    cfg.set_main_option("sqlalchemy.url", PG_TEST_DB_URL)

    engine = create_engine(PG_TEST_DB_URL, pool_size=8, future=True)
    try:
        # Exercise Phase 4.1 migration upgrade -> downgrade -> upgrade on PostgreSQL 16
        command.upgrade(cfg, "head")
        command.downgrade(cfg, "20261204_0002")
        command.upgrade(cfg, "head")

        SessionFactory = sessionmaker(bind=engine, autocommit=False, autoflush=False)

        with SessionFactory() as setup_db:
            farmer_tokens = register_user(
                setup_db,
                RegisterRequest(
                    full_name="Postgres Crop Farmer",
                    phone="9822222202",
                    password="StrongPassword@123",
                    role="farmer",
                    state="Maharashtra",
                    district="Nashik",
                ),
            )
            buyer_tokens = register_user(
                setup_db,
                RegisterRequest(
                    full_name="Postgres Crop Buyer",
                    phone="9822222203",
                    password="StrongPassword@123",
                    role="buyer",
                    state="Maharashtra",
                    district="Pune",
                ),
            )
            farmer = setup_db.get(User, farmer_tokens.user.id)
            buyer = setup_db.get(User, buyer_tokens.user.id)
            assert farmer is not None and buyer is not None

            def _make_crop(name: str, category: str, status_val: str = "active"):
                return create_crop_listing(
                    setup_db,
                    farmer,
                    CropCreateRequest(
                        crop_name=name,
                        category=category,
                        quantity=Decimal("20.000"),
                        unit="quintal",
                        min_price_per_unit=Decimal("2500.00"),
                        quality_grade="A",
                        harvest_date=date(2026, 12, 1),
                        available_until=date(2026, 12, 30),
                        state="Maharashtra",
                        district="Nashik",
                        status=status_val,
                    ),
                )

            crop_block_id = _make_crop("Onion", "Vegetables").id
            crop_pool_race_id = _make_crop("Wheat", "Grains").id
            crop_bid_race_id = _make_crop("Soybean", "Oilseeds").id
            _make_crop("Draft Pulses", "Pulses", status_val="draft")

            pool = GroupPool(
                creator_id=farmer.id,
                title="Nashik Wheat Pool",
                crop_name="Wheat",
                category="Grains",
                quality_grade="A",
                target_quantity=Decimal("100.000"),
                unit="quintal",
                target_price_per_unit=Decimal("2600.00"),
                state="Maharashtra",
                district="Nashik",
                deadline_at=datetime.now(timezone.utc) + timedelta(days=5),
            )
            setup_db.add(pool)
            setup_db.commit()
            farmer_id = farmer.id
            buyer_id = buyer.id
            pool_id = pool.id

        # 1. Deterministic PostgreSQL FOR UPDATE lock test:
        #    Buyer locks crop_block_id first; Farmer delete must WAIT, then observe committed Bid.
        locked_event = threading.Event()

        def _buyer_lock_then_bid() -> str:
            with SessionFactory() as buyer_db:
                locked_crop = lock_crop_for_transaction(buyer_db, crop_block_id)
                assert locked_crop.status == "active"
                locked_event.set()
                time.sleep(0.25)
                buyer_db.add(
                    Bid(
                        listing_id=crop_block_id,
                        buyer_id=buyer_id,
                        quantity_requested=Decimal("5.000"),
                        offered_price_per_unit=Decimal("2550.00"),
                        total_amount=Decimal("12750.00"),
                        status="pending",
                    )
                )
                buyer_db.commit()
                return "BID_COMMITTED"

        def _farmer_delete_after_lock() -> str:
            locked_event.wait(timeout=5)
            with SessionFactory() as farmer_db:
                farmer_obj = farmer_db.get(User, farmer_id)
                assert farmer_obj is not None
                try:
                    delete_crop_listing(farmer_db, crop_block_id, farmer_obj)
                    return "DELETED"
                except AppException as exc:
                    farmer_db.rollback()
                    return exc.code

        with ThreadPoolExecutor(max_workers=2) as executor:
            f_buyer = executor.submit(_buyer_lock_then_bid)
            f_farmer = executor.submit(_farmer_delete_after_lock)
            assert f_buyer.result() == "BID_COMMITTED"
            assert f_farmer.result() == "CROP_HAS_ACTIVE_REFERENCES"

        # 2. Simultaneous barrier race: archive vs GroupPoolMember creation under lock_crop_for_transaction
        barrier_pool = threading.Barrier(2)

        def _farmer_archive_race() -> str:
            barrier_pool.wait(timeout=5)
            with SessionFactory() as farmer_db:
                farmer_obj = farmer_db.get(User, farmer_id)
                assert farmer_obj is not None
                try:
                    update_crop_status(farmer_db, crop_pool_race_id, farmer_obj, "archived")
                    return "ARCHIVED"
                except AppException as exc:
                    farmer_db.rollback()
                    return exc.code

        def _pool_join_race() -> str:
            barrier_pool.wait(timeout=5)
            with SessionFactory() as pool_db:
                try:
                    locked_crop = lock_crop_for_transaction(pool_db, crop_pool_race_id)
                    if locked_crop.status != "active":
                        pool_db.rollback()
                        return "CROP_NOT_ACTIVE"
                    pool_db.add(
                        GroupPoolMember(
                            pool_id=pool_id,
                            farmer_id=farmer_id,
                            crop_listing_id=crop_pool_race_id,
                            contributed_quantity=Decimal("10.000"),
                            share_percentage=Decimal("10.00"),
                            status="joined",
                        )
                    )
                    pool_db.commit()
                    return "JOINED"
                except AppException as exc:
                    pool_db.rollback()
                    return exc.code

        with ThreadPoolExecutor(max_workers=2) as executor:
            r_arch = executor.submit(_farmer_archive_race)
            r_join = executor.submit(_pool_join_race)
            arch_res, join_res = r_arch.result(), r_join.result()

        assert (arch_res == "ARCHIVED" and join_res == "CROP_NOT_ACTIVE") or (
            arch_res == "ACTIVE_RELATIONS_EXIST" and join_res == "JOINED"
        ), f"Unexpected pool vs archive outcome: arch={arch_res}, join={join_res}"

        # 3. Simultaneous barrier race: delete vs Bid creation under lock_crop_for_transaction
        barrier_bid = threading.Barrier(2)

        def _farmer_delete_race() -> str:
            barrier_bid.wait(timeout=5)
            with SessionFactory() as farmer_db:
                farmer_obj = farmer_db.get(User, farmer_id)
                assert farmer_obj is not None
                try:
                    delete_crop_listing(farmer_db, crop_bid_race_id, farmer_obj)
                    return "DELETED"
                except AppException as exc:
                    farmer_db.rollback()
                    return exc.code

        def _buyer_bid_race() -> str:
            barrier_bid.wait(timeout=5)
            with SessionFactory() as buyer_db:
                try:
                    locked_crop = lock_crop_for_transaction(buyer_db, crop_bid_race_id)
                    if locked_crop.status != "active":
                        buyer_db.rollback()
                        return "CROP_NOT_ACTIVE"
                    buyer_db.add(
                        Bid(
                            listing_id=crop_bid_race_id,
                            buyer_id=buyer_id,
                            quantity_requested=Decimal("5.000"),
                            offered_price_per_unit=Decimal("2500.00"),
                            total_amount=Decimal("12500.00"),
                            status="pending",
                        )
                    )
                    buyer_db.commit()
                    return "BID_CREATED"
                except AppException as exc:
                    buyer_db.rollback()
                    return exc.code

        with ThreadPoolExecutor(max_workers=2) as executor:
            r_del = executor.submit(_farmer_delete_race)
            r_bid = executor.submit(_buyer_bid_race)
            del_res, bid_res = r_del.result(), r_bid.result()

        assert (del_res == "DELETED" and bid_res == "CROP_NOT_FOUND") or (
            del_res == "CROP_HAS_ACTIVE_REFERENCES" and bid_res == "BID_CREATED"
        ), f"Unexpected delete vs bid outcome: del={del_res}, bid={bid_res}"

        # 4. Verify SQL dashboard aggregation on real PostgreSQL 16
        with SessionFactory() as verify_db:
            farmer_obj = verify_db.get(User, farmer_id)
            buyer_obj = verify_db.get(User, buyer_id)
            assert farmer_obj is not None and buyer_obj is not None
            pg_summary = get_farmer_dashboard_summary(verify_db, farmer_obj)
            assert pg_summary.draft_listings == 1
            assert pg_summary.incoming_open_bids >= 1
            assert sum(c.estimated_value for c in pg_summary.category_breakdown) == pg_summary.estimated_active_value
            assert all(c.category != "Pulses" for c in pg_summary.category_breakdown)

            # 5. Verify Phase 5 PostgreSQL marketplace filtering, sorting, categories & buyer summary
            buyer_summary = get_buyer_dashboard_summary(verify_db, buyer_obj)
            assert buyer_summary.available_crop_listings >= 1
            assert buyer_summary.active_farmers == 1
            assert all(c.status == "active" for c in buyer_summary.recent_crops)

            categories = get_marketplace_categories(verify_db)
            assert all(c.category != "Pulses" for c in categories)

            filtered = list_marketplace_crops(
                verify_db,
                search="Nashik",
                sort_by="price_asc",
                page=1,
                page_size=10,
            )
            assert filtered.total == buyer_summary.available_crop_listings
            detail = get_marketplace_crop_detail(verify_db, crop_block_id)
            assert detail.crop_name == "Onion"
            assert detail.farmer.display_name == "Postgres Crop Farmer"
    finally:
        engine.dispose()
        _drop_isolated_postgres_db()
def test_postgresql_phase6_bidding_concurrency():
    """Verify PostgreSQL parent-first row locking (crop_listings -> bids) across all 7 concurrency races."""
    if not _create_isolated_postgres_db():
        pytest.skip("PostgreSQL server not reachable on localhost:5432")

    alembic_ini = Path(__file__).resolve().parents[1] / "alembic.ini"
    cfg = Config(str(alembic_ini))
    cfg.set_main_option("sqlalchemy.url", PG_TEST_DB_URL)

    engine = create_engine(PG_TEST_DB_URL, pool_size=10, future=True)
    try:
        command.upgrade(cfg, "head")
        SessionFactory = sessionmaker(bind=engine, autocommit=False, autoflush=False)

        with SessionFactory() as setup_db:
            f_tok = register_user(
                setup_db,
                RegisterRequest(
                    full_name="PG Bid Farmer",
                    phone="9822222301",
                    password="StrongPassword@123",
                    role="farmer",
                    state="Maharashtra",
                    district="Nashik",
                ),
            )
            b1_tok = register_user(
                setup_db,
                RegisterRequest(
                    full_name="PG Buyer One",
                    phone="9822222302",
                    password="StrongPassword@123",
                    role="buyer",
                    state="Maharashtra",
                    district="Pune",
                ),
            )
            b2_tok = register_user(
                setup_db,
                RegisterRequest(
                    full_name="PG Buyer Two",
                    phone="9822222303",
                    password="StrongPassword@123",
                    role="buyer",
                    state="Maharashtra",
                    district="Mumbai",
                ),
            )
            farmer = setup_db.get(User, f_tok.user.id)
            buyer1 = setup_db.get(User, b1_tok.user.id)
            buyer2 = setup_db.get(User, b2_tok.user.id)
            assert farmer is not None and buyer1 is not None and buyer2 is not None

            def _make_crop(name: str):
                return create_crop_listing(
                    setup_db,
                    farmer,
                    CropCreateRequest(
                        crop_name=name,
                        category="Vegetables",
                        quantity=Decimal("50.000"),
                        unit="quintal",
                        min_price_per_unit=Decimal("2200.00"),
                        quality_grade="A",
                        harvest_date=date(2026, 12, 1),
                        state="Maharashtra",
                        district="Nashik",
                        status="active",
                    ),
                ).id

            crop_multi_id = _make_crop("Onion Multi")
            crop_arch_race_id = _make_crop("Onion Archive Race")
            crop_accept_race_id = _make_crop("Onion Accept Unavail")
            farmer_id, buyer1_id, buyer2_id = farmer.id, buyer1.id, buyer2.id

        # 1. Two buyers submit bids simultaneously for the same crop
        barrier_two_bids = threading.Barrier(2)

        def _submit_bid(b_id, price: str) -> str:
            barrier_two_bids.wait(timeout=5)
            with SessionFactory() as db:
                b_obj = db.get(User, b_id)
                assert b_obj is not None
                res = place_bid(
                    db,
                    b_obj,
                    PlaceBidRequest(
                        listing_id=crop_multi_id,
                        offered_price_per_unit=Decimal(price),
                        quantity_requested=Decimal("10.000"),
                        message="Simultaneous buyer offer",
                    ),
                )
                return str(res.id)

        with ThreadPoolExecutor(max_workers=2) as pool:
            f1 = pool.submit(_submit_bid, buyer1_id, "2100.00")
            f2 = pool.submit(_submit_bid, buyer2_id, "2150.00")
            bid_a_id, bid_b_id = f1.result(), f2.result()
            assert bid_a_id != bid_b_id

        # 2. Farmer accepts a bid while Buyer attempts to withdraw it simultaneously
        barrier_aw = threading.Barrier(2)

        def _farmer_accept(b_uuid) -> str:
            barrier_aw.wait(timeout=5)
            with SessionFactory() as db:
                f_obj = db.get(User, farmer_id)
                assert f_obj is not None
                try:
                    accept_bid_by_farmer(db, f_obj, b_uuid)
                    return "ACCEPTED"
                except AppException as exc:
                    db.rollback()
                    return exc.code

        def _buyer_withdraw(b_uuid, b_user_id) -> str:
            barrier_aw.wait(timeout=5)
            with SessionFactory() as db:
                b_obj = db.get(User, b_user_id)
                assert b_obj is not None
                try:
                    withdraw_bid(db, b_obj, b_uuid)
                    return "WITHDRAWN"
                except AppException as exc:
                    db.rollback()
                    return exc.code

        with ThreadPoolExecutor(max_workers=2) as pool:
            ra = pool.submit(_farmer_accept, bid_a_id)
            rw = pool.submit(_buyer_withdraw, bid_a_id, buyer1_id)
            acc_res, wd_res = ra.result(), rw.result()

        assert (acc_res == "ACCEPTED" and wd_res == "INVALID_BID_TRANSITION") or (
            acc_res == "INVALID_BID_TRANSITION" and wd_res == "WITHDRAWN"
        ), f"Unexpected accept vs withdraw outcome: acc={acc_res}, wd={wd_res}"

        # 3. Two simultaneous farmer counteroffers attempt to update the same bid (bid_b)
        barrier_dc = threading.Barrier(2)

        def _farmer_counter(b_uuid, price: str) -> str:
            barrier_dc.wait(timeout=5)
            with SessionFactory() as db:
                f_obj = db.get(User, farmer_id)
                assert f_obj is not None
                try:
                    submit_farmer_counteroffer(
                        db,
                        f_obj,
                        b_uuid,
                        CounterofferRequest(proposed_price_per_unit=Decimal(price)),
                    )
                    return "COUNTERED"
                except AppException as exc:
                    db.rollback()
                    return exc.code

        with ThreadPoolExecutor(max_workers=2) as pool:
            c_r1 = pool.submit(_farmer_counter, bid_b_id, "2220.00")
            c_r2 = pool.submit(_farmer_counter, bid_b_id, "2250.00")
            counters = sorted([c_r1.result(), c_r2.result()])
        assert counters == ["AWAITING_BUYER_RESPONSE", "COUNTERED"], counters

        # 4. Buyer responds to counteroffer while Farmer rejects the same bid_b simultaneously
        barrier_cr = threading.Barrier(2)

        def _buyer_revise() -> str:
            barrier_cr.wait(timeout=5)
            with SessionFactory() as db:
                b_obj = db.get(User, buyer2_id)
                assert b_obj is not None
                try:
                    submit_buyer_counteroffer(
                        db,
                        b_obj,
                        bid_b_id,
                        CounterofferRequest(proposed_price_per_unit=Decimal("2180.00")),
                    )
                    return "BUYER_REVISED"
                except AppException as exc:
                    db.rollback()
                    return exc.code

        def _farmer_reject() -> str:
            barrier_cr.wait(timeout=5)
            with SessionFactory() as db:
                f_obj = db.get(User, farmer_id)
                assert f_obj is not None
                try:
                    reject_bid_by_farmer(db, f_obj, bid_b_id, BidDecisionRequest(message="Rejected"))
                    return "FARMER_REJECTED"
                except AppException as exc:
                    db.rollback()
                    return exc.code

        with ThreadPoolExecutor(max_workers=2) as pool:
            rb = pool.submit(_buyer_revise)
            rf = pool.submit(_farmer_reject)
            br_res, fr_res = rb.result(), rf.result()

        # Either farmer rejected first (buyer gets INVALID_BID_TRANSITION), OR buyer revised first and farmer rejected after (both valid, terminal = rejected)
        assert fr_res == "FARMER_REJECTED"
        assert br_res in ("BUYER_REVISED", "INVALID_BID_TRANSITION")

        # 5. Listing is archived while a buyer attempts to submit a bid simultaneously
        barrier_arch = threading.Barrier(2)

        def _archive_crop() -> str:
            barrier_arch.wait(timeout=5)
            with SessionFactory() as db:
                f_obj = db.get(User, farmer_id)
                assert f_obj is not None
                try:
                    update_crop_status(db, crop_arch_race_id, f_obj, "archived")
                    return "ARCHIVED"
                except AppException as exc:
                    db.rollback()
                    return exc.code

        def _bid_during_archive() -> str:
            barrier_arch.wait(timeout=5)
            with SessionFactory() as db:
                b_obj = db.get(User, buyer1_id)
                assert b_obj is not None
                try:
                    place_bid(
                        db,
                        b_obj,
                        PlaceBidRequest(
                            listing_id=crop_arch_race_id,
                            offered_price_per_unit=Decimal("2100.00"),
                            quantity_requested=Decimal("5.000"),
                        ),
                    )
                    return "BID_CREATED"
                except AppException as exc:
                    db.rollback()
                    return exc.code

        with ThreadPoolExecutor(max_workers=2) as pool:
            ra_crop = pool.submit(_archive_crop)
            rb_crop = pool.submit(_bid_during_archive)
            arch_out, bid_out = ra_crop.result(), rb_crop.result()

        assert (arch_out == "ARCHIVED" and bid_out == "LISTING_UNAVAILABLE") or (
            arch_out == "ACTIVE_RELATIONS_EXIST" and bid_out == "BID_CREATED"
        ), f"Unexpected archive vs place_bid outcome: arch={arch_out}, bid={bid_out}"

        # 6. Listing becomes unavailable while farmer attempts to accept a bid
        with SessionFactory() as db:
            b_obj = db.get(User, buyer1_id)
            assert b_obj is not None
            bid_u = place_bid(
                db,
                b_obj,
                PlaceBidRequest(
                    listing_id=crop_accept_race_id,
                    offered_price_per_unit=Decimal("2200.00"),
                    quantity_requested=Decimal("10.000"),
                ),
            )
            bid_unavail_id = bid_u.id
            # Simulate crop becoming depleted/sold concurrently before accept
            crop_row = db.get(CropListing, crop_accept_race_id)
            assert crop_row is not None
            crop_row.status = "sold"
            db.commit()

        with SessionFactory() as db:
            f_obj = db.get(User, farmer_id)
            assert f_obj is not None
            with pytest.raises(AppException) as exc_info:
                accept_bid_by_farmer(db, f_obj, bid_unavail_id)
            assert exc_info.value.code == "LISTING_UNAVAILABLE"

        # 7. Repeated simultaneous requests attempt to accept the same pending bid (3 threads)
        with SessionFactory() as db:
            b_obj = db.get(User, buyer2_id)
            assert b_obj is not None
            repeat_bid = place_bid(
                db,
                b_obj,
                PlaceBidRequest(
                    listing_id=crop_multi_id,
                    offered_price_per_unit=Decimal("2210.00"),
                    quantity_requested=Decimal("8.000"),
                ),
            )
            repeat_bid_id = repeat_bid.id

        barrier_rep = threading.Barrier(3)

        def _repeat_accept() -> str:
            barrier_rep.wait(timeout=5)
            with SessionFactory() as db:
                f_obj = db.get(User, farmer_id)
                assert f_obj is not None
                try:
                    accept_bid_by_farmer(db, f_obj, repeat_bid_id)
                    return "ACCEPTED"
                except AppException as exc:
                    db.rollback()
                    return exc.code

        with ThreadPoolExecutor(max_workers=3) as pool:
            rep_results = [f.result() for f in [pool.submit(_repeat_accept) for _ in range(3)]]
        assert rep_results.count("ACCEPTED") == 1, rep_results
        assert rep_results.count("INVALID_BID_TRANSITION") == 2, rep_results

        with SessionFactory() as verify_db:
            accept_events = verify_db.scalars(
                select(BidNegotiation).where(
                    BidNegotiation.bid_id == repeat_bid_id,
                    BidNegotiation.action == "accept",
                )
            ).all()
            assert len(accept_events) == 1
            notifs = verify_db.scalars(
                select(Notification).where(Notification.reference_id == repeat_bid_id)
            ).all()
            assert len(notifs) == 2
    finally:
        engine.dispose()
        _drop_isolated_postgres_db()
def test_postgresql_phase7_order_concurrency():
    """Verify PostgreSQL parent-first locking, sequence numbers, and inventory invariants across all 7 races."""
    if not _create_isolated_postgres_db():
        pytest.skip("PostgreSQL server not reachable on localhost:5432")

    alembic_ini = Path(__file__).resolve().parents[1] / "alembic.ini"
    cfg = Config(str(alembic_ini))
    cfg.set_main_option("sqlalchemy.url", PG_TEST_DB_URL)

    engine = create_engine(PG_TEST_DB_URL, pool_size=10, future=True)
    try:
        # Exercise Phase 7 migration upgrade -> downgrade -> upgrade on PostgreSQL 16
        command.upgrade(cfg, "head")
        command.downgrade(cfg, "20261204_0003")
        command.upgrade(cfg, "head")

        SessionFactory = sessionmaker(bind=engine, autocommit=False, autoflush=False)

        with SessionFactory() as setup_db:
            f_tok = register_user(
                setup_db,
                RegisterRequest(
                    full_name="PG Order Farmer",
                    phone="9822222401",
                    password="StrongPassword@123",
                    role="farmer",
                    state="Maharashtra",
                    district="Nashik",
                ),
            )
            b1_tok = register_user(
                setup_db,
                RegisterRequest(
                    full_name="PG Order Buyer 1",
                    phone="9822222402",
                    password="StrongPassword@123",
                    role="buyer",
                    state="Maharashtra",
                    district="Pune",
                ),
            )
            b2_tok = register_user(
                setup_db,
                RegisterRequest(
                    full_name="PG Order Buyer 2",
                    phone="9822222403",
                    password="StrongPassword@123",
                    role="buyer",
                    state="Maharashtra",
                    district="Mumbai",
                ),
            )
            farmer = setup_db.get(User, f_tok.user.id)
            buyer1 = setup_db.get(User, b1_tok.user.id)
            buyer2 = setup_db.get(User, b2_tok.user.id)
            assert farmer and buyer1 and buyer2

            def _make_crop(name: str, qty: str):
                return create_crop_listing(
                    setup_db,
                    farmer,
                    CropCreateRequest(
                        crop_name=name,
                        category="Vegetables",
                        quantity=Decimal(qty),
                        unit="quintal",
                        min_price_per_unit=Decimal("2200.00"),
                        quality_grade="A",
                        harvest_date=date(2026, 12, 1),
                        state="Maharashtra",
                        district="Nashik",
                        status="active",
                    ),
                ).id

            def _accept_bid(buyer_obj: User, crop_uuid, qty: str, price: str = "2100.00"):
                b = place_bid(
                    setup_db,
                    buyer_obj,
                    PlaceBidRequest(
                        listing_id=crop_uuid,
                        offered_price_per_unit=Decimal(price),
                        quantity_requested=Decimal(qty),
                    ),
                )
                return accept_bid_by_farmer(setup_db, farmer, b.id).id

            crop_id_dup = _make_crop("Dup Retry Onion", "20.000")
            bid_dup = _accept_bid(buyer1, crop_id_dup, "8.000")

            crop_id_comp = _make_crop("Compete Onion", "10.000")
            bid_comp_a = _accept_bid(buyer1, crop_id_comp, "8.000")
            bid_comp_b = _accept_bid(buyer2, crop_id_comp, "7.000")

            crop_id_cancel_race = _make_crop("Cancel Convert Race", "10.000")
            bid_cr_1 = _accept_bid(buyer1, crop_id_cancel_race, "7.000")
            bid_cr_2 = _accept_bid(buyer2, crop_id_cancel_race, "8.000")

            crop_id_status_race = _make_crop("Status Cancel Race", "15.000")
            bid_sr = _accept_bid(buyer1, crop_id_status_race, "5.000")

            crop_id_arch_race = _make_crop("Arch Convert Race", "12.000")
            bid_arch = _accept_bid(buyer1, crop_id_arch_race, "4.000")

            farmer_id, buyer1_id, buyer2_id = farmer.id, buyer1.id, buyer2.id

        # 1 & 6. Repeated / concurrent order conversion for the SAME accepted bid (3 threads)
        barrier_dup = threading.Barrier(3)

        def _convert_dup() -> str:
            barrier_dup.wait(timeout=5)
            with SessionFactory() as db:
                b_obj = db.get(User, buyer1_id)
                assert b_obj is not None
                res = convert_bid_to_order(db, b_obj, bid_dup)
                return res.order_number

        with ThreadPoolExecutor(max_workers=3) as pool:
            dup_numbers = [f.result() for f in [pool.submit(_convert_dup) for _ in range(3)]]
        assert len(set(dup_numbers)) == 1, dup_numbers
        with SessionFactory() as db:
            c = db.get(CropListing, crop_id_dup)
            assert c is not None and c.quantity == Decimal("12.000")

        # 2. Two different accepted bids competing for last available quantity (10q vs 8q + 7q)
        barrier_comp = threading.Barrier(2)

        def _convert_comp(u_id, b_uuid) -> tuple[str, str]:
            barrier_comp.wait(timeout=5)
            with SessionFactory() as db:
                u_obj = db.get(User, u_id)
                assert u_obj is not None
                try:
                    res = convert_bid_to_order(db, u_obj, b_uuid)
                    return ("OK", res.order_number)
                except AppException as exc:
                    db.rollback()
                    return (exc.code, "")

        with ThreadPoolExecutor(max_workers=2) as pool:
            rc1 = pool.submit(_convert_comp, buyer1_id, bid_comp_a)
            rc2 = pool.submit(_convert_comp, buyer2_id, bid_comp_b)
            comp_results = [rc1.result(), rc2.result()]
        statuses = sorted([r[0] for r in comp_results])
        assert statuses == ["INSUFFICIENT_LISTING_QUANTITY", "OK"], comp_results
        with SessionFactory() as db:
            c = db.get(CropListing, crop_id_comp)
            assert c is not None and c.quantity in (Decimal("2.000"), Decimal("3.000"))

        # 3. Two simultaneous cancellation requests on the same order
        with SessionFactory() as db:
            b_obj = db.get(User, buyer1_id)
            assert b_obj is not None
            ord_cr1 = convert_bid_to_order(db, b_obj, bid_cr_1)
            ord_cr1_id = ord_cr1.id

        barrier_dbl_cancel = threading.Barrier(2)

        def _cancel_dup() -> str:
            barrier_dbl_cancel.wait(timeout=5)
            with SessionFactory() as db:
                b_obj = db.get(User, buyer1_id)
                assert b_obj is not None
                try:
                    cancel_order(db, b_obj, ord_cr1_id, OrderCancelRequest(reason="Concurrent cancel"))
                    return "CANCELLED"
                except AppException as exc:
                    db.rollback()
                    return exc.code

        with ThreadPoolExecutor(max_workers=2) as pool:
            dc1 = pool.submit(_cancel_dup)
            dc2 = pool.submit(_cancel_dup)
            dc_res = sorted([dc1.result(), dc2.result()])
        assert dc_res == ["CANCELLED", "ORDER_ALREADY_CANCELLED"], dc_res
        with SessionFactory() as db:
            c = db.get(CropListing, crop_id_cancel_race)
            assert c is not None and c.quantity == Decimal("10.000")

        # 4. Cancellation racing with another order conversion for remaining stock
        # First take 7q with a new order, leaving 3q; then race Cancel(7q) vs Convert(8q)
        with SessionFactory() as db:
            f_obj = db.get(User, farmer_id)
            b1_obj = db.get(User, buyer1_id)
            assert f_obj and b1_obj
            new_b = place_bid(
                db,
                b1_obj,
                PlaceBidRequest(
                    listing_id=crop_id_cancel_race,
                    offered_price_per_unit=Decimal("2150.00"),
                    quantity_requested=Decimal("7.000"),
                ),
            )
            accept_bid_by_farmer(db, f_obj, new_b.id)
            ord_cr_active_id = convert_bid_to_order(db, b1_obj, new_b.id).id

        barrier_cc = threading.Barrier(2)

        def _do_cancel_cr() -> str:
            barrier_cc.wait(timeout=5)
            with SessionFactory() as db:
                b1_obj = db.get(User, buyer1_id)
                assert b1_obj
                cancel_order(db, b1_obj, ord_cr_active_id)
                return "CANCELLED"

        def _do_convert_cr2() -> str:
            barrier_cc.wait(timeout=5)
            with SessionFactory() as db:
                b2_obj = db.get(User, buyer2_id)
                assert b2_obj
                try:
                    convert_bid_to_order(db, b2_obj, bid_cr_2)
                    return "CONVERTED"
                except AppException as exc:
                    db.rollback()
                    return exc.code

        with ThreadPoolExecutor(max_workers=2) as pool:
            r_can = pool.submit(_do_cancel_cr)
            r_con = pool.submit(_do_convert_cr2)
            can_out, con_out = r_can.result(), r_con.result()
        assert can_out == "CANCELLED"
        assert con_out in ("CONVERTED", "INSUFFICIENT_LISTING_QUANTITY")
        with SessionFactory() as db:
            c = db.get(CropListing, crop_id_cancel_race)
            assert c is not None
            expected_qty = Decimal("2.000") if con_out == "CONVERTED" else Decimal("10.000")
            assert c.quantity == expected_qty

        # 5. Order status update (processing -> ready_for_pickup) racing with buyer cancellation
        with SessionFactory() as db:
            b1_obj = db.get(User, buyer1_id)
            f_obj = db.get(User, farmer_id)
            assert b1_obj and f_obj
            sr_ord_id = convert_bid_to_order(db, b1_obj, bid_sr).id
            confirm_order_by_farmer(db, f_obj, sr_ord_id)
            update_order_status_by_farmer(db, f_obj, sr_ord_id, "processing")

        barrier_sc = threading.Barrier(2)

        def _advance_ready() -> str:
            barrier_sc.wait(timeout=5)
            with SessionFactory() as db:
                f_obj = db.get(User, farmer_id)
                assert f_obj
                try:
                    update_order_status_by_farmer(db, f_obj, sr_ord_id, "ready_for_pickup")
                    return "READY"
                except AppException as exc:
                    db.rollback()
                    return exc.code

        def _cancel_sr() -> str:
            barrier_sc.wait(timeout=5)
            with SessionFactory() as db:
                b1_obj = db.get(User, buyer1_id)
                assert b1_obj
                try:
                    cancel_order(db, b1_obj, sr_ord_id)
                    return "CANCELLED"
                except AppException as exc:
                    db.rollback()
                    return exc.code

        with ThreadPoolExecutor(max_workers=2) as pool:
            sr_r1 = pool.submit(_advance_ready)
            sr_r2 = pool.submit(_cancel_sr)
            ready_out, cancel_out = sr_r1.result(), sr_r2.result()
        assert (ready_out == "READY" and cancel_out == "CANCELLATION_NOT_ALLOWED") or (
            ready_out == "INVALID_ORDER_TRANSITION" and cancel_out == "CANCELLED"
        ), (ready_out, cancel_out)

        # 7. Crop archival racing with order conversion
        # Note: an accepted bid already blocks archival via ACTIVE_RELATIONS_EXIST,
        # and if somehow status changed concurrently, lock guarantees consistency.
        barrier_ac = threading.Barrier(2)

        def _try_archive() -> str:
            barrier_ac.wait(timeout=5)
            with SessionFactory() as db:
                f_obj = db.get(User, farmer_id)
                assert f_obj
                try:
                    update_crop_status(db, crop_id_arch_race, f_obj, "archived")
                    return "ARCHIVED"
                except AppException as exc:
                    db.rollback()
                    return exc.code

        def _try_convert_arch() -> str:
            barrier_ac.wait(timeout=5)
            with SessionFactory() as db:
                b1_obj = db.get(User, buyer1_id)
                assert b1_obj
                try:
                    convert_bid_to_order(db, b1_obj, bid_arch)
                    return "CONVERTED"
                except AppException as exc:
                    db.rollback()
                    return exc.code

        with ThreadPoolExecutor(max_workers=2) as pool:
            f_arch = pool.submit(_try_archive)
            f_conv = pool.submit(_try_convert_arch)
            a_out, c_out = f_arch.result(), f_conv.result()
        assert a_out == "ACTIVE_RELATIONS_EXIST" and c_out == "CONVERTED", (a_out, c_out)

        # Verify distinct sequence-generated MM-YYYY-NNNNNN order numbers & OrderHistory rows
        with SessionFactory() as db:
            all_orders = db.scalars(select(Order)).all()
            order_nums = [o.order_number for o in all_orders]
            assert len(order_nums) == len(set(order_nums))
            assert all(num.startswith("MM-") for num in order_nums)
            assert db.scalar(select(OrderHistory.id).limit(1)) is not None
    finally:
        engine.dispose()
        _drop_isolated_postgres_db()
def test_postgresql_phase8_payment_concurrency():
    """Verify PostgreSQL 16 locking, partial unique primary capture, webhooks, and refund races."""
    import hashlib
    import hmac
    import json
    import httpx

    if not _create_isolated_postgres_db():
        pytest.skip("PostgreSQL not reachable on localhost:5432")

    engine = create_engine(PG_TEST_DB_URL, pool_pre_ping=True, future=True)
    try:
        alembic_ini = Path(__file__).resolve().parents[1] / "alembic.ini"
        cfg = Config(str(alembic_ini))
        cfg.set_main_option("sqlalchemy.url", PG_TEST_DB_URL)
        command.upgrade(cfg, "head")

        SessionFactory = sessionmaker(
            bind=engine,
            autocommit=False,
            autoflush=False,
            expire_on_commit=False,
        )

        key_id = "rzp_test_pg_conc_111"
        key_secret = "pg_conc_key_secret_123456"
        wh_secret = "pg_conc_wh_secret_abcdef"
        gw_lock = threading.Lock()
        gw_seq = {"order": 0, "refund": 0}
        gw_payments: dict[str, dict] = {}

        def _sign_checkout(order_id: str, payment_id: str) -> str:
            return hmac.new(
                key_secret.encode("utf-8"),
                f"{order_id}|{payment_id}".encode("utf-8"),
                hashlib.sha256,
            ).hexdigest()

        def _sign_webhook(raw_body: bytes) -> str:
            return hmac.new(wh_secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()

        def _gw_handler(request: httpx.Request) -> httpx.Response:
            time.sleep(0.01)
            path = request.url.path
            if request.method == "POST" and path.endswith("/v1/orders"):
                body = json.loads(request.content.decode("utf-8"))
                with gw_lock:
                    gw_seq["order"] += 1
                    oid = f"order_pg_{gw_seq['order']:04d}"
                return httpx.Response(
                    200,
                    json={
                        "id": oid,
                        "entity": "order",
                        "amount": body["amount"],
                        "currency": body["currency"],
                        "receipt": body["receipt"],
                        "status": "created",
                    },
                )
            if request.method == "GET" and "/v1/payments/" in path:
                pid = path.rsplit("/", 1)[-1]
                data = gw_payments.get(pid)
                return httpx.Response(200 if data else 404, json=data or {"error": {"description": "not found"}})
            if request.method == "POST" and path.endswith("/refund"):
                body = json.loads(request.content.decode("utf-8"))
                with gw_lock:
                    gw_seq["refund"] += 1
                    rid = f"rfnd_pg_{gw_seq['refund']:04d}"
                return httpx.Response(
                    200,
                    json={
                        "id": rid,
                        "entity": "refund",
                        "payment_id": path.split("/")[-2],
                        "amount": body["amount"],
                        "currency": "INR",
                        "status": "processed",
                    },
                )
            return httpx.Response(404)

        def _provider() -> RazorpayPaymentProvider:
            return RazorpayPaymentProvider(
                key_id=key_id,
                key_secret=key_secret,
                webhook_secret=wh_secret,
                transport=httpx.MockTransport(_gw_handler),
            )

        def _make_placed_order(db, farmer_id, buyer_id, qty="10.000") -> tuple[str, str]:
            crop = create_crop_listing(
                db,
                db.get(User, farmer_id),
                CropCreateRequest(
                    crop_name="Turmeric",
                    category="Spices",
                    quantity=Decimal("30.000"),
                    unit="quintal",
                    min_price_per_unit=Decimal("6000.00"),
                    quality_grade="A",
                    harvest_date=date(2026, 12, 1),
                    state="Maharashtra",
                    district="Sangli",
                    status="active",
                ),
            )
            bid = place_bid(
                db,
                db.get(User, buyer_id),
                PlaceBidRequest(
                    listing_id=crop.id,
                    offered_price_per_unit=Decimal("6000.00"),
                    quantity_requested=Decimal(qty),
                ),
            )
            accept_bid_by_farmer(db, db.get(User, farmer_id), bid.id)
            order = convert_bid_to_order(db, db.get(User, buyer_id), bid.id)
            return order.id, crop.id

        with SessionFactory() as db:
            f_res = register_user(
                db,
                RegisterRequest(
                    full_name="PG Pay Farmer",
                    phone="9850000001",
                    password="StrongPassword@123",
                    role="farmer",
                    state="Maharashtra",
                    district="Sangli",
                ),
            )
            b_res = register_user(
                db,
                RegisterRequest(
                    full_name="PG Pay Buyer",
                    phone="9850000002",
                    password="StrongPassword@123",
                    role="buyer",
                    state="Maharashtra",
                    district="Pune",
                    business_name="PG Agro Pvt",
                    business_type="exporter",
                ),
            )
            farmer_id = f_res.user.id
            buyer_id = b_res.user.id
            ord1_id, _ = _make_placed_order(db, farmer_id, buyer_id)
            ord2_id, _ = _make_placed_order(db, farmer_id, buyer_id)
            ord3_id, _ = _make_placed_order(db, farmer_id, buyer_id)
            ord4_id, crop4_id = _make_placed_order(db, farmer_id, buyer_id)

        # 1. Two simultaneous initiation requests -> only ONE gateway order/Payment created
        b1 = threading.Barrier(2)

        def _init_race():
            b1.wait(timeout=5)
            with SessionFactory() as db:
                return initiate_order_payment(
                    db, buyer=db.get(User, buyer_id), order_id=ord1_id, provider=_provider()
                )

        with ThreadPoolExecutor(max_workers=2) as pool:
            i_a, i_b = pool.submit(_init_race), pool.submit(_init_race)
            res_a, res_b = i_a.result(), i_b.result()
        assert res_a.gateway_order_id == res_b.gateway_order_id
        assert gw_seq["order"] == 1

        # 2. Simultaneous /verify + webhook payment.captured -> serialized capture, 1 primary capture, 1 buyer notification
        gw_payments["pay_pg_001"] = {
            "id": "pay_pg_001",
            "order_id": res_a.gateway_order_id,
            "amount": res_a.amount_paise,
            "currency": "INR",
            "status": "captured",
            "method": "upi",
        }
        sig1 = _sign_checkout(res_a.gateway_order_id, "pay_pg_001")
        wh_raw1 = json.dumps(
            {
                "event": "payment.captured",
                "payload": {"payment": {"entity": gw_payments["pay_pg_001"]}},
            }
        ).encode("utf-8")
        wh_sig1 = _sign_webhook(wh_raw1)

        b2 = threading.Barrier(3)

        def _verify_worker():
            b2.wait(timeout=5)
            with SessionFactory() as db:
                return verify_order_payment(
                    db,
                    buyer=db.get(User, buyer_id),
                    provider=_provider(),
                    payload=VerifyPaymentRequest(
                        razorpay_order_id=res_a.gateway_order_id,
                        razorpay_payment_id="pay_pg_001",
                        razorpay_signature=sig1,
                    ),
                ).status

        def _wh_worker(evt_id: str):
            b2.wait(timeout=5)
            with SessionFactory() as db:
                return process_webhook(
                    db,
                    provider_name="razorpay",
                    provider=_provider(),
                    raw_body=wh_raw1,
                    signature_header=wh_sig1,
                    event_id_header=evt_id,
                ).processing_status

        with ThreadPoolExecutor(max_workers=3) as pool:
            fv = pool.submit(_verify_worker)
            fw1 = pool.submit(_wh_worker, "evt_pg_race_1")
            fw2 = pool.submit(_wh_worker, "evt_pg_race_1")  # Duplicate event_id race!
            v_st, w1_st, w2_st = fv.result(), fw1.result(), fw2.result()

        assert v_st == "captured"
        assert {w1_st, w2_st} == {"processed", "duplicate"}

        with SessionFactory() as db:
            ord1_db = db.get(Order, ord1_id)
            assert ord1_db.payment_status == "paid"
            assert (
                len(
                    db.scalars(
                        select(Notification).where(
                            Notification.user_id == buyer_id,
                            Notification.type == "payment_captured",
                            Notification.reference_id == res_a.payment_id,
                        )
                    ).all()
                )
                == 1
            )

            # Test #8: Second distinct captured payment on SAME order flags reconciliation while keeping single primary capture!
            extra_p = Payment(
                payment_reference="PAY-2026-999001",
                order_id=ord1_id,
                buyer_id=buyer_id,
                provider="razorpay",
                gateway_order_id="order_pg_extra_dup",
                amount=ord1_db.total_amount,
                amount_paise=res_a.amount_paise,
                currency="INR",
                status="created",
            )
            db.add(extra_p)
            db.commit()
            gw_payments["pay_pg_extra_dup"] = {
                "id": "pay_pg_extra_dup",
                "order_id": "order_pg_extra_dup",
                "amount": res_a.amount_paise,
                "currency": "INR",
                "status": "captured",
                "method": "card",
            }
            dup_verify = verify_order_payment(
                db,
                buyer=db.get(User, buyer_id),
                provider=_provider(),
                payload=VerifyPaymentRequest(
                    razorpay_order_id="order_pg_extra_dup",
                    razorpay_payment_id="pay_pg_extra_dup",
                    razorpay_signature=_sign_checkout("order_pg_extra_dup", "pay_pg_extra_dup"),
                ),
            )
            assert dup_verify.needs_reconciliation is True
            assert dup_verify.is_primary_capture is False
            assert db.get(Order, ord1_id).payment_status == "reconciliation_required"
            assert (
                len(
                    db.scalars(
                        select(Payment).where(
                            Payment.order_id == ord1_id, Payment.is_primary_capture.is_(True)
                        )
                    ).all()
                )
                == 1
            )

        # 5. Two simultaneous full refunds on cancelled ord2 -> exactly one processed, one rejected (no over-refund!)
        with SessionFactory() as db:
            init2 = initiate_order_payment(
                db, buyer=db.get(User, buyer_id), order_id=ord2_id, provider=_provider()
            )
            gw_payments["pay_pg_002"] = {
                "id": "pay_pg_002",
                "order_id": init2.gateway_order_id,
                "amount": init2.amount_paise,
                "currency": "INR",
                "status": "captured",
                "method": "upi",
            }
            verify_order_payment(
                db,
                buyer=db.get(User, buyer_id),
                provider=_provider(),
                payload=VerifyPaymentRequest(
                    razorpay_order_id=init2.gateway_order_id,
                    razorpay_payment_id="pay_pg_002",
                    razorpay_signature=_sign_checkout(init2.gateway_order_id, "pay_pg_002"),
                ),
            )
            # Mark cancelled manually with unrefunded balance for direct refund concurrency race
            o2 = db.get(Order, ord2_id)
            o2.status = "cancelled"
            db.commit()

        b3 = threading.Barrier(2)

        def _refund_race():
            b3.wait(timeout=5)
            with SessionFactory() as db:
                try:
                    initiate_refund(
                        db,
                        actor=db.get(User, buyer_id),
                        payment_id=init2.payment_id,
                        provider=_provider(),
                        payload=CreateRefundRequest(reason="Concurrent refund race"),
                    )
                    return "REFUNDED"
                except AppException as exc:
                    db.rollback()
                    return exc.code

        with ThreadPoolExecutor(max_workers=2) as pool:
            rf1, rf2 = pool.submit(_refund_race), pool.submit(_refund_race)
            rf_outs = sorted([rf1.result(), rf2.result()])
        assert rf_outs == ["NOTHING_TO_REFUND", "REFUNDED"], rf_outs

        # 6. Payment capture racing with Order cancellation -> lock hierarchy safe, stock restored once, no active+paid inconsistency
        with SessionFactory() as db:
            init3 = initiate_order_payment(
                db, buyer=db.get(User, buyer_id), order_id=ord3_id, provider=_provider()
            )
            gw_payments["pay_pg_003"] = {
                "id": "pay_pg_003",
                "order_id": init3.gateway_order_id,
                "amount": init3.amount_paise,
                "currency": "INR",
                "status": "captured",
                "method": "netbanking",
            }
            sig3 = _sign_checkout(init3.gateway_order_id, "pay_pg_003")

        b4 = threading.Barrier(2)

        def _cap3():
            b4.wait(timeout=5)
            with SessionFactory() as db:
                return verify_order_payment(
                    db,
                    buyer=db.get(User, buyer_id),
                    provider=_provider(),
                    payload=VerifyPaymentRequest(
                        razorpay_order_id=init3.gateway_order_id,
                        razorpay_payment_id="pay_pg_003",
                        razorpay_signature=sig3,
                    ),
                ).status

        def _can3():
            b4.wait(timeout=5)
            with SessionFactory() as db:
                return cancel_order(
                    db,
                    db.get(User, buyer_id),
                    ord3_id,
                    OrderCancelRequest(reason="Cancel vs capture race"),
                    provider=_provider(),
                ).status

        with ThreadPoolExecutor(max_workers=2) as pool:
            f_c3 = pool.submit(_cap3)
            f_x3 = pool.submit(_can3)
            c3_out, x3_out = f_c3.result(), f_x3.result()
        assert c3_out == "captured" and x3_out == "cancelled"

        with SessionFactory() as db:
            o3_final = db.get(Order, ord3_id)
            assert o3_final.status == "cancelled"
            assert o3_final.inventory_restored is True
            assert o3_final.payment_status in ("refunded", "refund_pending", "reconciliation_required")

        # 7. Capture arriving AFTER cancellation -> cancelled stays cancelled, stock stays restored, needs_reconciliation=True
        with SessionFactory() as db:
            init4 = initiate_order_payment(
                db, buyer=db.get(User, buyer_id), order_id=ord4_id, provider=_provider()
            )
            cancel_order(db, db.get(User, buyer_id), ord4_id, provider=_provider())
            gw_payments["pay_pg_004"] = {
                "id": "pay_pg_004",
                "order_id": init4.gateway_order_id,
                "amount": init4.amount_paise,
                "currency": "INR",
                "status": "captured",
                "method": "upi",
            }
            late_res = verify_order_payment(
                db,
                buyer=db.get(User, buyer_id),
                provider=_provider(),
                payload=VerifyPaymentRequest(
                    razorpay_order_id=init4.gateway_order_id,
                    razorpay_payment_id="pay_pg_004",
                    razorpay_signature=_sign_checkout(init4.gateway_order_id, "pay_pg_004"),
                ),
            )
            assert late_res.needs_reconciliation is True
            assert db.get(Order, ord4_id).status == "cancelled"
            assert db.get(Order, ord4_id).payment_status == "reconciliation_required"
            assert db.get(CropListing, crop4_id).quantity == Decimal("30.000")
    finally:
        engine.dispose()
        _drop_isolated_postgres_db()
def test_postgresql_phase9_logistics_concurrency():
    """Verify PostgreSQL 16 locking across delivery creation, assignment, pickup, receipt, and cancellation races."""
    from app.core.security import hash_password
    from app.models import Delivery, DeliveryHistory, DeliveryProof
    from app.schemas.logistics import (
        AdminAssignTransporterRequest,
        AdminCreateTransporterRequest,
        CancelDeliveryRequest,
        CreateDeliveryRequest,
        DeliveryProofSubmitRequest,
        InlineDeliveryAddressInput,
    )
    from app.services.logistics_service import (
        admin_assign_transporter,
        admin_create_transporter,
        admin_reassign_transporter,
        cancel_delivery,
        confirm_delivery_receipt,
        confirm_transporter_pickup,
        create_delivery_for_order,
        mark_delivery_ready_by_farmer,
        mark_transporter_in_transit,
        submit_transporter_delivery_proof,
    )

    if not _create_isolated_postgres_db():
        pytest.skip("PostgreSQL not reachable on localhost:5432")

    engine = create_engine(PG_TEST_DB_URL, pool_pre_ping=True, future=True)
    try:
        alembic_ini = Path(__file__).resolve().parents[1] / "alembic.ini"
        cfg = Config(str(alembic_ini))
        cfg.set_main_option("sqlalchemy.url", PG_TEST_DB_URL)
        command.upgrade(cfg, "head")

        SessionFactory = sessionmaker(
            bind=engine,
            autocommit=False,
            autoflush=False,
            expire_on_commit=False,
        )

        with SessionFactory() as db:
            admin_user = User(
                full_name="PG Logistics Admin",
                phone="9851000001",
                email="pgadmin@mandimitra.in",
                password_hash=hash_password("StrongAdmin@123"),
                role="admin",
                state="Maharashtra",
                district="Pune",
                verification_status="verified",
                is_active=True,
            )
            db.add(admin_user)
            db.flush()
            admin_id = admin_user.id

            f_res = register_user(
                db,
                RegisterRequest(
                    full_name="PG Log Farmer",
                    phone="9851000002",
                    password="StrongPassword@123",
                    role="farmer",
                    state="Maharashtra",
                    district="Nashik",
                ),
            )
            b_res = register_user(
                db,
                RegisterRequest(
                    full_name="PG Log Buyer",
                    phone="9851000003",
                    password="StrongPassword@123",
                    role="buyer",
                    state="Maharashtra",
                    district="Pune",
                    business_name="PG Buyer Co",
                    business_type="wholesaler",
                ),
            )
            farmer_id, buyer_id = f_res.user.id, b_res.user.id

            t1 = admin_create_transporter(
                db,
                admin=db.get(User, admin_id),
                payload=AdminCreateTransporterRequest(
                    full_name="PG Driver One",
                    phone="9851000011",
                    password="StrongPassword@123",
                    state="Maharashtra",
                    district="Nashik",
                    transport_business_name="Sahyadri Haul",
                    vehicle_type="mini_truck",
                    vehicle_registration_ref="MH-15-PG-1001",
                    service_regions=["Nashik", "Pune", "Maharashtra"],
                    activate_immediately=True,
                ),
            )
            t2 = admin_create_transporter(
                db,
                admin=db.get(User, admin_id),
                payload=AdminCreateTransporterRequest(
                    full_name="PG Driver Two",
                    phone="9851000012",
                    password="StrongPassword@123",
                    state="Maharashtra",
                    district="Pune",
                    transport_business_name="Deccan Haul",
                    vehicle_type="pickup_van",
                    vehicle_registration_ref="MH-12-PG-2002",
                    service_regions=["Nashik", "Pune", "Maharashtra"],
                    activate_immediately=True,
                ),
            )
            t1_id, t2_id = t1.user_id, t2.user_id

            def _make_order() -> object:
                crop = create_crop_listing(
                    db,
                    db.get(User, farmer_id),
                    CropCreateRequest(
                        crop_name="Onion",
                        category="Vegetables",
                        quantity=Decimal("30.000"),
                        unit="quintal",
                        min_price_per_unit=Decimal("2000.00"),
                        quality_grade="A",
                        harvest_date=date(2026, 12, 1),
                        state="Maharashtra",
                        district="Nashik",
                        status="active",
                    ),
                )
                bid = place_bid(
                    db,
                    db.get(User, buyer_id),
                    PlaceBidRequest(
                        listing_id=crop.id,
                        offered_price_per_unit=Decimal("2000.00"),
                        quantity_requested=Decimal("10.000"),
                    ),
                )
                accept_bid_by_farmer(db, db.get(User, farmer_id), bid.id)
                return convert_bid_to_order(db, db.get(User, buyer_id), bid.id).id

            ord1_id = _make_order()
            ord2_id = _make_order()
            ord3_id = _make_order()

        inline_addr = InlineDeliveryAddressInput(
            label="Market Yard",
            recipient_name="PG Log Buyer",
            recipient_phone="9851000003",
            address_line="Plot 10, APMC",
            city="Pune",
            district="Pune",
            state="Maharashtra",
            postal_code="411037",
        )

        # 1. Concurrent delivery creation for same order -> 1 created, 1 rejected
        b_create = threading.Barrier(2)

        def _create_race():
            b_create.wait(timeout=5)
            with SessionFactory() as db:
                try:
                    res = create_delivery_for_order(
                        db,
                        buyer=db.get(User, buyer_id),
                        order_id=ord1_id,
                        payload=CreateDeliveryRequest(
                            delivery_method="transporter_delivery",
                            address=inline_addr,
                        ),
                    )
                    return ("CREATED", res.id)
                except AppException as exc:
                    db.rollback()
                    return (exc.code, None)

        with ThreadPoolExecutor(max_workers=2) as pool:
            f1, f2 = pool.submit(_create_race), pool.submit(_create_race)
            c_out = [f1.result(), f2.result()]
        assert sorted(x[0] for x in c_out) == ["ACTIVE_DELIVERY_ALREADY_EXISTS", "CREATED"]
        del1_id = next(x[1] for x in c_out if x[1] is not None)

        # 2. Concurrent transporter assignments -> exactly 1 succeeds, 1 rejected
        b_assign = threading.Barrier(2)

        def _assign_race(tid):
            b_assign.wait(timeout=5)
            with SessionFactory() as db:
                try:
                    admin_assign_transporter(
                        db,
                        admin=db.get(User, admin_id),
                        delivery_id=del1_id,
                        payload=AdminAssignTransporterRequest(transporter_id=tid),
                    )
                    return "ASSIGNED"
                except AppException as exc:
                    db.rollback()
                    return exc.code

        with ThreadPoolExecutor(max_workers=2) as pool:
            fa1, fa2 = pool.submit(_assign_race, t1_id), pool.submit(_assign_race, t2_id)
            a_outs = sorted([fa1.result(), fa2.result()])
        assert a_outs == ["ASSIGNED", "INVALID_DELIVERY_TRANSITION"], a_outs

        # Move del1 cleanly to ready_for_pickup -> test pickup racing with cancellation!
        with SessionFactory() as db:
            d1_db = db.get(Delivery, del1_id)
            assigned_t_id = d1_db.transporter_id
            mark_delivery_ready_by_farmer(db, farmer=db.get(User, farmer_id), delivery_id=del1_id)

        b_pu = threading.Barrier(3)

        def _pickup_worker():
            b_pu.wait(timeout=5)
            with SessionFactory() as db:
                try:
                    confirm_transporter_pickup(
                        db, transporter=db.get(User, assigned_t_id), delivery_id=del1_id
                    )
                    return "PICKED_UP"
                except AppException as exc:
                    db.rollback()
                    return exc.code

        def _cancel_worker():
            b_pu.wait(timeout=5)
            with SessionFactory() as db:
                try:
                    cancel_delivery(
                        db,
                        actor=db.get(User, buyer_id),
                        delivery_id=del1_id,
                        payload=CancelDeliveryRequest(reason="Late cancel race"),
                    )
                    return "CANCELLED"
                except AppException as exc:
                    db.rollback()
                    return exc.code

        # Simultaneous 2x pickup + 1x cancel race!
        with ThreadPoolExecutor(max_workers=3) as pool:
            fp1 = pool.submit(_pickup_worker)
            fp2 = pool.submit(_pickup_worker)
            fc1 = pool.submit(_cancel_worker)
            pu_outs = [fp1.result(), fp2.result(), fc1.result()]
        assert (
            ("PICKED_UP" in pu_outs and pu_outs.count("PICKED_UP") == 1 and "CANCELLED" not in pu_outs)
            or ("CANCELLED" in pu_outs and "PICKED_UP" not in pu_outs)
        ), pu_outs

        # 5. Setup ord2 to 'delivered' -> test simultaneous confirm_delivery_receipt race!
        with SessionFactory() as db:
            d2 = create_delivery_for_order(
                db,
                buyer=db.get(User, buyer_id),
                order_id=ord2_id,
                payload=CreateDeliveryRequest(delivery_method="transporter_delivery", address=inline_addr),
            )
            del2_id = d2.id
            admin_assign_transporter(
                db, admin=db.get(User, admin_id), delivery_id=del2_id, payload=AdminAssignTransporterRequest(transporter_id=t1_id)
            )
            mark_delivery_ready_by_farmer(db, farmer=db.get(User, farmer_id), delivery_id=del2_id)
            confirm_transporter_pickup(db, transporter=db.get(User, t1_id), delivery_id=del2_id)
            mark_transporter_in_transit(db, transporter=db.get(User, t1_id), delivery_id=del2_id)
            submit_transporter_delivery_proof(
                db,
                transporter=db.get(User, t1_id),
                delivery_id=del2_id,
                payload=DeliveryProofSubmitRequest(reference_code="POD-PG-2"),
            )

        b_rec = threading.Barrier(2)

        def _receipt_race():
            b_rec.wait(timeout=5)
            with SessionFactory() as db:
                try:
                    confirm_delivery_receipt(db, buyer=db.get(User, buyer_id), delivery_id=del2_id)
                    return "COMPLETED"
                except AppException as exc:
                    db.rollback()
                    return exc.code

        with ThreadPoolExecutor(max_workers=2) as pool:
            fr1, fr2 = pool.submit(_receipt_race), pool.submit(_receipt_race)
            rec_outs = sorted([fr1.result(), fr2.result()])
        assert rec_outs == ["COMPLETED", "DELIVERY_ALREADY_COMPLETED"], rec_outs

        with SessionFactory() as db:
            assert db.get(Order, ord2_id).status == "completed"
            assert (
                len(
                    db.scalars(
                        select(DeliveryProof).where(
                            DeliveryProof.delivery_id == del2_id,
                            DeliveryProof.proof_type == "buyer_receipt",
                        )
                    ).all()
                )
                == 1
            )

        # 6 & 7. Reassignment racing with cancellation and transporter pickup on ord3
        with SessionFactory() as db:
            d3 = create_delivery_for_order(
                db,
                buyer=db.get(User, buyer_id),
                order_id=ord3_id,
                payload=CreateDeliveryRequest(delivery_method="transporter_delivery", address=inline_addr),
            )
            del3_id = d3.id
            admin_assign_transporter(
                db, admin=db.get(User, admin_id), delivery_id=del3_id, payload=AdminAssignTransporterRequest(transporter_id=t1_id)
            )
            mark_delivery_ready_by_farmer(db, farmer=db.get(User, farmer_id), delivery_id=del3_id)

        b_mix = threading.Barrier(2)

        def _reassign_race():
            b_mix.wait(timeout=5)
            with SessionFactory() as db:
                try:
                    admin_reassign_transporter(
                        db,
                        admin=db.get(User, admin_id),
                        delivery_id=del3_id,
                        payload=AdminAssignTransporterRequest(transporter_id=t2_id),
                    )
                    return "REASSIGNED"
                except AppException as exc:
                    db.rollback()
                    return exc.code

        def _t1_pickup_race():
            b_mix.wait(timeout=5)
            with SessionFactory() as db:
                try:
                    confirm_transporter_pickup(db, transporter=db.get(User, t1_id), delivery_id=del3_id)
                    return "T1_PICKED_UP"
                except AppException as exc:
                    db.rollback()
                    return exc.code

        with ThreadPoolExecutor(max_workers=2) as pool:
            f_re, f_p1 = pool.submit(_reassign_race), pool.submit(_t1_pickup_race)
            mix_outs = [f_re.result(), f_p1.result()]
        assert (
            (mix_outs[0] == "REASSIGNED" and mix_outs[1] == "FORBIDDEN")
            or (mix_outs[0] == "INVALID_DELIVERY_TRANSITION" and mix_outs[1] == "T1_PICKED_UP")
        ), mix_outs

        with SessionFactory() as db:
            assert db.scalar(select(DeliveryHistory.id).limit(1)) is not None
    finally:
        engine.dispose()
        _drop_isolated_postgres_db()
def test_postgresql_phase10_admin_concurrency():
    """Verify PostgreSQL 16 row locking for Phase 10 last-admin guard, crop moderation vs bidding, and audit logs."""
    from app.core.security import hash_password
    from app.models import AdminAuditLog
    from app.schemas.admin import AdminCropModerationRequest, AdminUserStatusUpdateRequest
    from app.services.admin_service import (
        get_admin_dashboard_kpis,
        moderate_crop_listing,
        moderate_farmer_verification,
        update_user_account_status,
    )

    if not _create_isolated_postgres_db():
        pytest.skip("PostgreSQL not reachable on localhost:5432")

    engine = create_engine(PG_TEST_DB_URL, pool_pre_ping=True, future=True)
    try:
        alembic_ini = Path(__file__).resolve().parents[1] / "alembic.ini"
        cfg = Config(str(alembic_ini))
        cfg.set_main_option("sqlalchemy.url", PG_TEST_DB_URL)
        command.upgrade(cfg, "head")
        command.downgrade(cfg, "20261204_0006")
        command.upgrade(cfg, "head")

        SessionFactory = sessionmaker(
            bind=engine,
            autocommit=False,
            autoflush=False,
            expire_on_commit=False,
        )

        with SessionFactory() as db:
            a1 = User(
                full_name="PG Admin 1",
                phone="9861000001",
                email="pga1@mandimitra.in",
                password_hash=hash_password("StrongAdmin@123"),
                role="admin",
                state="Maharashtra",
                district="Pune",
                verification_status="verified",
                is_active=True,
            )
            a2 = User(
                full_name="PG Admin 2",
                phone="9861000002",
                email="pga2@mandimitra.in",
                password_hash=hash_password("StrongAdmin@123"),
                role="admin",
                state="Maharashtra",
                district="Pune",
                verification_status="verified",
                is_active=True,
            )
            db.add_all([a1, a2])
            db.flush()
            a1_id, a2_id = a1.id, a2.id

            f_res = register_user(
                db,
                RegisterRequest(
                    full_name="PG Mod Farmer",
                    phone="9861000003",
                    password="StrongPassword@123",
                    role="farmer",
                    state="Maharashtra",
                    district="Nashik",
                ),
            )
            b_res = register_user(
                db,
                RegisterRequest(
                    full_name="PG Mod Buyer",
                    phone="9861000004",
                    password="StrongPassword@123",
                    role="buyer",
                    state="Maharashtra",
                    district="Pune",
                    business_name="PG Mod Buyers",
                    business_type="wholesaler",
                ),
            )
            farmer_id, buyer_id = f_res.user.id, b_res.user.id
            crop = create_crop_listing(
                db,
                db.get(User, farmer_id),
                CropCreateRequest(
                    crop_name="Soybean",
                    category="Oilseeds",
                    quantity=Decimal("20.000"),
                    unit="quintal",
                    min_price_per_unit=Decimal("4200.00"),
                    quality_grade="A",
                    harvest_date=date(2026, 12, 1),
                    state="Maharashtra",
                    district="Nashik",
                    status="active",
                ),
            )
            crop_id = crop.id

        # 1. Mutual last-admin race: Admin 1 suspends Admin 2 WHILE Admin 2 suspends Admin 1 -> never both disabled
        barrier_adm = threading.Barrier(2)

        def _suspend_peer(actor_id, target_id):
            barrier_adm.wait(timeout=5)
            with SessionFactory() as db:
                try:
                    update_user_account_status(
                        db,
                        admin=db.get(User, actor_id),
                        target_user_id=target_id,
                        payload=AdminUserStatusUpdateRequest(
                            action="suspend", reason="Concurrent peer suspend race"
                        ),
                    )
                    return "SUSPENDED"
                except AppException as exc:
                    db.rollback()
                    return exc.code

        with ThreadPoolExecutor(max_workers=2) as pool:
            r1 = pool.submit(_suspend_peer, a1_id, a2_id)
            r2 = pool.submit(_suspend_peer, a2_id, a1_id)
            adm_outcomes = [r1.result(), r2.result()]

        with SessionFactory() as db:
            active_admins = db.scalars(
                select(User).where(User.role == "admin", User.is_active.is_(True))
            ).all()
            assert len(active_admins) >= 1, f"All admins suspended! outcomes={adm_outcomes}"
            surviving_admin_id = active_admins[0].id

        # 2. Admin crop archive vs Buyer place_bid race on the same CropListing row lock
        barrier_crop = threading.Barrier(2)

        def _admin_archive():
            barrier_crop.wait(timeout=5)
            with SessionFactory() as db:
                try:
                    moderate_crop_listing(
                        db,
                        admin=db.get(User, surviving_admin_id),
                        crop_id=crop_id,
                        payload=AdminCropModerationRequest(
                            action="archive", reason="Concurrent moderation archive"
                        ),
                    )
                    return "ARCHIVED"
                except AppException as exc:
                    db.rollback()
                    return exc.code

        def _buyer_bid():
            barrier_crop.wait(timeout=5)
            with SessionFactory() as db:
                try:
                    place_bid(
                        db,
                        db.get(User, buyer_id),
                        PlaceBidRequest(
                            listing_id=crop_id,
                            offered_price_per_unit=Decimal("4300.00"),
                            quantity_requested=Decimal("5.000"),
                        ),
                    )
                    return "BID_PLACED"
                except AppException as exc:
                    db.rollback()
                    return exc.code

        with ThreadPoolExecutor(max_workers=2) as pool:
            fa = pool.submit(_admin_archive)
            fb = pool.submit(_buyer_bid)
            crop_outcomes = [fa.result(), fb.result()]
        assert (
            crop_outcomes == ["ARCHIVED", "LISTING_UNAVAILABLE"]
            or crop_outcomes == ["CROP_HAS_ACTIVE_RELATIONS", "BID_PLACED"]
        ), crop_outcomes

        with SessionFactory() as db:
            verified_farmer = moderate_farmer_verification(
                db,
                admin=db.get(User, surviving_admin_id),
                farmer_id=farmer_id,
                action="verify",
                reason="PG 16 farmer verification FOR UPDATE regression check",
            )
            assert verified_farmer.verification_status == "verified"
            kpis = get_admin_dashboard_kpis(db)
            assert kpis.total_users >= 4
            assert db.scalar(select(AdminAuditLog.id).limit(1)) is not None
    finally:
        engine.dispose()
        _drop_isolated_postgres_db()
def test_postgresql_phase_d1_mandi_concurrency_and_moderation():
    """Verify PostgreSQL 16 Phase D1 migration roundtrip, barrier CSV concurrency, and moderation filter."""
    from app.core.security import hash_password
    from app.models.mandi import MandiPrice
    from app.services import mandi_service

    if not _create_isolated_postgres_db():
        pytest.skip("PostgreSQL not reachable on localhost:5432")

    engine = create_engine(PG_TEST_DB_URL, pool_pre_ping=True, future=True)
    try:
        alembic_ini = Path(__file__).resolve().parents[1] / "alembic.ini"
        cfg = Config(str(alembic_ini))
        cfg.set_main_option("sqlalchemy.url", PG_TEST_DB_URL)
        command.upgrade(cfg, "head")
        command.downgrade(cfg, "20261204_0007")
        command.upgrade(cfg, "head")

        SessionFactory = sessionmaker(
            bind=engine,
            autocommit=False,
            autoflush=False,
            expire_on_commit=False,
        )

        with SessionFactory() as db:
            adm = User(
                full_name="PG D1 Admin",
                phone="9862000001",
                email="pgd1admin@agrimart.in",
                password_hash=hash_password("StrongAdmin@123"),
                role="admin",
                state="Maharashtra",
                district="Solapur",
                verification_status="verified",
                is_active=True,
            )
            db.add(adm)
            db.flush()
            adm_id = adm.id

            f_res = register_user(
                db,
                RegisterRequest(
                    full_name="PG D1 Farmer",
                    phone="9862000002",
                    password="StrongPassword@123",
                    role="farmer",
                    state="Maharashtra",
                    district="Solapur",
                ),
            )
            farmer_id = f_res.user.id

            today = date.today()
            c_clear = CropListing(
                farmer_id=farmer_id,
                crop_name="Soybean",
                category="Oilseeds",
                variety="Yellow",
                initial_quantity=Decimal("40.000"),
                quantity=Decimal("40.000"),
                unit="quintal",
                min_price_per_unit=Decimal("4100.00"),
                quality_grade="A",
                harvest_date=today,
                state="Maharashtra",
                district="Solapur",
                status="active",
                moderation_status="clear",
            )
            c_flagged = CropListing(
                farmer_id=farmer_id,
                crop_name="Soybean",
                category="Oilseeds",
                variety="Yellow",
                initial_quantity=Decimal("20.000"),
                quantity=Decimal("20.000"),
                unit="quintal",
                min_price_per_unit=Decimal("3900.00"),
                quality_grade="B",
                harvest_date=today,
                state="Maharashtra",
                district="Solapur",
                status="active",
                moderation_status="flagged",
            )
            db.add_all([c_clear, c_flagged])
            db.commit()
            clear_id, flagged_id = c_clear.id, c_flagged.id

        csv_bytes = (
            "mandi_name,state,district,crop_name,category,variety,unit,min_price,modal_price,max_price,recorded_date,market_code,source_reference\n"
            f"Solapur APMC,Maharashtra,Solapur,Soybean,Oilseeds,Yellow,quintal,4200,4450,4650,{date.today().isoformat()},MH-SOL-PG16,pg16-concurrent-test\n"
        ).encode("utf-8")

        barrier = threading.Barrier(3)

        def _concurrent_import() -> tuple[int, int]:
            with SessionFactory() as wdb:
                admin_user = wdb.get(User, adm_id)
                barrier.wait(timeout=10)
                res = mandi_service.import_mandi_prices_csv(
                    wdb,
                    admin=admin_user,
                    raw_bytes=csv_bytes,
                    dry_run=False,
                    confirmed_verified=True,
                )
                return res.inserted_count, res.skipped_duplicate_count

        with ThreadPoolExecutor(max_workers=3) as pool:
            futs = [pool.submit(_concurrent_import) for _ in range(3)]
            results = [f.result() for f in futs]

        assert sorted(results) == [(0, 1), (0, 1), (1, 0)], results

        with SessionFactory() as db:
            assert len(db.scalars(select(MandiPrice)).all()) == 1
            mkt = list_marketplace_crops(db)
            assert mkt.total == 1 and mkt.items[0].id == clear_id
            detail = get_marketplace_crop_detail(db, clear_id)
            assert detail.mandi_benchmark is not None
            assert detail.mandi_benchmark.freshness_status == "FRESH"
            assert detail.mandi_benchmark.mandi_name == "Solapur APMC"
            with pytest.raises(AppException):
                get_marketplace_crop_detail(db, flagged_id)
    finally:
        engine.dispose()
        _drop_isolated_postgres_db()


def _future_pool_deadline(days: int = 7) -> datetime:
    return datetime.now(timezone.utc) + timedelta(days=days)


def _setup_pg_pool_test_engine(*, verify_downgrade: bool = False):
    engine = create_engine(PG_TEST_DB_URL, pool_pre_ping=True, future=True)
    alembic_ini = Path(__file__).resolve().parents[1] / "alembic.ini"
    cfg = Config(str(alembic_ini))
    cfg.set_main_option("sqlalchemy.url", PG_TEST_DB_URL)
    command.upgrade(cfg, "head")
    if verify_downgrade:
        command.downgrade(cfg, "20261209_0008")
        command.upgrade(cfg, "head")
    SessionFactory = sessionmaker(
        bind=engine,
        autocommit=False,
        autoflush=False,
        expire_on_commit=False,
    )
    return engine, SessionFactory


def test_pg16_group_pool_concurrent_join_capacity_race():
    if not _create_isolated_postgres_db():
        pytest.skip("PostgreSQL 16 test instance is not reachable.")
    engine, SessionFactory = _setup_pg_pool_test_engine(verify_downgrade=True)
    try:
        from app.models.pool import GroupOrderAllocation
        from app.schemas.pool import PoolCreateRequest, PoolJoinRequest
        from app.services import pool_service

        with SessionFactory() as db:
            f1 = register_user(db, RegisterRequest(full_name="PG Pool Creator", phone="9873000001", password="StrongPassword@123", role="farmer", state="Maharashtra", district="Nashik")).user
            f2 = register_user(db, RegisterRequest(full_name="PG Joiner One", phone="9873000002", password="StrongPassword@123", role="farmer", state="Maharashtra", district="Pune")).user
            f3 = register_user(db, RegisterRequest(full_name="PG Joiner Two", phone="9873000003", password="StrongPassword@123", role="farmer", state="Maharashtra", district="Satara")).user

            u1, u2, u3 = db.get(User, f1.id), db.get(User, f2.id), db.get(User, f3.id)
            assert u1 and u2 and u3
            c1 = create_crop_listing(db, farmer=u1, payload=CropCreateRequest(crop_name="Onion", category="Vegetables", variety="Red", quantity=Decimal("40.000"), unit="quintal", min_price_per_unit=Decimal("2000.00"), quality_grade="A", harvest_date=date.today(), state="Maharashtra", district="Nashik", status="active"))
            c2 = create_crop_listing(db, farmer=u2, payload=CropCreateRequest(crop_name="Onion", category="Vegetables", variety="Red", quantity=Decimal("45.000"), unit="quintal", min_price_per_unit=Decimal("2000.00"), quality_grade="A", harvest_date=date.today(), state="Maharashtra", district="Pune", status="active"))
            c3 = create_crop_listing(db, farmer=u3, payload=CropCreateRequest(crop_name="Onion", category="Vegetables", variety="Red", quantity=Decimal("45.000"), unit="quintal", min_price_per_unit=Decimal("2000.00"), quality_grade="A", harvest_date=date.today(), state="Maharashtra", district="Satara", status="active"))

            pool = pool_service.create_pool(
                db,
                creator=u1,
                payload=PoolCreateRequest(
                    title="PG16 Capacity Race Pool",
                    crop_name="Onion",
                    variety="Red",
                    quality_grade="A",
                    target_quantity=Decimal("100.000"),
                    unit="quintal",
                    target_price_per_unit=Decimal("2100.00"),
                    state="Maharashtra",
                    district="Nashik",
                    deadline_at=_future_pool_deadline(),
                    initial_status="open",
                    initial_listing_id=c1.id,
                    initial_contribution_quantity=Decimal("40.000"),
                ),
            )
            pool_id = pool.id
            u2_id, u3_id = u2.id, u3.id
            c2_id, c3_id = c2.id, c3.id

        barrier = threading.Barrier(2)

        def _join(uid, lid):
            with SessionFactory() as wdb:
                farmer_u = wdb.get(User, uid)
                barrier.wait(timeout=10)
                try:
                    pool_service.join_pool(
                        wdb,
                        pool_id=pool_id,
                        farmer=farmer_u,
                        payload=PoolJoinRequest(listing_id=lid, contributed_quantity=Decimal("45.000")),
                    )
                    return ("ok", uid)
                except AppException as exc:
                    wdb.rollback()
                    return ("err", exc.code, uid)

        with ThreadPoolExecutor(max_workers=2) as ex:
            results = list(ex.map(lambda args: _join(*args), [(u2_id, c2_id), (u3_id, c3_id)]))

        oks = [r for r in results if r[0] == "ok"]
        errs = [r for r in results if r[0] == "err"]
        assert len(oks) == 1 and len(errs) == 1
        assert errs[0][1] == "POOL_CAPACITY_EXCEEDED"

        winner_cid = c2_id if oks[0][1] == u2_id else c3_id
        loser_cid = c3_id if winner_cid == c2_id else c2_id
        with SessionFactory() as db:
            p = db.get(GroupPool, pool_id)
            assert p is not None and p.current_quantity == Decimal("85.000")
            wc = db.get(CropListing, winner_cid)
            lc = db.get(CropListing, loser_cid)
            assert wc is not None and wc.quantity == Decimal("0.000") and wc.status == "in_pool"
            assert lc is not None and lc.quantity == Decimal("45.000") and lc.status == "active"
    finally:
        engine.dispose()
        _drop_isolated_postgres_db()


def test_pg16_group_pool_concurrent_withdraw_vs_lock_race():
    if not _create_isolated_postgres_db():
        pytest.skip("PostgreSQL 16 test instance is not reachable.")
    engine, SessionFactory = _setup_pg_pool_test_engine()
    try:
        from app.schemas.pool import PoolCreateRequest, PoolJoinRequest
        from app.services import pool_service

        with SessionFactory() as db:
            f1 = register_user(db, RegisterRequest(full_name="PG Lock Creator", phone="9874000001", password="StrongPassword@123", role="farmer", state="Maharashtra", district="Nashik")).user
            f2 = register_user(db, RegisterRequest(full_name="PG Withdraw Farmer", phone="9874000002", password="StrongPassword@123", role="farmer", state="Maharashtra", district="Pune")).user
            u1, u2 = db.get(User, f1.id), db.get(User, f2.id)
            assert u1 and u2
            c1 = create_crop_listing(db, farmer=u1, payload=CropCreateRequest(crop_name="Tomato", category="Vegetables", quantity=Decimal("40.000"), unit="quintal", min_price_per_unit=Decimal("1500.00"), quality_grade="A", harvest_date=date.today(), state="Maharashtra", district="Nashik", status="active"))
            c2 = create_crop_listing(db, farmer=u2, payload=CropCreateRequest(crop_name="Tomato", category="Vegetables", quantity=Decimal("30.000"), unit="quintal", min_price_per_unit=Decimal("1500.00"), quality_grade="A", harvest_date=date.today(), state="Maharashtra", district="Pune", status="active"))
            pool = pool_service.create_pool(
                db,
                creator=u1,
                payload=PoolCreateRequest(
                    title="PG16 Lock vs Withdraw Pool",
                    crop_name="Tomato",
                    quality_grade="A",
                    target_quantity=Decimal("100.000"),
                    unit="quintal",
                    target_price_per_unit=Decimal("1600.00"),
                    state="Maharashtra",
                    district="Nashik",
                    deadline_at=_future_pool_deadline(),
                    initial_status="open",
                    initial_listing_id=c1.id,
                    initial_contribution_quantity=Decimal("40.000"),
                ),
            )
            pool_service.join_pool(db, pool_id=pool.id, farmer=u2, payload=PoolJoinRequest(listing_id=c2.id, contributed_quantity=Decimal("30.000")))
            pool_id, u1_id, u2_id, c2_id = pool.id, u1.id, u2.id, c2.id

        barrier = threading.Barrier(2)

        def _do_lock():
            with SessionFactory() as wdb:
                u = wdb.get(User, u1_id)
                barrier.wait(timeout=10)
                pool_service.lock_pool(wdb, pool_id=pool_id, actor=u)
                return "locked"

        def _do_withdraw():
            with SessionFactory() as wdb:
                u = wdb.get(User, u2_id)
                barrier.wait(timeout=10)
                try:
                    pool_service.withdraw_from_pool(wdb, pool_id=pool_id, farmer=u)
                    return "withdrawn"
                except AppException as exc:
                    wdb.rollback()
                    return exc.code

        with ThreadPoolExecutor(max_workers=2) as ex:
            f_lock = ex.submit(_do_lock)
            f_wdr = ex.submit(_do_withdraw)
            lock_res = f_lock.result()
            wdr_res = f_wdr.result()

        assert lock_res == "locked"
        assert wdr_res in ("withdrawn", "POOL_LOCKED_FOR_WITHDRAWAL")

        with SessionFactory() as db:
            p = db.get(GroupPool, pool_id)
            c2_row = db.get(CropListing, c2_id)
            assert p is not None and p.status == "locked" and c2_row is not None
            if wdr_res == "withdrawn":
                assert p.current_quantity == Decimal("40.000")
                assert c2_row.quantity == Decimal("30.000") and c2_row.status == "active"
            else:
                assert p.current_quantity == Decimal("70.000")
                assert c2_row.quantity == Decimal("0.000") and c2_row.status == "in_pool"
    finally:
        engine.dispose()
        _drop_isolated_postgres_db()


def test_pg16_group_pool_concurrent_bid_acceptance_exclusivity():
    if not _create_isolated_postgres_db():
        pytest.skip("PostgreSQL 16 test instance is not reachable.")
    engine, SessionFactory = _setup_pg_pool_test_engine()
    try:
        from app.models.pool import GroupOrderAllocation
        from app.schemas.pool import PoolCreateRequest, PoolJoinRequest, PoolPlaceBidRequest
        from app.services import pool_service

        with SessionFactory() as db:
            f1 = register_user(db, RegisterRequest(full_name="PG Bid Creator", phone="9875000001", password="StrongPassword@123", role="farmer", state="Maharashtra", district="Nashik")).user
            f2 = register_user(db, RegisterRequest(full_name="PG Co-Farmer", phone="9875000002", password="StrongPassword@123", role="farmer", state="Maharashtra", district="Pune")).user
            b1 = register_user(db, RegisterRequest(full_name="PG Buyer A", phone="9875000003", password="StrongPassword@123", role="buyer", state="Maharashtra", district="Mumbai")).user
            b2 = register_user(db, RegisterRequest(full_name="PG Buyer B", phone="9875000004", password="StrongPassword@123", role="buyer", state="Maharashtra", district="Thane")).user

            u1, u2, ub1, ub2 = db.get(User, f1.id), db.get(User, f2.id), db.get(User, b1.id), db.get(User, b2.id)
            assert u1 and u2 and ub1 and ub2
            c1 = create_crop_listing(db, farmer=u1, payload=CropCreateRequest(crop_name="Onion", category="Vegetables", quantity=Decimal("40.000"), unit="quintal", min_price_per_unit=Decimal("2000.00"), quality_grade="A", harvest_date=date.today(), state="Maharashtra", district="Nashik", status="active"))
            c2 = create_crop_listing(db, farmer=u2, payload=CropCreateRequest(crop_name="Onion", category="Vegetables", quantity=Decimal("60.000"), unit="quintal", min_price_per_unit=Decimal("2000.00"), quality_grade="A", harvest_date=date.today(), state="Maharashtra", district="Pune", status="active"))
            pool = pool_service.create_pool(
                db,
                creator=u1,
                payload=PoolCreateRequest(
                    title="PG16 Bid Exclusivity Pool",
                    crop_name="Onion",
                    quality_grade="A",
                    target_quantity=Decimal("100.000"),
                    unit="quintal",
                    target_price_per_unit=Decimal("2100.00"),
                    state="Maharashtra",
                    district="Nashik",
                    deadline_at=_future_pool_deadline(),
                    initial_status="open",
                    initial_listing_id=c1.id,
                    initial_contribution_quantity=Decimal("40.000"),
                ),
            )
            pool_service.join_pool(db, pool_id=pool.id, farmer=u2, payload=PoolJoinRequest(listing_id=c2.id, contributed_quantity=Decimal("60.000")))
            pool_service.open_pool_bidding(db, pool_id=pool.id, actor=u1)
            d1 = pool_service.place_pool_bid(db, pool_id=pool.id, buyer=ub1, payload=PoolPlaceBidRequest(offered_price_per_unit=Decimal("2250.00"), quantity_requested=Decimal("100.000")))
            d2 = pool_service.place_pool_bid(db, pool_id=pool.id, buyer=ub2, payload=PoolPlaceBidRequest(offered_price_per_unit=Decimal("2350.00"), quantity_requested=Decimal("100.000")))
            bid_ids = [d1.bids[0].id, d2.bids[0].id]
            assert len(bid_ids) == 2 and bid_ids[0] != bid_ids[1]
            pool_id, u1_id = pool.id, u1.id

        barrier = threading.Barrier(2)

        def _accept(target_bid_id):
            with SessionFactory() as wdb:
                u = wdb.get(User, u1_id)
                barrier.wait(timeout=10)
                try:
                    pool_service.accept_pool_bid(wdb, pool_id=pool_id, bid_id=target_bid_id, actor=u)
                    return ("ok", target_bid_id)
                except AppException as exc:
                    wdb.rollback()
                    return ("err", exc.code)

        with ThreadPoolExecutor(max_workers=2) as ex:
            results = list(ex.map(_accept, bid_ids))

        oks = [r for r in results if r[0] == "ok"]
        errs = [r for r in results if r[0] == "err"]
        assert len(oks) == 1 and len(errs) == 1

        with SessionFactory() as db:
            orders = db.scalars(select(Order).where(Order.pool_id == pool_id)).all()
            allocs = db.scalars(select(GroupOrderAllocation).where(GroupOrderAllocation.pool_id == pool_id)).all()
            p = db.get(GroupPool, pool_id)
            assert len(orders) == 1
            assert len(allocs) == 2
            assert p is not None and p.allocated_quantity == Decimal("100.000") and p.status == "order_created"
            assert sum((a.allocated_quantity for a in allocs), Decimal("0.000")) == orders[0].quantity
            assert sum((a.allocated_amount for a in allocs), Decimal("0.00")) == orders[0].total_amount
    finally:
        engine.dispose()
        _drop_isolated_postgres_db()


AGRIMART_CONCURRENCY_DB_NAME = "agrimart_concurrency_test"
AGRIMART_CONCURRENCY_DB_URL = (
    f"postgresql+psycopg://mandimitra:mandimitra_dev_only@localhost:5432/{AGRIMART_CONCURRENCY_DB_NAME}"
)


def _create_agrimart_concurrency_db() -> bool:
    assert AGRIMART_CONCURRENCY_DB_NAME not in ("mandimitra", "agrimart_presentation_demo")
    admin_engine = create_engine(PG_ADMIN_URL, isolation_level="AUTOCOMMIT", future=True)
    try:
        with admin_engine.connect() as conn:
            conn.execute(
                text(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    f"WHERE datname = '{AGRIMART_CONCURRENCY_DB_NAME}' AND pid <> pg_backend_pid()"
                )
            )
            conn.execute(text(f"DROP DATABASE IF EXISTS {AGRIMART_CONCURRENCY_DB_NAME}"))
            conn.execute(text(f"CREATE DATABASE {AGRIMART_CONCURRENCY_DB_NAME}"))
        return True
    except OperationalError:
        return False
    finally:
        admin_engine.dispose()


def _drop_agrimart_concurrency_db() -> None:
    admin_engine = create_engine(PG_ADMIN_URL, isolation_level="AUTOCOMMIT", future=True)
    try:
        with admin_engine.connect() as conn:
            conn.execute(
                text(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    f"WHERE datname = '{AGRIMART_CONCURRENCY_DB_NAME}' AND pid <> pg_backend_pid()"
                )
            )
            conn.execute(text(f"DROP DATABASE IF EXISTS {AGRIMART_CONCURRENCY_DB_NAME}"))
    finally:
        admin_engine.dispose()


def _setup_agrimart_concurrency_engine():
    engine = create_engine(AGRIMART_CONCURRENCY_DB_URL, pool_size=8, pool_pre_ping=True, future=True)
    alembic_ini = Path(__file__).resolve().parents[1] / "alembic.ini"
    cfg = Config(str(alembic_ini))
    cfg.set_main_option("sqlalchemy.url", AGRIMART_CONCURRENCY_DB_URL)
    command.upgrade(cfg, "head")
    with engine.connect() as conn:
        rev = conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
        assert rev == "20261210_0009", f"Unexpected Alembic revision: {rev}"
    SessionFactory = sessionmaker(
        bind=engine,
        autocommit=False,
        autoflush=False,
        expire_on_commit=False,
    )
    return engine, SessionFactory


def _seed_pg16_paid_collective_pool(db, *, phone_prefix: str):
    from app.core.security import hash_password
    from app.models.pool import GroupOrderAllocation
    from app.schemas.pool import PoolCreateRequest, PoolJoinRequest, PoolPlaceBidRequest
    from app.services import pool_service

    f1 = register_user(db, RegisterRequest(full_name="PG A3 Farmer 1", phone=f"{phone_prefix}01", password="StrongPassword@123", role="farmer", state="Maharashtra", district="Nashik")).user
    f2 = register_user(db, RegisterRequest(full_name="PG A3 Farmer 2", phone=f"{phone_prefix}02", password="StrongPassword@123", role="farmer", state="Maharashtra", district="Pune")).user
    buyer = register_user(db, RegisterRequest(full_name="PG A3 Buyer", phone=f"{phone_prefix}03", password="StrongPassword@123", role="buyer", state="Maharashtra", district="Mumbai")).user
    admin = User(
        full_name="PG A3 Admin",
        phone=f"{phone_prefix}99",
        password_hash=hash_password("AdminPass@2026"),
        role="admin",
        preferred_language="en",
        verification_status="verified",
        is_active=True,
        state="Maharashtra",
        district="Pune",
    )
    db.add(admin)
    db.commit()

    u1, u2, ub = db.get(User, f1.id), db.get(User, f2.id), db.get(User, buyer.id)
    assert u1 and u2 and ub
    c1 = create_crop_listing(db, farmer=u1, payload=CropCreateRequest(crop_name="Onion", category="Vegetables", quantity=Decimal("40.000"), unit="quintal", min_price_per_unit=Decimal("2000.00"), quality_grade="A", harvest_date=date.today(), state="Maharashtra", district="Nashik", status="active"))
    c2 = create_crop_listing(db, farmer=u2, payload=CropCreateRequest(crop_name="Onion", category="Vegetables", quantity=Decimal("60.000"), unit="quintal", min_price_per_unit=Decimal("2000.00"), quality_grade="A", harvest_date=date.today(), state="Maharashtra", district="Pune", status="active"))

    pool = pool_service.create_pool(
        db,
        creator=u1,
        payload=PoolCreateRequest(
            title="PG16 A3 Collective Pool",
            crop_name="Onion",
            quality_grade="A",
            target_quantity=Decimal("100.000"),
            unit="quintal",
            target_price_per_unit=Decimal("2100.00"),
            state="Maharashtra",
            district="Nashik",
            deadline_at=_future_pool_deadline(),
            initial_status="open",
            initial_listing_id=c1.id,
            initial_contribution_quantity=Decimal("40.000"),
        ),
    )
    pool_service.join_pool(db, pool_id=pool.id, farmer=u2, payload=PoolJoinRequest(listing_id=c2.id, contributed_quantity=Decimal("60.000")))
    pool_service.open_pool_bidding(db, pool_id=pool.id, actor=u1)
    detail = pool_service.place_pool_bid(db, pool_id=pool.id, buyer=ub, payload=PoolPlaceBidRequest(offered_price_per_unit=Decimal("2200.00"), quantity_requested=Decimal("100.000")))
    accepted = pool_service.accept_pool_bid(db, pool_id=pool.id, bid_id=detail.bids[0].id, actor=u1)
    order_id = accepted.orders[0].id

    order_row = db.get(Order, order_id)
    assert order_row is not None
    order_row.payment_status = "paid"
    pay_row = Payment(
        payment_reference=f"PAY-PG16-{phone_prefix}",
        order_id=order_row.id,
        buyer_id=ub.id,
        amount=order_row.total_amount,
        amount_paise=int(order_row.total_amount * 100),
        currency="INR",
        status="captured",
        is_primary_capture=True,
        gateway_signature_verified=True,
    )
    db.add(pay_row)
    allocs = list(db.scalars(select(GroupOrderAllocation).where(GroupOrderAllocation.order_id == order_row.id).order_by(GroupOrderAllocation.id.asc())).all())
    for a in allocs:
        a.payout_status = "ready_for_manual_payout"
        db.add(a)
    db.commit()
    return pool.id, order_row.id, allocs[0].id, ub.id, admin.id


def test_pg16_phase_a3_settlement_vs_cancellation_race():
    """Verify PostgreSQL 16 Order -> GroupOrderAllocation lock prevents contradictory settlement/cancel states."""
    if not _create_agrimart_concurrency_db():
        pytest.skip("PostgreSQL 16 test instance is not reachable.")
    engine, SessionFactory = _setup_agrimart_concurrency_engine()
    try:
        from app.models.pool import GroupOrderAllocation
        from app.schemas.pool import AllocationSettleRequest
        from app.services import pool_service

        with SessionFactory() as db:
            pool_id, order_id, alloc_id, buyer_id, admin_id = _seed_pg16_paid_collective_pool(db, phone_prefix="98761000")

        barrier = threading.Barrier(2)

        def _do_settle():
            with SessionFactory() as wdb:
                adm = wdb.get(User, admin_id)
                assert adm is not None
                barrier.wait(timeout=10)
                try:
                    pool_service.settle_allocation_manually(
                        wdb,
                        allocation_id=alloc_id,
                        admin=adm,
                        payload=AllocationSettleRequest(settlement_reference="NEFT-PG16-RACE-1"),
                    )
                    return ("settle", "ok")
                except AppException as exc:
                    wdb.rollback()
                    return ("settle", exc.code)

        def _do_cancel():
            with SessionFactory() as wdb:
                bu = wdb.get(User, buyer_id)
                assert bu is not None
                barrier.wait(timeout=10)
                try:
                    cancel_order(
                        wdb,
                        actor=bu,
                        order_id=order_id,
                        payload=OrderCancelRequest(reason="Concurrent cancel vs settle"),
                        provider=RazorpayPaymentProvider(key_id="rzp_test_1", key_secret="secret_1234567890", webhook_secret="wh_123456"),
                    )
                    return ("cancel", "ok")
                except AppException as exc:
                    wdb.rollback()
                    return ("cancel", exc.code)

        with ThreadPoolExecutor(max_workers=2) as ex:
            f_settle = ex.submit(_do_settle)
            f_cancel = ex.submit(_do_cancel)
            res_settle = f_settle.result()
            res_cancel = f_cancel.result()

        # Mutual exclusion: strictly one succeeds and the loser receives an exact domain conflict
        winners = [r for r in (res_settle, res_cancel) if r[1] == "ok"]
        losers = [r for r in (res_settle, res_cancel) if r[1] != "ok"]
        assert len(winners) == 1 and len(losers) == 1, (res_settle, res_cancel)

        with SessionFactory() as db:
            ord_row = db.get(Order, order_id)
            alloc_row = db.get(GroupOrderAllocation, alloc_id)
            pool_row = db.get(GroupPool, pool_id)
            assert ord_row is not None and alloc_row is not None and pool_row is not None
            if winners[0][0] == "settle":
                assert res_cancel[1] == "SETTLED_ORDER_CANCELLATION_FORBIDDEN"
                assert ord_row.status == "confirmed"
                assert alloc_row.payout_status == "settled_manually"
                assert pool_row.allocated_quantity == Decimal("100.000")
            else:
                assert res_settle[1] in ("ALLOCATION_NOT_READY_FOR_SETTLEMENT", "ORDER_PAYMENT_NOT_CAPTURED")
                assert ord_row.status == "cancelled"
                assert alloc_row.payout_status == "cancelled"
                assert pool_row.allocated_quantity == Decimal("0.000")
    finally:
        engine.dispose()
        _drop_agrimart_concurrency_db()


def test_pg16_phase_a3_duplicate_concurrent_settlement():
    """Verify PostgreSQL 16 prevents duplicate concurrent manual settlements & audit entries."""
    if not _create_agrimart_concurrency_db():
        pytest.skip("PostgreSQL 16 test instance is not reachable.")
    engine, SessionFactory = _setup_agrimart_concurrency_engine()
    try:
        from app.models.pool import GroupOrderAllocation
        from app.models.system import AdminAuditLog
        from app.schemas.pool import AllocationSettleRequest
        from app.services import pool_service

        with SessionFactory() as db:
            _, _, alloc_id, _, admin_id = _seed_pg16_paid_collective_pool(db, phone_prefix="98762000")

        barrier = threading.Barrier(2)

        def _settle(ref: str):
            with SessionFactory() as wdb:
                adm = wdb.get(User, admin_id)
                assert adm is not None
                barrier.wait(timeout=10)
                try:
                    res = pool_service.settle_allocation_manually(
                        wdb,
                        allocation_id=alloc_id,
                        admin=adm,
                        payload=AllocationSettleRequest(settlement_reference=ref),
                    )
                    return ("ok", res.settlement_reference)
                except AppException as exc:
                    wdb.rollback()
                    return ("err", exc.code)

        with ThreadPoolExecutor(max_workers=2) as ex:
            results = list(ex.map(_settle, ["NEFT-PG16-A", "NEFT-PG16-B"]))

        oks = [r for r in results if r[0] == "ok"]
        errs = [r for r in results if r[0] == "err"]
        assert len(oks) == 1 and len(errs) == 1
        assert errs[0][1] == "ALLOCATION_ALREADY_SETTLED"

        with SessionFactory() as db:
            alloc_row = db.get(GroupOrderAllocation, alloc_id)
            audits = db.scalars(select(AdminAuditLog).where(AdminAuditLog.action == "pool_allocation_settled_manually")).all()
            notifs = db.scalars(select(Notification).where(Notification.type == "pool_allocation_settled")).all()
            assert alloc_row is not None and alloc_row.payout_status == "settled_manually"
            assert alloc_row.settlement_reference == oks[0][1]
            assert len(audits) == 1
            assert len(notifs) == 1
    finally:
        engine.dispose()
        _drop_agrimart_concurrency_db()


def test_pg16_phase_a3_duplicate_concurrent_cancellation():
    """Verify PostgreSQL 16 executes collective order cancellation only once under concurrent calls."""
    if not _create_agrimart_concurrency_db():
        pytest.skip("PostgreSQL 16 test instance is not reachable.")
    engine, SessionFactory = _setup_agrimart_concurrency_engine()
    try:
        from app.models.pool import GroupOrderAllocation
        from app.services import pool_service

        with SessionFactory() as db:
            pool_id, order_id, alloc_id, buyer_id, _ = _seed_pg16_paid_collective_pool(db, phone_prefix="98763000")
            # Keep order unpaid so cancellation does not require live external Razorpay HTTP calls
            ord_row = db.get(Order, order_id)
            assert ord_row is not None
            for pay in db.scalars(select(Payment).where(Payment.order_id == order_id)).all():
                db.delete(pay)
            ord_row.payment_status = "pending"
            for a in db.scalars(select(GroupOrderAllocation).where(GroupOrderAllocation.order_id == order_id)).all():
                a.payout_status = "pending_settlement"
                db.add(a)
            db.commit()

        barrier = threading.Barrier(2)

        def _cancel(reason: str):
            with SessionFactory() as wdb:
                bu = wdb.get(User, buyer_id)
                assert bu is not None
                barrier.wait(timeout=10)
                try:
                    cancel_order(wdb, actor=bu, order_id=order_id, payload=OrderCancelRequest(reason=reason))
                    return ("ok", reason)
                except AppException as exc:
                    wdb.rollback()
                    return ("err", exc.code)

        with ThreadPoolExecutor(max_workers=2) as ex:
            results = list(ex.map(_cancel, ["Cancel A", "Cancel B"]))

        oks = [r for r in results if r[0] == "ok"]
        errs = [r for r in results if r[0] == "err"]
        assert len(oks) == 1 and len(errs) == 1
        assert errs[0][1] == "ORDER_ALREADY_CANCELLED"

        with SessionFactory() as db:
            ord_row = db.get(Order, order_id)
            pool_row = db.get(GroupPool, pool_id)
            alloc_row = db.get(GroupOrderAllocation, alloc_id)
            hist = db.scalars(select(OrderHistory).where(OrderHistory.order_id == order_id, OrderHistory.action == "cancelled")).all()
            assert ord_row is not None and ord_row.status == "cancelled"
            assert pool_row is not None and pool_row.allocated_quantity == Decimal("0.000")
            assert alloc_row is not None and alloc_row.payout_status == "cancelled"
            assert len(hist) == 1
    finally:
        engine.dispose()
        _drop_agrimart_concurrency_db()


def test_pg16_phase_a3_settlement_rollback_and_valid_retry(monkeypatch: pytest.MonkeyPatch):
    """Verify PostgreSQL 16 rolls back partial settlement mutations on exception and permits clean retry."""
    if not _create_agrimart_concurrency_db():
        pytest.skip("PostgreSQL 16 test instance is not reachable.")
    engine, SessionFactory = _setup_agrimart_concurrency_engine()
    try:
        from app.models.pool import GroupOrderAllocation
        from app.models.system import AdminAuditLog
        from app.schemas.pool import AllocationSettleRequest
        from app.services import audit_service, pool_service

        with SessionFactory() as db:
            _, _, alloc_id, _, admin_id = _seed_pg16_paid_collective_pool(db, phone_prefix="98764000")

        def _boom(*_args, **_kwargs):
            raise RuntimeError("Simulated PG16 audit failure")

        monkeypatch.setattr(audit_service, "record_admin_audit", _boom)
        with SessionFactory() as db:
            adm = db.get(User, admin_id)
            assert adm is not None
            with pytest.raises(RuntimeError, match="Simulated PG16 audit failure"):
                pool_service.settle_allocation_manually(
                    db,
                    allocation_id=alloc_id,
                    admin=adm,
                    payload=AllocationSettleRequest(settlement_reference="NEFT-PG16-BOOM"),
                )
            db.rollback()
        monkeypatch.undo()

        with SessionFactory() as db:
            alloc_row = db.get(GroupOrderAllocation, alloc_id)
            assert alloc_row is not None
            assert alloc_row.payout_status == "ready_for_manual_payout"
            assert alloc_row.settled_at is None
            assert db.scalars(select(AdminAuditLog).where(AdminAuditLog.action == "pool_allocation_settled_manually")).all() == []

            adm = db.get(User, admin_id)
            assert adm is not None
            settled = pool_service.settle_allocation_manually(
                db,
                allocation_id=alloc_id,
                admin=adm,
                payload=AllocationSettleRequest(settlement_reference="NEFT-PG16-RETRY-OK"),
            )
            assert settled.payout_status == "settled_manually"
    finally:
        engine.dispose()
        _drop_agrimart_concurrency_db()


def test_pg16_phase_a3_concurrent_partial_pool_bid_acceptance():
    """Verify PostgreSQL 16 prevents over-allocation on concurrent partial bids while preserving remaining capacity."""
    if not _create_agrimart_concurrency_db():
        pytest.skip("PostgreSQL 16 test instance is not reachable.")
    engine, SessionFactory = _setup_agrimart_concurrency_engine()
    try:
        from app.schemas.pool import PoolCreateRequest, PoolJoinRequest, PoolPlaceBidRequest
        from app.services import pool_service

        with SessionFactory() as db:
            f1 = register_user(db, RegisterRequest(full_name="PG Part F1", phone="9876500001", password="StrongPassword@123", role="farmer", state="Maharashtra", district="Nashik")).user
            f2 = register_user(db, RegisterRequest(full_name="PG Part F2", phone="9876500002", password="StrongPassword@123", role="farmer", state="Maharashtra", district="Pune")).user
            b1 = register_user(db, RegisterRequest(full_name="PG Part B1", phone="9876500003", password="StrongPassword@123", role="buyer", state="Maharashtra", district="Mumbai")).user
            b2 = register_user(db, RegisterRequest(full_name="PG Part B2", phone="9876500004", password="StrongPassword@123", role="buyer", state="Maharashtra", district="Thane")).user
            b3 = register_user(db, RegisterRequest(full_name="PG Part B3", phone="9876500005", password="StrongPassword@123", role="buyer", state="Maharashtra", district="Pune")).user

            u1, u2, ub1, ub2, ub3 = db.get(User, f1.id), db.get(User, f2.id), db.get(User, b1.id), db.get(User, b2.id), db.get(User, b3.id)
            assert u1 and u2 and ub1 and ub2 and ub3
            c1 = create_crop_listing(db, farmer=u1, payload=CropCreateRequest(crop_name="Soybean", category="Oilseeds", quantity=Decimal("40.000"), unit="quintal", min_price_per_unit=Decimal("4000.00"), quality_grade="A", harvest_date=date.today(), state="Maharashtra", district="Nashik", status="active"))
            c2 = create_crop_listing(db, farmer=u2, payload=CropCreateRequest(crop_name="Soybean", category="Oilseeds", quantity=Decimal("60.000"), unit="quintal", min_price_per_unit=Decimal("4000.00"), quality_grade="A", harvest_date=date.today(), state="Maharashtra", district="Pune", status="active"))

            pool = pool_service.create_pool(
                db,
                creator=u1,
                payload=PoolCreateRequest(
                    title="PG16 Partial Capacity Pool",
                    crop_name="Soybean",
                    category="Oilseeds",
                    quality_grade="A",
                    target_quantity=Decimal("100.000"),
                    unit="quintal",
                    target_price_per_unit=Decimal("4200.00"),
                    state="Maharashtra",
                    district="Nashik",
                    deadline_at=_future_pool_deadline(),
                    initial_status="open",
                    initial_listing_id=c1.id,
                    initial_contribution_quantity=Decimal("40.000"),
                ),
            )
            pool_service.join_pool(db, pool_id=pool.id, farmer=u2, payload=PoolJoinRequest(listing_id=c2.id, contributed_quantity=Decimal("60.000")))
            pool_service.open_pool_bidding(db, pool_id=pool.id, actor=u1)
            d1 = pool_service.place_pool_bid(db, pool_id=pool.id, buyer=ub1, payload=PoolPlaceBidRequest(offered_price_per_unit=Decimal("4300.00"), quantity_requested=Decimal("40.000")))
            d2 = pool_service.place_pool_bid(db, pool_id=pool.id, buyer=ub2, payload=PoolPlaceBidRequest(offered_price_per_unit=Decimal("4350.00"), quantity_requested=Decimal("70.000")))
            bid_ids = [d1.bids[0].id, d2.bids[0].id]
            assert len(bid_ids) == 2 and bid_ids[0] != bid_ids[1]
            pool_id, u1_id, ub3_id = pool.id, u1.id, ub3.id

        barrier = threading.Barrier(2)

        def _accept_partial(bid_id):
            with SessionFactory() as wdb:
                u = wdb.get(User, u1_id)
                assert u is not None
                barrier.wait(timeout=10)
                try:
                    pool_service.accept_pool_bid(wdb, pool_id=pool_id, bid_id=bid_id, actor=u)
                    return ("ok", bid_id)
                except AppException as exc:
                    wdb.rollback()
                    return ("err", exc.code)

        with ThreadPoolExecutor(max_workers=2) as ex:
            results = list(ex.map(_accept_partial, bid_ids))

        oks = [r for r in results if r[0] == "ok"]
        errs = [r for r in results if r[0] == "err"]
        assert len(oks) == 1 and len(errs) == 1
        assert errs[0][1] == "INSUFFICIENT_POOL_QUANTITY"

        # Pool remains in 'bidding' with remaining capacity available for follow-up bid
        with SessionFactory() as db:
            p = db.get(GroupPool, pool_id)
            assert p is not None and p.status == "bidding"
            remaining = (p.current_quantity - p.allocated_quantity).quantize(Decimal("0.001"))
            assert remaining in (Decimal("60.000"), Decimal("30.000"))
            u1_row = db.get(User, u1_id)
            ub3_row = db.get(User, ub3_id)
            assert u1_row and ub3_row
            d3 = pool_service.place_pool_bid(db, pool_id=pool_id, buyer=ub3_row, payload=PoolPlaceBidRequest(offered_price_per_unit=Decimal("4400.00"), quantity_requested=remaining))
            followup_bid = next(b for b in d3.bids if b.status == "pending" and b.quantity_requested == remaining)
            final_detail = pool_service.accept_pool_bid(db, pool_id=pool_id, bid_id=followup_bid.id, actor=u1_row)
            assert final_detail.status == "order_created"
            assert final_detail.allocated_quantity == Decimal("100.000")
            assert len(final_detail.orders) == 2
    finally:
        engine.dispose()
        _drop_agrimart_concurrency_db()



