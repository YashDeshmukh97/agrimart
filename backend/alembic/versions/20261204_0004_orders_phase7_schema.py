"""Extend orders with snapshots, sequence, cancellation fields, and create order_history

Revision ID: 20261204_0004
Revises: 20261204_0003
Create Date: 2026-12-05 15:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "20261204_0004"
down_revision: Union[str, None] = "20261204_0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute(sa.text("CREATE SEQUENCE IF NOT EXISTS order_number_seq START WITH 1 INCREMENT BY 1"))

    with op.batch_alter_table("orders") as batch_op:
        batch_op.drop_constraint("ck_orders_status", type_="check")
        batch_op.add_column(sa.Column("crop_category", sa.String(length=60), nullable=True))
        batch_op.add_column(sa.Column("crop_variety", sa.String(length=100), nullable=True))
        batch_op.add_column(sa.Column("crop_quality_grade", sa.String(length=20), nullable=True))
        batch_op.add_column(
            sa.Column(
                "payment_status",
                sa.String(length=30),
                nullable=False,
                server_default="pending_not_integrated",
            )
        )
        batch_op.add_column(
            sa.Column(
                "inventory_deducted",
                sa.Boolean(),
                nullable=False,
                server_default=sa.true(),
            )
        )
        batch_op.add_column(
            sa.Column(
                "inventory_restored",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            )
        )
        batch_op.add_column(sa.Column("cancellation_reason", sa.Text(), nullable=True))
        batch_op.add_column(sa.Column("cancelled_by_id", sa.Uuid(as_uuid=True), nullable=True))
        batch_op.add_column(sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.create_foreign_key(
            "fk_orders_cancelled_by_id",
            "users",
            ["cancelled_by_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_check_constraint(
            "ck_orders_status",
            "status IN ("
            "'placed', 'confirmed', 'processing', 'ready_for_pickup', "
            "'dispatched', 'delivered', 'completed', 'cancelled', "
            "'pending_confirmation', 'packed', 'in_transit', 'disputed'"
            ")",
        )
        batch_op.create_check_constraint(
            "ck_orders_payment_status",
            "payment_status IN ('pending_not_integrated')",
        )

    op.create_table(
        "order_history",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("order_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("actor_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("actor_role", sa.String(length=20), nullable=False),
        sa.Column("previous_status", sa.String(length=30), nullable=True),
        sa.Column("new_status", sa.String(length=30), nullable=False),
        sa.Column("action", sa.String(length=40), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "actor_role IN ('buyer', 'farmer', 'admin')",
            name="ck_order_history_actor_role",
        ),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_order_history_order_created",
        "order_history",
        ["order_id", "created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_order_history_order_created", table_name="order_history")
    op.drop_table("order_history")

    with op.batch_alter_table("orders") as batch_op:
        batch_op.drop_constraint("ck_orders_payment_status", type_="check")
        batch_op.drop_constraint("ck_orders_status", type_="check")
        batch_op.drop_constraint("fk_orders_cancelled_by_id", type_="foreignkey")
        batch_op.drop_column("completed_at")
        batch_op.drop_column("confirmed_at")
        batch_op.drop_column("cancelled_at")
        batch_op.drop_column("cancelled_by_id")
        batch_op.drop_column("cancellation_reason")
        batch_op.drop_column("inventory_restored")
        batch_op.drop_column("inventory_deducted")
        batch_op.drop_column("payment_status")
        batch_op.drop_column("crop_quality_grade")
        batch_op.drop_column("crop_variety")
        batch_op.drop_column("crop_category")
        batch_op.create_check_constraint(
            "ck_orders_status",
            "status IN ('pending_confirmation', 'confirmed', 'packed', 'in_transit', 'delivered', 'completed', 'cancelled', 'disputed')",
        )

    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute(sa.text("DROP SEQUENCE IF EXISTS order_number_seq"))
