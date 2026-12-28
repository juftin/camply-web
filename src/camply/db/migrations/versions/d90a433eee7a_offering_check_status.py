"""Persist check outcomes separately for offerings sharing a facility window."""

import sqlalchemy as sa
from alembic import op

revision = "d90a433eee7a"
down_revision = "b041c76d2fa8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Transfer known coverage without inferring checks for other zones."""
    op.create_table(
        "offering_checks",
        sa.Column(
            "target_id",
            sa.Uuid(),
            sa.ForeignKey("unique_targets.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "offering_id", sa.Uuid(), sa.ForeignKey("offerings.id"), primary_key=True
        ),
        sa.Column("last_checked_at", sa.DateTime(), nullable=True),
        sa.Column("failed", sa.Boolean(), nullable=False),
    )
    zones = (
        "json_array_elements_text(t.checked_permit_zones)"
        if op.get_bind().dialect.name == "postgresql"
        else "json_each(t.checked_permit_zones)"
    )
    op.execute(
        sa.text(
            "INSERT INTO offering_checks (target_id, offering_id, last_checked_at, failed) "
            "SELECT t.id, o.id, t.last_checked_at, t.attempt_error_category IS NOT NULL "
            "FROM unique_targets t JOIN offerings o ON o.provider_id = t.provider_id "
            "AND o.kind = t.kind AND o.facility_id = t.facility_id "
            "WHERE (t.last_checked_at IS NOT NULL OR t.attempt_error_category IS NOT NULL) "
            "AND (t.kind = 'scheduled_tour' OR EXISTS "
            f"(SELECT 1 FROM {zones} AS zone WHERE zone.value = o.native_id))"
        )
    )
    op.drop_column("unique_targets", "checked_permit_zones")


def downgrade() -> None:
    """Return permit watches to pending until the older poller checks them."""
    op.add_column("unique_targets", sa.Column("checked_permit_zones", sa.JSON()))
    op.drop_table("offering_checks")
