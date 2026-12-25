"""
Scan Result Model
"""

import datetime
import uuid
from functools import partial
from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, CheckConstraint, ForeignKey, Integer, String, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from camply.db.models.base import Base

if TYPE_CHECKING:
    from camply.db.models.unique_targets import UniqueTarget


class ScanResult(Base):
    """
    Scan Result Model
    """

    __tablename__ = "scan_results"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    target_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("unique_targets.id")
    )
    campsite_id: Mapped[str] = mapped_column(String(128))
    campsite_name: Mapped[str] = mapped_column(
        String(255), default="", server_default=""
    )
    """Provider-supplied site label, refreshed with each availability check."""
    campsite_type: Mapped[str | None] = mapped_column(String(32))
    """Standardized site type; unknown for snapshots predating site details."""
    is_electric: Mapped[bool | None] = mapped_column()
    """Electric hookup availability, or unknown for legacy snapshots."""
    is_accessible: Mapped[bool | None] = mapped_column()
    """Provider-reported accessibility, or unknown for legacy snapshots."""
    permitted_equipment: Mapped[list[str] | None] = mapped_column(
        JSONB().with_variant(JSON(), "sqlite"), nullable=True
    )
    """Normalized permitted equipment labels, or unknown for legacy snapshots."""
    max_vehicle_length: Mapped[int | None] = mapped_column(Integer, nullable=True)
    """Maximum compatible RV/trailer length in whole feet when explicitly known."""
    booking_rules: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB(none_as_null=True).with_variant(JSON(none_as_null=True), "sqlite"),
        nullable=True,
    )
    """Normalized provider booking rules (minimum_stays, max_stay, residency_window)."""
    available_dates: Mapped[list[str]] = mapped_column(
        JSONB().with_variant(JSON(), "sqlite")
    )
    found_at: Mapped[datetime.datetime] = mapped_column(
        default=partial(datetime.datetime.now, tz=datetime.timezone.utc),
        server_default=func.CURRENT_TIMESTAMP(),
        index=True,
    )

    __table_args__ = (
        CheckConstraint(
            "max_vehicle_length IS NULL OR max_vehicle_length > 0",
            name="ck_scan_result_max_vehicle_length",
        ),
    )

    target: Mapped["UniqueTarget"] = relationship(
        "UniqueTarget",
        back_populates="scan_results",
    )
