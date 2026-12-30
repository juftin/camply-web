"""Track one-time native push expiry reminders."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "07657855c9ff"
down_revision: str | Sequence[str] | None = "f4b71a90e2c6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Record reminder attempts without changing existing subscriptions."""
    op.add_column(
        "web_push_subscriptions",
        sa.Column(
            "expiry_reminder_attempted_at", sa.DateTime(timezone=True), nullable=True
        ),
    )


def downgrade() -> None:
    """Drop the reminder attempt timestamp."""
    op.drop_column("web_push_subscriptions", "expiry_reminder_attempted_at")
