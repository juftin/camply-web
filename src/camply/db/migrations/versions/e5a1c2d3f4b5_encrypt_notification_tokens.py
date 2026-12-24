"""Widen user notification token columns for Fernet ciphertext.

Revision ID: e5a1c2d3f4b5
Revises: d4f8b2a1c903
Create Date: 2026-12-24 16:20:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e5a1c2d3f4b5"
down_revision: str | Sequence[str] | None = "d4f8b2a1c903"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Widen notification token columns so encrypted tokens fit at rest."""
    with op.batch_alter_table("users") as batch_op:
        batch_op.alter_column(
            "pushover_token",
            existing_type=sa.String(length=255),
            type_=sa.String(length=512),
            existing_nullable=True,
        )
        batch_op.alter_column(
            "ntfy_access_token",
            existing_type=sa.String(length=1024),
            type_=sa.String(length=2048),
            existing_nullable=True,
        )


def downgrade() -> None:
    """Restore original notification token column widths."""
    with op.batch_alter_table("users") as batch_op:
        batch_op.alter_column(
            "ntfy_access_token",
            existing_type=sa.String(length=2048),
            type_=sa.String(length=1024),
            existing_nullable=True,
        )
        batch_op.alter_column(
            "pushover_token",
            existing_type=sa.String(length=512),
            type_=sa.String(length=255),
            existing_nullable=True,
        )
