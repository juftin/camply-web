"""Record expiry separately from explicit native Web Push removal."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d1a967f9320b"
down_revision: str | None = "c7e4f9a2d813"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add an optional expiry timestamp with existing registrations active."""
    op.add_column(
        "web_push_subscriptions",
        sa.Column("expired_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    """Remove expired subscriptions before restoring the prior schema."""
    op.execute("DELETE FROM web_push_subscriptions WHERE expired_at IS NOT NULL")
    op.drop_column("web_push_subscriptions", "expired_at")
