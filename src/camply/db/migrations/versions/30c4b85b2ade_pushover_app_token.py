"""Store personal Pushover application tokens and the selected source."""

import sqlalchemy as sa
from alembic import op

revision = "30c4b85b2ade"
down_revision = "19c042a8ed73"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Keep existing accounts on the server token."""
    op.add_column("users", sa.Column("pushover_app_token", sa.String(512)))
    op.add_column(
        "users",
        sa.Column(
            "pushover_app_token_source",
            sa.String(8),
            server_default="server",
            nullable=False,
        ),
    )


def downgrade() -> None:
    """Remove application token preferences."""
    op.drop_column("users", "pushover_app_token_source")
    op.drop_column("users", "pushover_app_token")
