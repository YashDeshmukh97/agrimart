"""Add transporter role, transporter_profiles, buyer_addresses, deliveries, delivery_history, delivery_proofs

Revision ID: 20261204_0006
Revises: 20261204_0005
Create Date: 2026-12-05 16:30:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "20261204_0006"
down_revision: Union[str, None] = "20261204_0005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

JSONB_VARIANT = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute(sa.text("CREATE SEQUENCE IF NOT EXISTS delivery_reference_seq START WITH 1 INCREMENT BY 1"))

    with op.batch_alter_table("users") as batch_op:
        batch_op.drop_constraint("ck_users_role", type_="check")
        batch_op.create_check_constraint(
            "ck_users_role",
            "role IN ('farmer', 'buyer', 'transporter', 'admin')",
        )

    op.create_table(
        "transporter_profiles",
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("display_name", sa.String(length=120), nullable=False),
        sa.Column("phone_number", sa.String(length=15), nullable=False),
        sa.Column("transport_business_name", sa.String(length=150), nullable=False),
        sa.Column("vehicle_type", sa.String(length=40), nullable=False),
        sa.Column("vehicle_registration_ref", sa.String(length=40), nullable=False),
        sa.Column("service_regions", JSONB_VARIANT, nullable=False),
        sa.Column("availability_status", sa.String(length=20), nullable=False, server_default="available"),
        sa.Column("account_status", sa.String(length=30), nullable=False, server_default="pending_verification"),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "vehicle_type IN ('mini_truck', 'pickup_van', 'tractor_trolley', 'heavy_truck', 'tempo', 'other')",
            name="ck_transporter_profiles_vehicle_type",
        ),
        sa.CheckConstraint(
            "availability_status IN ('available', 'busy', 'offline')",
            name="ck_transporter_profiles_availability",
        ),
        sa.CheckConstraint(
            "account_status IN ('pending_verification', 'active', 'inactive', 'suspended')",
            name="ck_transporter_profiles_account_status",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id"),
    )
    op.create_index(
        "ix_transporter_account_avail",
        "transporter_profiles",
        ["account_status", "availability_status"],
        unique=False,
    )

    op.create_table(
        "buyer_addresses",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("buyer_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("label", sa.String(length=60), nullable=False),
        sa.Column("recipient_name", sa.String(length=120), nullable=False),
        sa.Column("recipient_phone", sa.String(length=15), nullable=False),
        sa.Column("address_line", sa.String(length=250), nullable=False),
        sa.Column("locality", sa.String(length=120), nullable=True),
        sa.Column("city", sa.String(length=100), nullable=False),
        sa.Column("district", sa.String(length=80), nullable=False),
        sa.Column("state", sa.String(length=80), nullable=False),
        sa.Column("postal_code", sa.String(length=6), nullable=False),
        sa.Column("delivery_instructions", sa.Text(), nullable=True),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["buyer_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_buyer_addresses_buyer_default",
        "buyer_addresses",
        ["buyer_id", "is_default"],
        unique=False,
    )

    op.create_table(
        "deliveries",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("delivery_reference", sa.String(length=40), nullable=False),
        sa.Column("order_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("buyer_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("farmer_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("transporter_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("delivery_method", sa.String(length=30), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="requested"),
        sa.Column("is_active_attempt", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("pickup_address_snapshot", JSONB_VARIANT, nullable=False),
        sa.Column("delivery_address_snapshot", JSONB_VARIANT, nullable=True),
        sa.Column("delivery_instructions", sa.Text(), nullable=True),
        sa.Column("scheduled_pickup_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("scheduled_delivery_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("transporter_acknowledged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("farmer_ready_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("pickup_confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("dispatched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("failed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("failure_reason", sa.Text(), nullable=True),
        sa.Column("cancellation_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "delivery_method IN ('buyer_pickup', 'transporter_delivery')",
            name="ck_deliveries_method",
        ),
        sa.CheckConstraint(
            "status IN ("
            "'requested', 'awaiting_transporter', 'assigned', 'pickup_scheduled', "
            "'ready_for_pickup', 'picked_up', 'in_transit', 'delivery_attempted', "
            "'delivered', 'completed', 'cancelled', 'failed'"
            ")",
            name="ck_deliveries_status",
        ),
        sa.ForeignKeyConstraint(["buyer_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["farmer_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["transporter_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("delivery_reference"),
    )
    op.create_index("ix_deliveries_buyer_status", "deliveries", ["buyer_id", "status"], unique=False)
    op.create_index("ix_deliveries_farmer_status", "deliveries", ["farmer_id", "status"], unique=False)
    op.create_index("ix_deliveries_order_created", "deliveries", ["order_id", "created_at"], unique=False)
    op.create_index("ix_deliveries_transporter_status", "deliveries", ["transporter_id", "status"], unique=False)
    op.create_index(
        "uq_deliveries_single_active_per_order",
        "deliveries",
        ["order_id"],
        unique=True,
        postgresql_where=sa.text("is_active_attempt = true"),
        sqlite_where=sa.text("is_active_attempt = 1"),
    )

    op.create_table(
        "delivery_history",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("delivery_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("actor_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("actor_role", sa.String(length=20), nullable=False),
        sa.Column("previous_status", sa.String(length=30), nullable=True),
        sa.Column("new_status", sa.String(length=30), nullable=False),
        sa.Column("event_type", sa.String(length=40), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "actor_role IN ('buyer', 'farmer', 'transporter', 'admin')",
            name="ck_delivery_history_actor_role",
        ),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["delivery_id"], ["deliveries.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_delivery_history_delivery_created", "delivery_history", ["delivery_id", "created_at"], unique=False)

    op.create_table(
        "delivery_proofs",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("delivery_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("uploaded_by_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("actor_role", sa.String(length=20), nullable=False),
        sa.Column("proof_type", sa.String(length=40), nullable=False),
        sa.Column("reference_code", sa.String(length=120), nullable=False),
        sa.Column("storage_reference", sa.Text(), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("verification_status", sa.String(length=20), nullable=False, server_default="recorded"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "actor_role IN ('buyer', 'farmer', 'transporter')",
            name="ck_delivery_proofs_actor_role",
        ),
        sa.CheckConstraint(
            "proof_type IN ('pickup_handover', 'farmer_handover', 'transporter_pickup', 'delivery_proof', 'buyer_receipt')",
            name="ck_delivery_proofs_type",
        ),
        sa.CheckConstraint(
            "verification_status IN ('recorded', 'verified')",
            name="ck_delivery_proofs_verification",
        ),
        sa.ForeignKeyConstraint(["delivery_id"], ["deliveries.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["uploaded_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("delivery_id", "proof_type", "actor_role", name="uq_delivery_proof_actor_stage"),
    )
    op.create_index("ix_delivery_proofs_delivery_created", "delivery_proofs", ["delivery_id", "created_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_delivery_proofs_delivery_created", table_name="delivery_proofs")
    op.drop_table("delivery_proofs")

    op.drop_index("ix_delivery_history_delivery_created", table_name="delivery_history")
    op.drop_table("delivery_history")

    op.drop_index("uq_deliveries_single_active_per_order", table_name="deliveries")
    op.drop_index("ix_deliveries_transporter_status", table_name="deliveries")
    op.drop_index("ix_deliveries_order_created", table_name="deliveries")
    op.drop_index("ix_deliveries_farmer_status", table_name="deliveries")
    op.drop_index("ix_deliveries_buyer_status", table_name="deliveries")
    op.drop_table("deliveries")

    op.drop_index("ix_buyer_addresses_buyer_default", table_name="buyer_addresses")
    op.drop_table("buyer_addresses")

    op.drop_index("ix_transporter_account_avail", table_name="transporter_profiles")
    op.drop_table("transporter_profiles")

    op.execute(sa.text("DELETE FROM users WHERE role = 'transporter'"))
    with op.batch_alter_table("users") as batch_op:
        batch_op.drop_constraint("ck_users_role", type_="check")
        batch_op.create_check_constraint(
            "ck_users_role",
            "role IN ('farmer', 'buyer', 'admin')",
        )

    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute(sa.text("DROP SEQUENCE IF EXISTS delivery_reference_seq"))
