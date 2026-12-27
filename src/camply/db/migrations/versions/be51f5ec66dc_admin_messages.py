"""Add private messages from users to instance administrators.

Revision ID: be51f5ec66dc
Revises: e4f8a9c1b2d3
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "be51f5ec66dc"
down_revision: str | Sequence[str] | None = "e4f8a9c1b2d3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create message storage with cascading sender deletion."""
    op.create_table(
        "admin_messages",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column(
            "sender_id",
            sa.UUID(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("subject", sa.String(120), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.CURRENT_TIMESTAMP(),
            nullable=False,
        ),
    )
    op.create_index("ix_admin_messages_sender_id", "admin_messages", ["sender_id"])
    op.create_index("ix_admin_messages_created_at", "admin_messages", ["created_at"])


def downgrade() -> None:
    """Drop message storage."""
    op.drop_table("admin_messages")
