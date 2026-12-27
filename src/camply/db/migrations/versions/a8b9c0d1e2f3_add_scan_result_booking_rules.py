"""Add nullable booking_rules JSON column to scan_results.

Revision ID: a8b9c0d1e2f3
Revises: f6b2c3d4e5a6
Create Date: 2026-12-25 06:45:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "a8b9c0d1e2f3"
down_revision: str | Sequence[str] | None = "f6b2c3d4e5a6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add nullable booking_rules JSON/JSONB column to scan_results."""
    json_null_type = postgresql.JSONB(
        astext_type=sa.Text(), none_as_null=True
    ).with_variant(sa.JSON(none_as_null=True), "sqlite")
    op.add_column(
        "scan_results",
        sa.Column("booking_rules", json_null_type, nullable=True),
    )


def downgrade() -> None:
    """Remove booking_rules column from scan_results."""
    op.drop_column("scan_results", "booking_rules")
