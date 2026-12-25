"""
'stage native push replacement'

Revision ID: fb4ce8d9ab7f
Revises: a8b9c0d1e2f3
Create Date: 2026-12-25 04:38:47.559219+00:00
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "fb4ce8d9ab7f"
down_revision: Union[str, Sequence[str], None] = "a8b9c0d1e2f3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Record the predecessor of a staged native push replacement."""
    op.add_column(
        "web_push_subscriptions",
        sa.Column("pending_replacement_of", sa.Uuid(), nullable=True),
    )


def downgrade() -> None:
    """Remove staged subscriptions before dropping their predecessor column."""
    subscriptions = sa.table(
        "web_push_subscriptions", sa.column("pending_replacement_of", sa.Uuid())
    )
    op.execute(
        subscriptions.delete().where(
            subscriptions.c.pending_replacement_of.is_not(None)
        )
    )
    op.drop_column("web_push_subscriptions", "pending_replacement_of")
