"""Add storage for Recreation.gov permit and tour watches."""

import sqlalchemy as sa
from alembic import op

revision = "a1374525d3cf"
down_revision = "ac54d97f5b21"
branch_labels = None
depends_on = None

_LEGACY_DESTINATION = (
    "(destination_type = 'campground' AND campground_id IS NOT NULL AND target_id IS NOT NULL "
    "AND recreation_area_id IS NULL AND coverage_mode IS NULL) OR "
    "(destination_type = 'recreation_area' AND recreation_area_id IS NOT NULL AND campground_id "
    "IS NULL AND target_id IS NULL AND coverage_mode IN ('all', 'selected'))"
)


def upgrade() -> None:
    """Keep existing campground identities while adding typed offering storage."""
    op.create_table(
        "offerings",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "provider_id", sa.Integer(), sa.ForeignKey("providers.id"), nullable=False
        ),
        sa.Column("kind", sa.String(24), nullable=False),
        sa.Column("facility_id", sa.String(128), nullable=False),
        sa.Column("native_id", sa.String(128), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("facility_name", sa.String(255), nullable=False),
        sa.Column("timezone", sa.String(64), nullable=False),
        sa.Column("booking_url", sa.String(2048), nullable=False),
        sa.Column("party_limit", sa.Integer()),
        sa.Column("active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.UniqueConstraint("provider_id", "kind", "facility_id", "native_id"),
        sa.CheckConstraint(
            "kind IN ('wilderness_permit', 'scheduled_tour')", name="ck_offering_kind"
        ),
        sa.CheckConstraint(
            "party_limit IS NULL OR party_limit > 0", name="ck_offering_party"
        ),
    )
    with op.batch_alter_table("unique_targets") as batch:
        batch.add_column(
            sa.Column(
                "kind", sa.String(24), nullable=False, server_default="campground"
            )
        )
        batch.add_column(sa.Column("facility_id", sa.String(128)))
        batch.alter_column("campground_id", existing_type=sa.String(128), nullable=True)
        batch.create_check_constraint(
            "ck_unique_target_kind",
            "(kind = 'campground' AND campground_id IS NOT NULL AND facility_id IS NULL) "
            "OR (kind IN ('wilderness_permit', 'scheduled_tour') AND campground_id IS NULL "
            "AND facility_id IS NOT NULL AND end_date >= start_date)",
        )
    with op.batch_alter_table("user_scans") as batch:
        batch.add_column(sa.Column("offering_id", sa.Uuid()))
        batch.add_column(sa.Column("party_size", sa.Integer()))
        batch.add_column(sa.Column("observed_definition_revision", sa.Integer()))
        batch.add_column(sa.Column("last_matching_openings", sa.JSON()))
        batch.create_foreign_key(
            "fk_user_scan_offering", "offerings", ["offering_id"], ["id"]
        )
        batch.drop_constraint("ck_scan_dates", type_="check")
        batch.drop_constraint("ck_scan_destination", type_="check")
        batch.create_check_constraint(
            "ck_scan_dates",
            "end_date > start_date OR (offering_id IS NOT NULL AND end_date = start_date)",
        )
        batch.create_check_constraint(
            "ck_scan_destination",
            _LEGACY_DESTINATION + " OR "
            "(destination_type IN ('wilderness_permit', 'scheduled_tour') AND "
            "offering_id IS NOT NULL AND target_id IS NOT NULL AND campground_id IS NULL "
            "AND recreation_area_id IS NULL AND coverage_mode IS NULL)",
        )
        batch.create_check_constraint(
            "ck_scan_offering_party",
            "(offering_id IS NULL AND party_size IS NULL) OR "
            "(offering_id IS NOT NULL AND party_size IS NOT NULL AND party_size > 0 "
            "AND destination_type IN ('wilderness_permit', 'scheduled_tour'))",
        )
    op.create_table(
        "opening_snapshots",
        sa.Column(
            "target_id",
            sa.Uuid(),
            sa.ForeignKey("unique_targets.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "offering_id", sa.Uuid(), sa.ForeignKey("offerings.id"), primary_key=True
        ),
        sa.Column("native_key", sa.String(128), primary_key=True),
        sa.Column("local_date", sa.Date(), nullable=False),
        sa.Column("remaining", sa.Integer(), nullable=False),
        sa.Column("unit", sa.String(16), nullable=False),
        sa.Column("starts_at", sa.String(48)),
        sa.Column("closes_at", sa.String(48)),
        sa.Column("observed_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("remaining >= 0", name="ck_opening_snapshot_remaining"),
        sa.CheckConstraint(
            "unit IN ('people', 'tickets')", name="ck_opening_snapshot_unit"
        ),
    )


def downgrade() -> None:
    """Require removal of pilot watches and targets before removing pilot storage."""
    bind = op.get_bind()
    if bind.execute(
        sa.text("SELECT 1 FROM unique_targets WHERE kind != 'campground' LIMIT 1")
    ).first():
        raise RuntimeError("Remove permit and tour targets before downgrading")
    op.drop_table("opening_snapshots")
    with op.batch_alter_table("user_scans") as batch:
        batch.drop_constraint("ck_scan_offering_party", type_="check")
        batch.drop_constraint("ck_scan_dates", type_="check")
        batch.drop_constraint("ck_scan_destination", type_="check")
        batch.drop_constraint("fk_user_scan_offering", type_="foreignkey")
        batch.create_check_constraint("ck_scan_dates", "end_date > start_date")
        batch.create_check_constraint("ck_scan_destination", _LEGACY_DESTINATION)
        batch.drop_column("last_matching_openings")
        batch.drop_column("observed_definition_revision")
        batch.drop_column("party_size")
        batch.drop_column("offering_id")
    with op.batch_alter_table("unique_targets") as batch:
        batch.drop_constraint("ck_unique_target_kind", type_="check")
        batch.alter_column(
            "campground_id", existing_type=sa.String(128), nullable=False
        )
        batch.drop_column("facility_id")
        batch.drop_column("kind")
    op.drop_table("offerings")
