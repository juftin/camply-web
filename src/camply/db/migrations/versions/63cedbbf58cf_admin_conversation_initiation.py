"""Record the administrator who started a conversation.

Revision ID: 63cedbbf58cf
Revises: 1ddb87f5175b
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import context, op

revision: str = "63cedbbf58cf"
down_revision: str | Sequence[str] | None = "1ddb87f5175b"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_FK_NAME = "fk_admin_messages_initiator_admin_id_users"
_INDEX_NAME = "ix_admin_messages_initiator_admin_id"


def upgrade() -> None:
    """Allow existing conversations to retain a null administrator initiator."""
    with op.batch_alter_table("admin_messages") as batch:
        batch.add_column(sa.Column("initiator_admin_id", sa.UUID(), nullable=True))
        batch.create_foreign_key(
            _FK_NAME, "users", ["initiator_admin_id"], ["id"], ondelete="CASCADE"
        )
        batch.create_index(_INDEX_NAME, ["initiator_admin_id"])


def downgrade() -> None:
    """Remove attribution only if all conversations can retain the original sender meaning."""
    if not context.is_offline_mode():
        has_admin_threads = op.get_bind().scalar(
            sa.text(
                "SELECT 1 FROM admin_messages "
                "WHERE initiator_admin_id IS NOT NULL LIMIT 1"
            )
        )
        if has_admin_threads:
            raise RuntimeError(
                "Administrator-started conversations must be removed before downgrade."
            )
    with op.batch_alter_table("admin_messages") as batch:
        batch.drop_index(_INDEX_NAME)
        batch.drop_constraint(_FK_NAME, type_="foreignkey")
        batch.drop_column("initiator_admin_id")
