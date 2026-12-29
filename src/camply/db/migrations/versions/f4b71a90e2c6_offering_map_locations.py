"""Persist provider locations and recreation area links for offering discovery."""

import sqlalchemy as sa
from alembic import op

revision = "f4b71a90e2c6"
down_revision = "c893de718bc5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Allow the next catalog refresh to add locations to existing offerings."""
    op.add_column("offerings", sa.Column("recreation_area_id", sa.String(128)))
    op.add_column("offerings", sa.Column("latitude", sa.Float()))
    op.add_column("offerings", sa.Column("longitude", sa.Float()))


def downgrade() -> None:
    """Remove discovery locations while retaining offering identities."""
    op.drop_column("offerings", "longitude")
    op.drop_column("offerings", "latitude")
    op.drop_column("offerings", "recreation_area_id")
