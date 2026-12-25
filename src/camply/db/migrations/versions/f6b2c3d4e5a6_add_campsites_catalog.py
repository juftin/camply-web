"""Add campsites catalog table and campground ingestion timestamps.

Revision ID: f6b2c3d4e5a6
Revises: e5a1c2d3f4b5
Create Date: 2026-12-24 21:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "f6b2c3d4e5a6"
down_revision: str | Sequence[str] | None = "e5a1c2d3f4b5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create the campsites table and add campground catalog tracking columns."""
    json_type = postgresql.JSONB(astext_type=sa.Text()).with_variant(
        sa.JSON(), "sqlite"
    )
    json_null_type = postgresql.JSONB(
        astext_type=sa.Text(), none_as_null=True
    ).with_variant(sa.JSON(none_as_null=True), "sqlite")

    op.create_table(
        "campsites",
        sa.Column("provider_id", sa.Integer(), nullable=False),
        sa.Column("campground_id", sa.String(length=128), nullable=False),
        sa.Column("campsite_id", sa.String(length=128), nullable=False),
        sa.Column(
            "name",
            sa.String(length=255),
            server_default="",
            nullable=False,
        ),
        sa.Column("campsite_type", sa.String(length=32), nullable=True),
        sa.Column("capacity", sa.Integer(), nullable=True),
        sa.Column(
            "is_electric",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
        sa.Column(
            "is_accessible",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
        sa.Column("permitted_equipment", json_type, nullable=True),
        sa.Column("max_vehicle_length", sa.Integer(), nullable=True),
        sa.Column(
            "enabled",
            sa.Boolean(),
            server_default=sa.true(),
            nullable=False,
        ),
        sa.Column("site_metadata", json_null_type, nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.func.CURRENT_TIMESTAMP(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(),
            server_default=sa.func.CURRENT_TIMESTAMP(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "max_vehicle_length IS NULL OR max_vehicle_length > 0",
            name="ck_campsite_max_vehicle_length",
        ),
        sa.CheckConstraint(
            "capacity IS NULL OR capacity >= 0",
            name="ck_campsite_capacity",
        ),
        sa.ForeignKeyConstraint(
            ["campground_id", "provider_id"],
            ["campgrounds.id", "campgrounds.provider_id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("provider_id", "campground_id", "campsite_id"),
    )
    op.create_index(
        "ix_campsites_campground_enabled",
        "campsites",
        ["provider_id", "campground_id", "enabled"],
    )

    with op.batch_alter_table("campgrounds") as batch_op:
        batch_op.add_column(
            sa.Column("campsites_attempted_at", sa.DateTime(), nullable=True)
        )
        batch_op.add_column(
            sa.Column("campsites_synced_at", sa.DateTime(), nullable=True)
        )
        batch_op.create_index(
            "ix_campgrounds_campsites_due",
            ["provider_id", "enabled", "reservable", "campsites_attempted_at"],
        )


def downgrade() -> None:
    """Drop campground catalog tracking columns and the campsites table."""
    with op.batch_alter_table("campgrounds") as batch_op:
        batch_op.drop_index("ix_campgrounds_campsites_due")
        batch_op.drop_column("campsites_synced_at")
        batch_op.drop_column("campsites_attempted_at")

    op.drop_index("ix_campsites_campground_enabled", table_name="campsites")
    op.drop_table("campsites")
