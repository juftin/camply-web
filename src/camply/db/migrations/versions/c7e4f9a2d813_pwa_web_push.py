"""
Add PWA Web Push VAPID keys and subscription tables.

Revision ID: c7e4f9a2d813
Revises: a1c3e5f7b9d2
Create Date: 2026-12-02 02:45:00.000000+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c7e4f9a2d813"
down_revision: str | Sequence[str] | None = "a1c3e5f7b9d2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create ``web_push_vapid_keys`` and ``web_push_subscriptions`` tables."""
    op.create_table(
        "web_push_vapid_keys",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("public_key", sa.String(length=255), nullable=False),
        sa.Column("private_key", sa.String(length=255), nullable=False),
        sa.Column("subject", sa.String(length=255), nullable=False),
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
        sa.CheckConstraint("id = 1", name="ck_web_push_vapid_keys_singleton"),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "web_push_subscriptions",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("endpoint", sa.String(length=2048), nullable=False),
        sa.Column("p256dh", sa.String(length=255), nullable=False),
        sa.Column("auth", sa.String(length=255), nullable=False),
        sa.Column("device_label", sa.String(length=120), nullable=True),
        sa.Column("user_agent", sa.String(length=512), nullable=True),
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
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_web_push_subscriptions_user_id"),
        "web_push_subscriptions",
        ["user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_web_push_subscriptions_endpoint"),
        "web_push_subscriptions",
        ["endpoint"],
        unique=True,
    )


def downgrade() -> None:
    """Drop Web Push tables and revert ``web_push`` user/outbox records."""
    op.execute(sa.text("DELETE FROM notification_outbox WHERE channel = 'web_push'"))
    op.execute(
        sa.text(
            "UPDATE users SET notification_provider = 'pushover' "
            "WHERE notification_provider = 'web_push'"
        )
    )
    op.drop_index(
        op.f("ix_web_push_subscriptions_endpoint"),
        table_name="web_push_subscriptions",
    )
    op.drop_index(
        op.f("ix_web_push_subscriptions_user_id"),
        table_name="web_push_subscriptions",
    )
    op.drop_table("web_push_subscriptions")
    op.drop_table("web_push_vapid_keys")
