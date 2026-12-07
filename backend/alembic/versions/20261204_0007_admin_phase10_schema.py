"""Add admin audit correlation/outcome, crop moderation status, and report query indexes

Revision ID: 20261204_0007
Revises: 20261204_0006
Create Date: 2026-12-07 21:05:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "20261204_0007"
down_revision: Union[str, None] = "20261204_0006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("admin_audit_logs") as batch_op:
        batch_op.add_column(sa.Column("request_id", sa.String(length=64), nullable=True))
        batch_op.add_column(
            sa.Column("outcome", sa.String(length=20), nullable=False, server_default="success")
        )
        batch_op.create_check_constraint(
            "ck_admin_audit_logs_outcome",
            "outcome IN ('success', 'failure')",
        )
        batch_op.create_index("ix_admin_audit_logs_created_at", ["created_at"], unique=False)
        batch_op.create_index(
            "ix_admin_audit_logs_admin_created", ["admin_id", "created_at"], unique=False
        )
        batch_op.create_index(
            "ix_admin_audit_logs_target", ["target_type", "target_id"], unique=False
        )

    with op.batch_alter_table("crop_listings") as batch_op:
        batch_op.add_column(
            sa.Column(
                "moderation_status",
                sa.String(length=30),
                nullable=False,
                server_default="clear",
            )
        )
        batch_op.add_column(
            sa.Column("moderated_at", sa.DateTime(timezone=True), nullable=True)
        )
        batch_op.add_column(
            sa.Column("moderated_by_id", sa.Uuid(as_uuid=True), nullable=True)
        )
        batch_op.create_check_constraint(
            "ck_crop_listings_moderation_status",
            "moderation_status IN ('clear', 'flagged', 'under_review', 'archived_by_admin')",
        )
        batch_op.create_foreign_key(
            "fk_crop_listings_moderated_by_id_users",
            "users",
            ["moderated_by_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index(
            "ix_crop_listings_moderation_status", ["moderation_status"], unique=False
        )
        batch_op.create_index("ix_crop_listings_created_at", ["created_at"], unique=False)

    op.execute(
        sa.text(
            """
            UPDATE crop_listings
            SET moderation_status = 'archived_by_admin'
            WHERE status = 'archived' AND archive_reason = 'admin_moderation'
            """
        )
    )

    op.create_index("ix_bids_created_at", "bids", ["created_at"], unique=False)
    op.create_index("ix_payments_created_at", "payments", ["created_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_payments_created_at", table_name="payments")
    op.drop_index("ix_bids_created_at", table_name="bids")

    with op.batch_alter_table("crop_listings") as batch_op:
        batch_op.drop_index("ix_crop_listings_created_at")
        batch_op.drop_index("ix_crop_listings_moderation_status")
        batch_op.drop_constraint("fk_crop_listings_moderated_by_id_users", type_="foreignkey")
        batch_op.drop_constraint("ck_crop_listings_moderation_status", type_="check")
        batch_op.drop_column("moderated_by_id")
        batch_op.drop_column("moderated_at")
        batch_op.drop_column("moderation_status")

    with op.batch_alter_table("admin_audit_logs") as batch_op:
        batch_op.drop_index("ix_admin_audit_logs_target")
        batch_op.drop_index("ix_admin_audit_logs_admin_created")
        batch_op.drop_index("ix_admin_audit_logs_created_at")
        batch_op.drop_constraint("ck_admin_audit_logs_outcome", type_="check")
        batch_op.drop_column("outcome")
        batch_op.drop_column("request_id")
