"""Add nullable client_type column to web_push_subscriptions.

Revision ID: b4d8e2c6a910
Revises: a7c9e1f3b5d2
Create Date: 2026-12-23 21:45:00.000000+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b4d8e2c6a910"
down_revision: str | Sequence[str] | None = "a7c9e1f3b5d2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add nullable client_type column to distinguish mobile app, PWA, and browser enrollments."""
    with op.batch_alter_table("web_push_subscriptions") as batch_op:
        batch_op.add_column(
            sa.Column(
                "client_type",
                sa.String(length=16),
                nullable=True,
            )
        )


def downgrade() -> None:
    """Remove client_type column from web_push_subscriptions."""
    with op.batch_alter_table("web_push_subscriptions") as batch_op:
        batch_op.drop_column("client_type")
