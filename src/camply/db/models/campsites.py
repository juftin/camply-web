"""
Campsite Catalog Model
"""

import datetime
from functools import partial
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    false,
    func,
    true,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from camply.db.models.base import Base

if TYPE_CHECKING:
    from camply.db.models.campgrounds import Campground


class Campsite(Base):
    """Persisted bookable campsite record belonging to a campground."""

    __tablename__ = "campsites"

    provider_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    campground_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    campsite_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    name: Mapped[str] = mapped_column(String(255), default="", server_default="")
    """Provider-supplied display label for the campsite."""
    campsite_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    """Standardized site type (TENT, RV, CABIN, OTHER) when known."""
    capacity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    """Maximum occupancy when reported as a non-negative integer."""
    is_electric: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false()
    )
    """Whether the campsite includes electric hookups."""
    is_accessible: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false()
    )
    """Whether the campsite is marked accessible."""
    permitted_equipment: Mapped[list[str] | None] = mapped_column(
        JSONB().with_variant(JSON(), "sqlite"), nullable=True
    )
    """Normalized permitted equipment labels."""
    max_vehicle_length: Mapped[int | None] = mapped_column(Integer, nullable=True)
    """Maximum compatible vehicle/RV length in whole feet."""
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    """Soft-deactivation flag; False when omitted from a complete upstream list."""
    site_metadata: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB(none_as_null=True).with_variant(JSON(none_as_null=True), "sqlite"),
        nullable=True,
    )
    """Raw provider metadata payload for the campsite."""
    created_at: Mapped[datetime.datetime] = mapped_column(
        default=partial(datetime.datetime.now, tz=datetime.timezone.utc),
        server_default=func.CURRENT_TIMESTAMP(),
    )
    updated_at: Mapped[datetime.datetime] = mapped_column(
        default=partial(datetime.datetime.now, tz=datetime.timezone.utc),
        server_default=func.CURRENT_TIMESTAMP(),
        onupdate=func.CURRENT_TIMESTAMP(),
    )

    __table_args__ = (
        CheckConstraint(
            "max_vehicle_length IS NULL OR max_vehicle_length > 0",
            name="ck_campsite_max_vehicle_length",
        ),
        CheckConstraint(
            "capacity IS NULL OR capacity >= 0",
            name="ck_campsite_capacity",
        ),
        ForeignKeyConstraint(
            ["campground_id", "provider_id"],
            ["campgrounds.id", "campgrounds.provider_id"],
            ondelete="CASCADE",
        ),
        Index(
            "ix_campsites_campground_enabled",
            "provider_id",
            "campground_id",
            "enabled",
        ),
    )

    campground: Mapped["Campground"] = relationship(
        "Campground",
        foreign_keys=[campground_id, provider_id],
        viewonly=True,
    )
