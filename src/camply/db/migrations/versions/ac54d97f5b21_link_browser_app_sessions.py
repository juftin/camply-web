"""Link app sessions to their approving browser session."""

import sqlalchemy as sa
from alembic import op

revision = "ac54d97f5b21"
down_revision = "fb4ce8d9ab7f"


def upgrade() -> None:
    """Add an optional browser link without changing existing sessions."""
    op.add_column(
        "user_sessions", sa.Column("browser_session_id", sa.UUID(), nullable=True)
    )
    op.create_index(
        "ix_user_sessions_browser_session_id", "user_sessions", ["browser_session_id"]
    )


def downgrade() -> None:
    """Remove browser links and preserve the underlying sessions."""
    op.drop_index("ix_user_sessions_browser_session_id", table_name="user_sessions")
    op.drop_column("user_sessions", "browser_session_id")
