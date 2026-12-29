"""Index browse-only campgrounds and retain public offering booking status."""

import sqlalchemy as sa
from alembic import op

revision = "c893de718bc5"
down_revision = "e9a5a092b7ce"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Include public catalog entries without waiting for the next provider sync."""
    op.add_column("offerings", sa.Column("reservable", sa.Boolean(), nullable=True))
    op.execute(
        """
        UPDATE search
        SET reservable = (provider_id, recreation_area_id) IN (
            SELECT provider_id, recreation_area_id
            FROM campgrounds
            WHERE enabled IS TRUE AND reservable IS TRUE
              AND recreation_area_id IS NOT NULL
        )
        WHERE entity_type = 'RecreationArea' AND recreation_area_id IS NOT NULL
        """
    )
    # Legacy GoingToCamp rows do not distinguish day-use facilities from
    # non-reservable campgrounds. The next catalog sync classifies them.
    op.execute(
        """
        INSERT INTO search (
            id, entity_type, provider_id, provider_name, recreation_area_id,
            recreation_area_name, campground_id, campground_name, city, state,
            country, latitude, longitude, reservable, campsite_types,
            has_electric, has_water, has_sewer, pets_allowed, ada_accessible,
            max_rv_length
        )
        SELECT 'Campground/' || c.provider_id || '/' || COALESCE(a.id, '') || '/' || c.id,
            'Campground', c.provider_id, p.name, a.id, a.name, c.id, c.name,
            c.city, c.state, c.country, c.latitude, c.longitude, c.reservable,
            c.campsite_types, c.has_electric, c.has_water, c.has_sewer,
            c.pets_allowed, c.ada_accessible, c.max_rv_length
        FROM campgrounds AS c
        JOIN providers AS p ON p.id = c.provider_id
        LEFT JOIN recreation_areas AS a
            ON a.id = c.recreation_area_id AND a.provider_id = c.provider_id
        WHERE c.enabled IS TRUE AND c.reservable IS FALSE AND p.enabled IS TRUE
          AND c.provider_id NOT IN (12, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26)
        ON CONFLICT (id) DO NOTHING
        """
    )


def downgrade() -> None:
    """Restore the previous campground search index rules."""
    op.drop_column("offerings", "reservable")
    op.execute(
        "DELETE FROM search WHERE entity_type = 'Campground' AND reservable IS FALSE"
    )
    op.execute(
        """
        UPDATE search
        SET reservable = (
            SELECT a.reservable FROM recreation_areas AS a
            WHERE a.id = search.recreation_area_id AND a.provider_id = search.provider_id
        )
        WHERE entity_type = 'RecreationArea' AND (provider_id, recreation_area_id) IN (
            SELECT provider_id, id FROM recreation_areas
        )
        """
    )
