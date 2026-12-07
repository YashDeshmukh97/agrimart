"""Add archive_reason and archived_at metadata to crop_listings

Revision ID: 20261204_0003
Revises: 20261204_0002
Create Date: 2026-12-04 16:30:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "20261204_0003"
down_revision: Union[str, None] = "20261204_0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("crop_listings") as batch_op:
        batch_op.add_column(sa.Column("archive_reason", sa.String(length=40), nullable=True))
        batch_op.add_column(
            sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True)
        )
        batch_op.create_check_constraint(
            "ck_crop_listings_archive_reason",
            "archive_reason IS NULL OR archive_reason IN ('manual', 'historical_records', 'admin_moderation')",
        )

    # Backfill existing archived crop listings without losing transactional integrity
    op.execute(
        sa.text(
            """
            UPDATE crop_listings
            SET
                archive_reason = CASE
                    WHEN EXISTS (SELECT 1 FROM bids WHERE bids.listing_id = crop_listings.id)
                      OR EXISTS (SELECT 1 FROM orders WHERE orders.listing_id = crop_listings.id)
                      OR EXISTS (SELECT 1 FROM group_pool_members WHERE group_pool_members.crop_listing_id = crop_listings.id)
                    THEN 'historical_records'
                    ELSE 'manual'
                END,
                archived_at = COALESCE(archived_at, updated_at, created_at)
            WHERE status = 'archived' AND archive_reason IS NULL
            """
        )
    )


def downgrade() -> None:
    with op.batch_alter_table("crop_listings") as batch_op:
        batch_op.drop_constraint("ck_crop_listings_archive_reason", type_="check")
        batch_op.drop_column("archived_at")
        batch_op.drop_column("archive_reason")
