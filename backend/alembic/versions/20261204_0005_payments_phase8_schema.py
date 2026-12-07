"""Create payments, payment_refunds, payment_webhook_events, sequences, and update order payment_status

Revision ID: 20261204_0005
Revises: 20261204_0004
Create Date: 2026-12-05 16:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "20261204_0005"
down_revision: Union[str, None] = "20261204_0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

JSONB_VARIANT = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute(sa.text("CREATE SEQUENCE IF NOT EXISTS payment_reference_seq START WITH 1 INCREMENT BY 1"))
        op.execute(sa.text("CREATE SEQUENCE IF NOT EXISTS refund_reference_seq START WITH 1 INCREMENT BY 1"))

    with op.batch_alter_table("orders") as batch_op:
        batch_op.drop_constraint("ck_orders_payment_status", type_="check")
        batch_op.alter_column("payment_status", server_default="pending")
        batch_op.create_check_constraint(
            "ck_orders_payment_status",
            "payment_status IN ("
            "'pending', 'paid', 'failed', 'refund_pending', "
            "'partially_refunded', 'refunded', 'reconciliation_required', "
            "'pending_not_integrated'"
            ")",
        )

    op.execute(
        sa.text(
            "UPDATE orders SET payment_status = 'pending' "
            "WHERE payment_status = 'pending_not_integrated'"
        )
    )

    op.create_table(
        "payments",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("payment_reference", sa.String(length=40), nullable=False),
        sa.Column("order_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("buyer_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("provider", sa.String(length=30), nullable=False, server_default="razorpay"),
        sa.Column("gateway_order_id", sa.String(length=100), nullable=True),
        sa.Column("gateway_payment_id", sa.String(length=100), nullable=True),
        sa.Column("amount", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("amount_paise", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(length=10), nullable=False, server_default="INR"),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="created"),
        sa.Column(
            "is_primary_capture",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.Column(
            "needs_reconciliation",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.Column("reconciliation_reason", sa.Text(), nullable=True),
        sa.Column("payment_method", sa.String(length=50), nullable=True),
        sa.Column(
            "gateway_signature_verified",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.Column("gateway_response_ref", JSONB_VARIANT, nullable=True),
        sa.Column("failure_code", sa.String(length=80), nullable=True),
        sa.Column("failure_reason", sa.Text(), nullable=True),
        sa.Column("idempotency_key", sa.String(length=100), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("captured_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.CheckConstraint("amount > 0", name="ck_payments_amount_positive"),
        sa.CheckConstraint("amount_paise > 0", name="ck_payments_amount_paise_positive"),
        sa.CheckConstraint("currency IN ('INR')", name="ck_payments_currency"),
        sa.CheckConstraint("provider IN ('razorpay')", name="ck_payments_provider"),
        sa.CheckConstraint(
            "status IN ("
            "'created', 'pending', 'authorized', 'captured', 'failed', "
            "'cancelled', 'refund_pending', 'partially_refunded', 'refunded'"
            ")",
            name="ck_payments_status",
        ),
        sa.ForeignKeyConstraint(["buyer_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("gateway_order_id"),
        sa.UniqueConstraint("gateway_payment_id"),
        sa.UniqueConstraint("idempotency_key"),
        sa.UniqueConstraint("payment_reference"),
    )
    op.create_index("ix_payments_buyer_created", "payments", ["buyer_id", "created_at"], unique=False)
    op.create_index("ix_payments_gateway_order", "payments", ["gateway_order_id"], unique=False)
    op.create_index("ix_payments_order_status", "payments", ["order_id", "status"], unique=False)
    op.create_index(
        "uq_payments_single_primary_capture_per_order",
        "payments",
        ["order_id"],
        unique=True,
        postgresql_where=sa.text("is_primary_capture = true"),
        sqlite_where=sa.text("is_primary_capture = 1"),
    )

    op.create_table(
        "payment_refunds",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("refund_reference", sa.String(length=40), nullable=False),
        sa.Column("payment_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("order_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("initiated_by_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("provider", sa.String(length=30), nullable=False, server_default="razorpay"),
        sa.Column("gateway_refund_id", sa.String(length=100), nullable=True),
        sa.Column("amount", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("amount_paise", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(length=10), nullable=False, server_default="INR"),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="pending"),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("idempotency_key", sa.String(length=100), nullable=True),
        sa.Column("failure_reason", sa.Text(), nullable=True),
        sa.Column("gateway_response_ref", JSONB_VARIANT, nullable=True),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.CheckConstraint("amount > 0", name="ck_payment_refunds_amount_positive"),
        sa.CheckConstraint("amount_paise > 0", name="ck_payment_refunds_amount_paise_positive"),
        sa.CheckConstraint("currency IN ('INR')", name="ck_payment_refunds_currency"),
        sa.CheckConstraint("provider IN ('razorpay')", name="ck_payment_refunds_provider"),
        sa.CheckConstraint(
            "status IN ('pending', 'processed', 'failed')",
            name="ck_payment_refunds_status",
        ),
        sa.ForeignKeyConstraint(["initiated_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["payment_id"], ["payments.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("gateway_refund_id"),
        sa.UniqueConstraint("idempotency_key"),
        sa.UniqueConstraint("refund_reference"),
    )
    op.create_index("ix_payment_refunds_order_created", "payment_refunds", ["order_id", "created_at"], unique=False)
    op.create_index("ix_payment_refunds_payment_status", "payment_refunds", ["payment_id", "status"], unique=False)

    op.create_table(
        "payment_webhook_events",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("provider", sa.String(length=30), nullable=False),
        sa.Column("event_id", sa.String(length=120), nullable=False),
        sa.Column("event_type", sa.String(length=80), nullable=False),
        sa.Column("gateway_order_id", sa.String(length=100), nullable=True),
        sa.Column("gateway_payment_id", sa.String(length=100), nullable=True),
        sa.Column("gateway_refund_id", sa.String(length=100), nullable=True),
        sa.Column(
            "signature_verified",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.Column("processing_status", sa.String(length=30), nullable=False, server_default="received"),
        sa.Column("outcome_note", sa.Text(), nullable=True),
        sa.Column("sanitized_payload", JSONB_VARIANT, nullable=True),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint("provider IN ('razorpay')", name="ck_payment_webhook_provider"),
        sa.CheckConstraint(
            "processing_status IN ('received', 'processed', 'ignored', 'failed', 'duplicate')",
            name="ck_payment_webhook_status",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("provider", "event_id", name="uq_webhook_provider_event_id"),
    )
    op.create_index("ix_webhook_gateway_order", "payment_webhook_events", ["gateway_order_id"], unique=False)
    op.create_index("ix_webhook_gateway_payment", "payment_webhook_events", ["gateway_payment_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_webhook_gateway_payment", table_name="payment_webhook_events")
    op.drop_index("ix_webhook_gateway_order", table_name="payment_webhook_events")
    op.drop_table("payment_webhook_events")

    op.drop_index("ix_payment_refunds_payment_status", table_name="payment_refunds")
    op.drop_index("ix_payment_refunds_order_created", table_name="payment_refunds")
    op.drop_table("payment_refunds")

    op.drop_index("uq_payments_single_primary_capture_per_order", table_name="payments")
    op.drop_index("ix_payments_order_status", table_name="payments")
    op.drop_index("ix_payments_gateway_order", table_name="payments")
    op.drop_index("ix_payments_buyer_created", table_name="payments")
    op.drop_table("payments")

    op.execute(sa.text("UPDATE orders SET payment_status = 'pending_not_integrated'"))

    with op.batch_alter_table("orders") as batch_op:
        batch_op.drop_constraint("ck_orders_payment_status", type_="check")
        batch_op.alter_column("payment_status", server_default="pending_not_integrated")
        batch_op.create_check_constraint(
            "ck_orders_payment_status",
            "payment_status IN ('pending_not_integrated')",
        )

    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute(sa.text("DROP SEQUENCE IF EXISTS refund_reference_seq"))
        op.execute(sa.text("DROP SEQUENCE IF EXISTS payment_reference_seq"))
