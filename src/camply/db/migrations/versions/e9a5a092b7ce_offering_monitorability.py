"""Separate public offering discovery from monitoring eligibility."""

import sqlalchemy as sa
from alembic import op

revision = "e9a5a092b7ce"
down_revision = "d90a433eee7a"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Keep the existing pilot watches eligible."""
    op.add_column(
        "offerings",
        sa.Column(
            "monitorable", sa.Boolean(), nullable=False, server_default=sa.true()
        ),
    )

    op.add_column(
        "offerings",
        sa.Column(
            "check_dates", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
    )


def downgrade() -> None:
    """Keep browse-only entries inactive under the older schema."""
    op.execute("UPDATE offerings SET active = false WHERE monitorable = false")
    op.drop_column("offerings", "check_dates")
    op.drop_column("offerings", "monitorable")
