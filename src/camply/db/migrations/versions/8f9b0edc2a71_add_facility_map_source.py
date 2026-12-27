"""Retain provider-supplied campground map candidates.

Revision ID: 8f9b0edc2a71
Revises: 63cedbbf58cf
"""

import sqlalchemy as sa
from alembic import op

revision = "8f9b0edc2a71"
down_revision = "63cedbbf58cf"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add a nullable candidate for new and existing campgrounds."""
    op.add_column(
        "campgrounds", sa.Column("facility_map_url", sa.String(), nullable=True)
    )


def downgrade() -> None:
    """Discard retained candidates while preserving published details."""
    op.drop_column("campgrounds", "facility_map_url")
