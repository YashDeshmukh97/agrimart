"""Add Phase D3 group pool lifecycle, moderation, partial member uniqueness, and group_order_allocations

Revision ID: 20261210_0009
Revises: 20261209_0008
Create Date: 2026-12-10 00:30:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "20261210_0009"
down_revision: Union[str, None] = "20261209_0008"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("group_pools") as batch_op:
        batch_op.drop_constraint("ck_group_pools_status", type_="check")
        batch_op.add_column(sa.Column("description", sa.Text(), nullable=True))
        batch_op.add_column(
            sa.Column(
                "allocated_quantity",
                sa.Numeric(precision=12, scale=3),
                nullable=False,
                server_default="0",
            )
        )
        batch_op.add_column(
            sa.Column(
                "moderation_status",
                sa.String(length=30),
                nullable=False,
                server_default="clear",
            )
        )
        batch_op.add_column(sa.Column("moderation_reason", sa.Text(), nullable=True))
        batch_op.add_column(
            sa.Column("moderated_at", sa.DateTime(timezone=True), nullable=True)
        )
        batch_op.add_column(
            sa.Column("moderated_by_id", sa.Uuid(as_uuid=True), nullable=True)
        )
        batch_op.create_foreign_key(
            "fk_group_pools_moderated_by_id_users",
            "users",
            ["moderated_by_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_check_constraint(
            "ck_group_pools_allocated_quantity_non_negative",
            "allocated_quantity >= 0",
        )
        batch_op.create_check_constraint(
            "ck_group_pools_allocated_lte_current",
            "allocated_quantity <= current_quantity",
        )
        batch_op.create_check_constraint(
            "ck_group_pools_status",
            "status IN ('draft', 'open', 'target_reached', 'locked', 'bidding', 'bid_accepted', 'order_created', 'completed', 'sold', 'cancelled', 'expired')",
        )
        batch_op.create_check_constraint(
            "ck_group_pools_moderation_status",
            "moderation_status IN ('clear', 'flagged', 'under_review', 'archived_by_admin')",
        )
        batch_op.create_index(
            "ix_group_pools_moderation_status", ["moderation_status"], unique=False
        )

    with op.batch_alter_table("group_pool_members") as batch_op:
        batch_op.drop_constraint("uq_pool_farmer", type_="unique")
        batch_op.add_column(
            sa.Column(
                "allocated_quantity",
                sa.Numeric(precision=12, scale=3),
                nullable=False,
                server_default="0",
            )
        )
        batch_op.add_column(
            sa.Column("withdrawn_at", sa.DateTime(timezone=True), nullable=True)
        )
        batch_op.add_column(sa.Column("withdrawal_reason", sa.Text(), nullable=True))
        batch_op.add_column(
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            )
        )
        batch_op.create_check_constraint(
            "ck_group_pool_members_allocated_non_negative",
            "allocated_quantity >= 0",
        )
        batch_op.create_check_constraint(
            "ck_group_pool_members_allocated_lte_contributed",
            "allocated_quantity <= contributed_quantity",
        )
        batch_op.create_index(
            "ix_group_pool_members_listing",
            ["crop_listing_id", "status"],
            unique=False,
        )

    op.create_index(
        "uq_pool_farmer_active",
        "group_pool_members",
        ["pool_id", "farmer_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('joined', 'confirmed')"),
        sqlite_where=sa.text("status IN ('joined', 'confirmed')"),
    )

    op.create_table(
        "group_order_allocations",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("order_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("pool_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("member_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("farmer_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("crop_listing_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column(
            "contributed_quantity_snapshot", sa.Numeric(precision=12, scale=3), nullable=False
        ),
        sa.Column("allocated_quantity", sa.Numeric(precision=12, scale=3), nullable=False),
        sa.Column("allocation_share_percentage", sa.Numeric(precision=6, scale=2), nullable=False),
        sa.Column("agreed_price_per_unit", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("allocated_amount", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column(
            "payout_status",
            sa.String(length=30),
            nullable=False,
            server_default="pending_settlement",
        ),
        sa.Column("settlement_reference", sa.String(length=120), nullable=True),
        sa.Column("settled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("pickup_state", sa.String(length=80), nullable=False),
        sa.Column("pickup_district", sa.String(length=80), nullable=False),
        sa.Column("pickup_location_note", sa.String(length=200), nullable=True),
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
        sa.CheckConstraint("contributed_quantity_snapshot > 0", name="ck_goa_contributed_positive"),
        sa.CheckConstraint("allocated_quantity > 0", name="ck_goa_allocated_positive"),
        sa.CheckConstraint(
            "allocated_quantity <= contributed_quantity_snapshot",
            name="ck_goa_allocated_lte_contributed",
        ),
        sa.CheckConstraint("agreed_price_per_unit > 0", name="ck_goa_price_positive"),
        sa.CheckConstraint("allocated_amount > 0", name="ck_goa_amount_positive"),
        sa.CheckConstraint(
            "payout_status IN ('pending_settlement', 'ready_for_manual_payout', 'settled_manually', 'cancelled')",
            name="ck_goa_payout_status",
        ),
        sa.ForeignKeyConstraint(["crop_listing_id"], ["crop_listings.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["farmer_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["member_id"], ["group_pool_members.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["pool_id"], ["group_pools.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("order_id", "member_id", name="uq_group_alloc_order_member"),
    )
    op.create_index("ix_group_order_alloc_order", "group_order_allocations", ["order_id"], unique=False)
    op.create_index(
        "ix_group_order_alloc_farmer_payout",
        "group_order_allocations",
        ["farmer_id", "payout_status"],
        unique=False,
    )
    op.create_index("ix_group_order_alloc_pool", "group_order_allocations", ["pool_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_group_order_alloc_pool", table_name="group_order_allocations")
    op.drop_index("ix_group_order_alloc_farmer_payout", table_name="group_order_allocations")
    op.drop_index("ix_group_order_alloc_order", table_name="group_order_allocations")
    op.drop_table("group_order_allocations")

    op.drop_index("uq_pool_farmer_active", table_name="group_pool_members")
    with op.batch_alter_table("group_pool_members") as batch_op:
        batch_op.drop_index("ix_group_pool_members_listing")
        batch_op.drop_constraint(
            "ck_group_pool_members_allocated_lte_contributed", type_="check"
        )
        batch_op.drop_constraint("ck_group_pool_members_allocated_non_negative", type_="check")
        batch_op.drop_column("updated_at")
        batch_op.drop_column("withdrawal_reason")
        batch_op.drop_column("withdrawn_at")
        batch_op.drop_column("allocated_quantity")
        batch_op.create_unique_constraint("uq_pool_farmer", ["pool_id", "farmer_id"])

    op.execute(
        sa.text(
            "UPDATE group_pools SET status = 'open' WHERE status NOT IN ('open', 'locked', 'bidding', 'sold', 'cancelled')"
        )
    )
    with op.batch_alter_table("group_pools") as batch_op:
        batch_op.drop_index("ix_group_pools_moderation_status")
        batch_op.drop_constraint("ck_group_pools_moderation_status", type_="check")
        batch_op.drop_constraint("ck_group_pools_status", type_="check")
        batch_op.drop_constraint("ck_group_pools_allocated_lte_current", type_="check")
        batch_op.drop_constraint("ck_group_pools_allocated_quantity_non_negative", type_="check")
        batch_op.drop_constraint("fk_group_pools_moderated_by_id_users", type_="foreignkey")
        batch_op.drop_column("moderated_by_id")
        batch_op.drop_column("moderated_at")
        batch_op.drop_column("moderation_reason")
        batch_op.drop_column("moderation_status")
        batch_op.drop_column("allocated_quantity")
        batch_op.drop_column("description")
        batch_op.create_check_constraint(
            "ck_group_pools_status",
            "status IN ('open', 'locked', 'bidding', 'sold', 'cancelled')",
        )
