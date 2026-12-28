"""Record which permit divisions a successful shared snapshot covers."""

import sqlalchemy as sa
from alembic import op

revision = "b041c76d2fa8"
down_revision = "a1374525d3cf"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add coverage without inferring completeness from existing openings."""
    op.add_column("unique_targets", sa.Column("checked_permit_zones", sa.JSON()))


def downgrade() -> None:
    """Remove the successful snapshot's permit coverage."""
    op.drop_column("unique_targets", "checked_permit_zones")
