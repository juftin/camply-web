"""Retain native push replacement links for stale device removal."""

import sqlalchemy as sa
from alembic import op

revision = "19c042a8ed73"
down_revision = "07657855c9ff"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add a successor link to retired native registrations."""
    op.add_column("web_push_subscriptions", sa.Column("replaced_by_id", sa.Uuid()))


def downgrade() -> None:
    """Drop retired registrations before removing their successor links."""
    op.execute("DELETE FROM web_push_subscriptions WHERE replaced_by_id IS NOT NULL")
    op.drop_column("web_push_subscriptions", "replaced_by_id")
