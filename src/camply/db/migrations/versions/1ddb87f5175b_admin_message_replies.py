"""Add replies to existing user-to-admin messages.

Revision ID: 1ddb87f5175b
Revises: be51f5ec66dc
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "1ddb87f5175b"
down_revision: str | Sequence[str] | None = "be51f5ec66dc"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add conversation replies without changing existing messages."""
    op.create_table(
        "admin_message_replies",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column(
            "message_id",
            sa.UUID(),
            sa.ForeignKey("admin_messages.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "author_id",
            sa.UUID(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("author_is_admin", sa.Boolean(), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.CURRENT_TIMESTAMP(),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_admin_message_replies_message_created",
        "admin_message_replies",
        ["message_id", "created_at"],
    )
    op.create_index(
        "ix_admin_message_replies_author_id", "admin_message_replies", ["author_id"]
    )


def downgrade() -> None:
    """Remove replies while retaining the original messages."""
    op.drop_table("admin_message_replies")
