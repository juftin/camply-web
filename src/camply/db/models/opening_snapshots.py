"""Last successful availability for a shared facility window."""

import datetime
import uuid

from sqlalchemy import CheckConstraint, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from camply.db.models.base import Base


class OpeningSnapshot(Base):
    """One normalized opening within a published target snapshot."""

    __tablename__ = "opening_snapshots"
    __table_args__ = (
        CheckConstraint("remaining >= 0", name="ck_opening_snapshot_remaining"),
        CheckConstraint(
            "unit IN ('people', 'tickets')", name="ck_opening_snapshot_unit"
        ),
    )

    target_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("unique_targets.id", ondelete="CASCADE"), primary_key=True
    )
    offering_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("offerings.id"), primary_key=True
    )
    native_key: Mapped[str] = mapped_column(String(128), primary_key=True)
    local_date: Mapped[datetime.date] = mapped_column()
    remaining: Mapped[int] = mapped_column()
    unit: Mapped[str] = mapped_column(String(16))
    starts_at: Mapped[str | None] = mapped_column(String(48))
    closes_at: Mapped[str | None] = mapped_column(String(48))
    observed_at: Mapped[datetime.datetime] = mapped_column()


class OfferingCheck(Base):
    """Latest check outcome and successful observation for one offering window."""

    __tablename__ = "offering_checks"

    target_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("unique_targets.id", ondelete="CASCADE"), primary_key=True
    )
    offering_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("offerings.id"), primary_key=True
    )
    last_checked_at: Mapped[datetime.datetime | None] = mapped_column()
    failed: Mapped[bool] = mapped_column()
