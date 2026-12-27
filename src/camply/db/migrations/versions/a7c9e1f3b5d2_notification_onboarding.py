"""Add notification onboarding completion timestamp to users.

Revision ID: a7c9e1f3b5d2
Revises: 8f9b0edc2a71
Create Date: 2026-12-23 20:07:00.000000+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a7c9e1f3b5d2"
down_revision: str | Sequence[str] | None = "8f9b0edc2a71"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add nullable onboarding timestamp and backfill all existing user accounts."""
    with op.batch_alter_table("users") as batch_op:
        batch_op.add_column(
            sa.Column(
                "notification_onboarding_completed_at",
                sa.DateTime(timezone=True),
                nullable=True,
            )
        )
    op.execute(
        sa.text(
            "UPDATE users "
            "SET notification_onboarding_completed_at = CURRENT_TIMESTAMP "
            "WHERE notification_onboarding_completed_at IS NULL"
        )
    )


def downgrade() -> None:
    """Remove notification onboarding completion timestamp from users."""
    with op.batch_alter_table("users") as batch_op:
        batch_op.drop_column("notification_onboarding_completed_at")
