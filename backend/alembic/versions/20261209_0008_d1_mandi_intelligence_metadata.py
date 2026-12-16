"""Add Phase D1 mandi metadata, import provenance, and price alert scope columns

Revision ID: 20261209_0008
Revises: 20261204_0007
Create Date: 2026-12-09 15:35:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "20261209_0008"
down_revision: Union[str, None] = "20261204_0007"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("mandis") as batch_op:
        batch_op.alter_column(
            "latitude",
            existing_type=sa.Numeric(precision=9, scale=6),
            nullable=True,
        )
        batch_op.alter_column(
            "longitude",
            existing_type=sa.Numeric(precision=9, scale=6),
            nullable=True,
        )
        batch_op.create_index("ix_mandis_state_district", ["state", "district"], unique=False)

    with op.batch_alter_table("mandi_prices") as batch_op:
        batch_op.add_column(sa.Column("source_reference", sa.String(length=255), nullable=True))
        batch_op.add_column(sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("created_by_id", sa.Uuid(as_uuid=True), nullable=True))
        batch_op.create_foreign_key(
            "fk_mandi_prices_created_by_id_users",
            "users",
            ["created_by_id"],
            ["id"],
            ondelete="SET NULL",
        )

    with op.batch_alter_table("price_alerts") as batch_op:
        batch_op.add_column(sa.Column("variety", sa.String(length=100), nullable=True))
        batch_op.add_column(sa.Column("state", sa.String(length=80), nullable=True))
        batch_op.add_column(sa.Column("district", sa.String(length=80), nullable=True))
        batch_op.add_column(sa.Column("note", sa.String(length=300), nullable=True))
        batch_op.add_column(
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            )
        )
        batch_op.create_index(
            "ix_price_alerts_user_active", ["user_id", "is_active"], unique=False
        )


def downgrade() -> None:
    with op.batch_alter_table("price_alerts") as batch_op:
        batch_op.drop_index("ix_price_alerts_user_active")
        batch_op.drop_column("updated_at")
        batch_op.drop_column("note")
        batch_op.drop_column("district")
        batch_op.drop_column("state")
        batch_op.drop_column("variety")

    with op.batch_alter_table("mandi_prices") as batch_op:
        batch_op.drop_constraint("fk_mandi_prices_created_by_id_users", type_="foreignkey")
        batch_op.drop_column("created_by_id")
        batch_op.drop_column("fetched_at")
        batch_op.drop_column("source_reference")

    op.execute(sa.text("UPDATE mandis SET latitude = 0 WHERE latitude IS NULL"))
    op.execute(sa.text("UPDATE mandis SET longitude = 0 WHERE longitude IS NULL"))
    with op.batch_alter_table("mandis") as batch_op:
        batch_op.drop_index("ix_mandis_state_district")
        batch_op.alter_column(
            "longitude",
            existing_type=sa.Numeric(precision=9, scale=6),
            nullable=False,
        )
        batch_op.alter_column(
            "latitude",
            existing_type=sa.Numeric(precision=9, scale=6),
            nullable=False,
        )
