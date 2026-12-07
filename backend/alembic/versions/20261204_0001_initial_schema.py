"""Initial 16-table MandiMitra schema

Revision ID: 20261204_0001
Revises:
Create Date: 2026-12-04 15:22:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "20261204_0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

jsonb_type = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("full_name", sa.String(length=120), nullable=False),
        sa.Column("phone", sa.String(length=15), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column("preferred_language", sa.String(length=5), nullable=False, server_default="en"),
        sa.Column("state", sa.String(length=80), nullable=False),
        sa.Column("district", sa.String(length=80), nullable=False),
        sa.Column("village_or_city", sa.String(length=120), nullable=True),
        sa.Column("address", sa.Text(), nullable=True),
        sa.Column("latitude", sa.Numeric(precision=9, scale=6), nullable=True),
        sa.Column("longitude", sa.Numeric(precision=9, scale=6), nullable=True),
        sa.Column(
            "verification_status",
            sa.String(length=20),
            nullable=False,
            server_default="pending",
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("profile_image_url", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint("role IN ('farmer', 'buyer', 'admin')", name="ck_users_role"),
        sa.CheckConstraint(
            "preferred_language IN ('en', 'hi', 'mr')", name="ck_users_preferred_language"
        ),
        sa.CheckConstraint(
            "verification_status IN ('pending', 'verified', 'rejected')",
            name="ck_users_verification_status",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email"),
        sa.UniqueConstraint("phone"),
    )
    op.create_index("ix_users_role_active", "users", ["role", "is_active"], unique=False)
    op.create_index("ix_users_state_district", "users", ["state", "district"], unique=False)

    op.create_table(
        "mandis",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("market_code", sa.String(length=40), nullable=True),
        sa.Column("state", sa.String(length=80), nullable=False),
        sa.Column("district", sa.String(length=80), nullable=False),
        sa.Column("latitude", sa.Numeric(precision=9, scale=6), nullable=False),
        sa.Column("longitude", sa.Numeric(precision=9, scale=6), nullable=False),
        sa.Column(
            "operating_days",
            sa.String(length=80),
            nullable=False,
            server_default="Mon-Sat",
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("market_code"),
    )

    op.create_table(
        "farmer_profiles",
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("farm_size_acres", sa.Numeric(precision=8, scale=2), nullable=True),
        sa.Column("primary_crops", jsonb_type, nullable=False),
        sa.Column("fpo_name", sa.String(length=150), nullable=True),
        sa.Column("upi_id", sa.String(length=100), nullable=True),
        sa.Column("bank_account_last4", sa.String(length=4), nullable=True),
        sa.Column("kyc_doc_ref", sa.String(length=100), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "farm_size_acres IS NULL OR farm_size_acres >= 0",
            name="ck_farmer_profiles_farm_size_non_negative",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id"),
    )

    op.create_table(
        "buyer_profiles",
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("business_name", sa.String(length=150), nullable=False),
        sa.Column("business_type", sa.String(length=40), nullable=False),
        sa.Column("gst_number", sa.String(length=20), nullable=True),
        sa.Column("mandi_license_no", sa.String(length=60), nullable=True),
        sa.Column("preferred_categories", jsonb_type, nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "business_type IN ('wholesaler', 'retailer', 'processor', 'exporter', 'mandi_trader', 'fpo_buyer')",
            name="ck_buyer_profiles_business_type",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id"),
    )

    op.create_table(
        "crop_listings",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("farmer_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("crop_name", sa.String(length=100), nullable=False),
        sa.Column("category", sa.String(length=60), nullable=False),
        sa.Column("variety", sa.String(length=100), nullable=True),
        sa.Column("quantity", sa.Numeric(precision=12, scale=3), nullable=False),
        sa.Column("initial_quantity", sa.Numeric(precision=12, scale=3), nullable=False),
        sa.Column("unit", sa.String(length=20), nullable=False),
        sa.Column("min_price_per_unit", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("quality_grade", sa.String(length=20), nullable=False),
        sa.Column("harvest_date", sa.Date(), nullable=False),
        sa.Column("available_until", sa.Date(), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("state", sa.String(length=80), nullable=False),
        sa.Column("district", sa.String(length=80), nullable=False),
        sa.Column("latitude", sa.Numeric(precision=9, scale=6), nullable=True),
        sa.Column("longitude", sa.Numeric(precision=9, scale=6), nullable=True),
        sa.Column("image_urls", jsonb_type, nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="active"),
        sa.Column("moderation_note", sa.Text(), nullable=True),
        sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint("quantity >= 0", name="ck_crop_listings_quantity_non_negative"),
        sa.CheckConstraint(
            "initial_quantity > 0", name="ck_crop_listings_initial_quantity_positive"
        ),
        sa.CheckConstraint("unit IN ('kg', 'quintal', 'ton')", name="ck_crop_listings_unit"),
        sa.CheckConstraint(
            "min_price_per_unit > 0", name="ck_crop_listings_min_price_positive"
        ),
        sa.CheckConstraint(
            "quality_grade IN ('A', 'B', 'C', 'organic')",
            name="ck_crop_listings_quality_grade",
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'active', 'in_pool', 'reserved', 'sold', 'expired', 'archived')",
            name="ck_crop_listings_status",
        ),
        sa.ForeignKeyConstraint(["farmer_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_crop_listings_crop_name", "crop_listings", ["crop_name"], unique=False)
    op.create_index(
        "ix_crop_listings_farmer_status", "crop_listings", ["farmer_id", "status"], unique=False
    )
    op.create_index(
        "ix_crop_listings_market_filter",
        "crop_listings",
        ["status", "category", "state", "district"],
        unique=False,
    )

    op.create_table(
        "group_pools",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("creator_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("mandi_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("crop_name", sa.String(length=100), nullable=False),
        sa.Column("category", sa.String(length=60), nullable=False),
        sa.Column("variety", sa.String(length=100), nullable=True),
        sa.Column("quality_grade", sa.String(length=20), nullable=False),
        sa.Column("target_quantity", sa.Numeric(precision=12, scale=3), nullable=False),
        sa.Column(
            "current_quantity",
            sa.Numeric(precision=12, scale=3),
            nullable=False,
            server_default="0",
        ),
        sa.Column("unit", sa.String(length=20), nullable=False),
        sa.Column("target_price_per_unit", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("state", sa.String(length=80), nullable=False),
        sa.Column("district", sa.String(length=80), nullable=False),
        sa.Column("deadline_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="open"),
        sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "quality_grade IN ('A', 'B', 'C', 'organic')",
            name="ck_group_pools_quality_grade",
        ),
        sa.CheckConstraint(
            "target_quantity > 0", name="ck_group_pools_target_quantity_positive"
        ),
        sa.CheckConstraint(
            "current_quantity >= 0", name="ck_group_pools_current_quantity_non_negative"
        ),
        sa.CheckConstraint("unit IN ('kg', 'quintal', 'ton')", name="ck_group_pools_unit"),
        sa.CheckConstraint(
            "target_price_per_unit > 0", name="ck_group_pools_target_price_positive"
        ),
        sa.CheckConstraint(
            "status IN ('open', 'locked', 'bidding', 'sold', 'cancelled')",
            name="ck_group_pools_status",
        ),
        sa.ForeignKeyConstraint(["creator_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["mandi_id"], ["mandis.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_group_pools_deadline", "group_pools", ["deadline_at"], unique=False)
    op.create_index(
        "ix_group_pools_filter",
        "group_pools",
        ["status", "crop_name", "state", "district"],
        unique=False,
    )

    op.create_table(
        "group_pool_members",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("pool_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("farmer_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("crop_listing_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("contributed_quantity", sa.Numeric(precision=12, scale=3), nullable=False),
        sa.Column(
            "share_percentage",
            sa.Numeric(precision=5, scale=2),
            nullable=False,
            server_default="0",
        ),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="joined"),
        sa.Column(
            "joined_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "contributed_quantity > 0", name="ck_group_pool_members_quantity_positive"
        ),
        sa.CheckConstraint(
            "status IN ('joined', 'confirmed', 'withdrawn')",
            name="ck_group_pool_members_status",
        ),
        sa.ForeignKeyConstraint(["crop_listing_id"], ["crop_listings.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["farmer_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["pool_id"], ["group_pools.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("pool_id", "farmer_id", name="uq_pool_farmer"),
    )

    op.create_table(
        "bids",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("listing_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("pool_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("buyer_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("quantity_requested", sa.Numeric(precision=12, scale=3), nullable=False),
        sa.Column("offered_price_per_unit", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("total_amount", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("message", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"),
        sa.Column("last_actor_role", sa.String(length=20), nullable=False, server_default="buyer"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(listing_id IS NOT NULL AND pool_id IS NULL) OR (listing_id IS NULL AND pool_id IS NOT NULL)",
            name="ck_bid_target_xor",
        ),
        sa.CheckConstraint("quantity_requested > 0", name="ck_bids_quantity_positive"),
        sa.CheckConstraint("offered_price_per_unit > 0", name="ck_bids_price_positive"),
        sa.CheckConstraint(
            "status IN ('pending', 'countered', 'accepted', 'rejected', 'withdrawn', 'expired')",
            name="ck_bids_status",
        ),
        sa.ForeignKeyConstraint(["buyer_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["listing_id"], ["crop_listings.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["pool_id"], ["group_pools.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_bids_buyer_status", "bids", ["buyer_id", "status"], unique=False)
    op.create_index("ix_bids_listing_status", "bids", ["listing_id", "status"], unique=False)
    op.create_index("ix_bids_pool_status", "bids", ["pool_id", "status"], unique=False)

    op.create_table(
        "bid_negotiations",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("bid_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("sender_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("sender_role", sa.String(length=20), nullable=False),
        sa.Column("action", sa.String(length=20), nullable=False),
        sa.Column("proposed_price_per_unit", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("proposed_quantity", sa.Numeric(precision=12, scale=3), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "action IN ('offer', 'counter', 'accept', 'reject', 'withdraw')",
            name="ck_bid_negotiations_action",
        ),
        sa.ForeignKeyConstraint(["bid_id"], ["bids.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["sender_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "orders",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("order_number", sa.String(length=30), nullable=False),
        sa.Column("buyer_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("farmer_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("listing_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("pool_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("bid_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("crop_name", sa.String(length=100), nullable=False),
        sa.Column("quantity", sa.Numeric(precision=12, scale=3), nullable=False),
        sa.Column("unit", sa.String(length=20), nullable=False),
        sa.Column("agreed_price_per_unit", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("total_amount", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("delivery_address", sa.Text(), nullable=False),
        sa.Column("delivery_district", sa.String(length=80), nullable=False),
        sa.Column("delivery_state", sa.String(length=80), nullable=False),
        sa.Column("logistics_notes", sa.Text(), nullable=True),
        sa.Column(
            "status",
            sa.String(length=30),
            nullable=False,
            server_default="pending_confirmation",
        ),
        sa.Column("dispute_reason", sa.Text(), nullable=True),
        sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint("quantity > 0", name="ck_orders_quantity_positive"),
        sa.CheckConstraint("agreed_price_per_unit > 0", name="ck_orders_agreed_price_positive"),
        sa.CheckConstraint(
            "status IN ('pending_confirmation', 'confirmed', 'packed', 'in_transit', 'delivered', 'completed', 'cancelled', 'disputed')",
            name="ck_orders_status",
        ),
        sa.ForeignKeyConstraint(["bid_id"], ["bids.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["buyer_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["farmer_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["listing_id"], ["crop_listings.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["pool_id"], ["group_pools.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("bid_id"),
        sa.UniqueConstraint("order_number"),
    )
    op.create_index("ix_orders_buyer_status", "orders", ["buyer_id", "status"], unique=False)
    op.create_index("ix_orders_created_at", "orders", ["created_at"], unique=False)
    op.create_index("ix_orders_farmer_status", "orders", ["farmer_id", "status"], unique=False)

    op.create_table(
        "mandi_prices",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("mandi_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("crop_name", sa.String(length=100), nullable=False),
        sa.Column("category", sa.String(length=60), nullable=False),
        sa.Column("variety", sa.String(length=100), nullable=False, server_default="Standard"),
        sa.Column("min_price", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("modal_price", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("max_price", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("unit", sa.String(length=20), nullable=False, server_default="quintal"),
        sa.Column("arrival_quantity_tonnes", sa.Numeric(precision=10, scale=2), nullable=True),
        sa.Column("recorded_date", sa.Date(), nullable=False),
        sa.Column("source", sa.String(length=80), nullable=False, server_default="admin_entry"),
        sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint("min_price >= 0", name="ck_mandi_prices_min_non_negative"),
        sa.CheckConstraint("modal_price >= min_price", name="ck_mandi_prices_modal_ge_min"),
        sa.CheckConstraint("max_price >= modal_price", name="ck_mandi_prices_max_ge_modal"),
        sa.ForeignKeyConstraint(["mandi_id"], ["mandis.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "mandi_id", "crop_name", "variety", "recorded_date",
            name="uq_mandi_crop_variety_date",
        ),
    )
    op.create_index(
        "ix_mandi_prices_crop_date", "mandi_prices", ["crop_name", "recorded_date"], unique=False
    )
    op.create_index(
        "ix_mandi_prices_mandi_date", "mandi_prices", ["mandi_id", "recorded_date"], unique=False
    )

    op.create_table(
        "price_alerts",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("mandi_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("crop_name", sa.String(length=100), nullable=False),
        sa.Column("target_price", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("condition", sa.String(length=10), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("last_triggered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint("target_price > 0", name="ck_price_alerts_target_positive"),
        sa.CheckConstraint("condition IN ('above', 'below')", name="ck_price_alerts_condition"),
        sa.ForeignKeyConstraint(["mandi_id"], ["mandis.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "chat_sessions",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("language", sa.String(length=5), nullable=False, server_default="en"),
        sa.Column(
            "title",
            sa.String(length=140),
            nullable=False,
            server_default="Kisan Sahayak Chat",
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint("language IN ('en', 'hi', 'mr')", name="ck_chat_sessions_language"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "chat_messages",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("session_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("sender", sa.String(length=15), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("language", sa.String(length=5), nullable=False),
        sa.Column("tool_calls_used", jsonb_type, nullable=False),
        sa.Column("data_sources", jsonb_type, nullable=False),
        sa.Column(
            "contains_demo_data", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint("sender IN ('user', 'assistant')", name="ck_chat_messages_sender"),
        sa.CheckConstraint("language IN ('en', 'hi', 'mr')", name="ck_chat_messages_language"),
        sa.ForeignKeyConstraint(["session_id"], ["chat_sessions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "notifications",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("type", sa.String(length=40), nullable=False),
        sa.Column("title", sa.String(length=140), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("reference_type", sa.String(length=40), nullable=True),
        sa.Column("reference_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("is_read", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_notifications_user_read_created",
        "notifications",
        ["user_id", "is_read", "created_at"],
        unique=False,
    )

    op.create_table(
        "admin_audit_logs",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("admin_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("action", sa.String(length=60), nullable=False),
        sa.Column("target_type", sa.String(length=40), nullable=False),
        sa.Column("target_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("details", jsonb_type, nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["admin_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    op.drop_table("admin_audit_logs")
    op.drop_index("ix_notifications_user_read_created", table_name="notifications")
    op.drop_table("notifications")
    op.drop_table("chat_messages")
    op.drop_table("chat_sessions")
    op.drop_table("price_alerts")
    op.drop_index("ix_mandi_prices_mandi_date", table_name="mandi_prices")
    op.drop_index("ix_mandi_prices_crop_date", table_name="mandi_prices")
    op.drop_table("mandi_prices")
    op.drop_index("ix_orders_farmer_status", table_name="orders")
    op.drop_index("ix_orders_created_at", table_name="orders")
    op.drop_index("ix_orders_buyer_status", table_name="orders")
    op.drop_table("orders")
    op.drop_table("bid_negotiations")
    op.drop_index("ix_bids_pool_status", table_name="bids")
    op.drop_index("ix_bids_listing_status", table_name="bids")
    op.drop_index("ix_bids_buyer_status", table_name="bids")
    op.drop_table("bids")
    op.drop_table("group_pool_members")
    op.drop_index("ix_group_pools_filter", table_name="group_pools")
    op.drop_index("ix_group_pools_deadline", table_name="group_pools")
    op.drop_table("group_pools")
    op.drop_index("ix_crop_listings_market_filter", table_name="crop_listings")
    op.drop_index("ix_crop_listings_farmer_status", table_name="crop_listings")
    op.drop_index("ix_crop_listings_crop_name", table_name="crop_listings")
    op.drop_table("crop_listings")
    op.drop_table("buyer_profiles")
    op.drop_table("farmer_profiles")
    op.drop_table("mandis")
    op.drop_index("ix_users_state_district", table_name="users")
    op.drop_index("ix_users_role_active", table_name="users")
    op.drop_table("users")
