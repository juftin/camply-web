"""Add mobile_devices table for native APNs and FCM push registrations.

Revision ID: c7e4a9b2f108
Revises: a1c3e5f7b9d2
Create Date: 2026-12-01 23:14:00.000000+00:00
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c7e4a9b2f108"
down_revision: Union[str, Sequence[str], None] = "a1c3e5f7b9d2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema: add ``mobile_devices`` table for push token storage."""
    op.create_table(
        "mobile_devices",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("platform", sa.String(length=16), nullable=False),
        sa.Column("push_token", sa.String(length=512), nullable=False),
        sa.Column("device_name", sa.String(length=128), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.CURRENT_TIMESTAMP(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.CURRENT_TIMESTAMP(),
            nullable=False,
        ),
        sa.Column(
            "last_seen_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.CURRENT_TIMESTAMP(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "platform IN ('ios', 'android')",
            name="ck_mobile_devices_platform",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("push_token"),
    )
    op.create_index(
        op.f("ix_mobile_devices_user_id"),
        "mobile_devices",
        ["user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_mobile_devices_push_token"),
        "mobile_devices",
        ["push_token"],
        unique=True,
    )


def downgrade() -> None:
    """Downgrade schema: drop ``mobile_devices`` table and its indexes."""
    op.drop_index(op.f("ix_mobile_devices_push_token"), table_name="mobile_devices")
    op.drop_index(op.f("ix_mobile_devices_user_id"), table_name="mobile_devices")
    op.drop_table("mobile_devices")
