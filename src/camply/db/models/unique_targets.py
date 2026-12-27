"""
Unique Target Model
"""

import datetime
import hashlib
import json
import uuid
from functools import partial
from typing import TYPE_CHECKING

from sqlalchemy import (
    JSON,
    CheckConstraint,
    Date,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    String,
    event,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from camply.db.models.base import Base

if TYPE_CHECKING:
    from camply.db.models.campgrounds import Campground
    from camply.db.models.providers import Provider
    from camply.db.models.scan_results import ScanResult
    from camply.db.models.user_scans import UserScan


class UniqueTarget(Base):
    """
    Unique Target Model
    """

    __tablename__ = "unique_targets"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    provider_id: Mapped[int] = mapped_column(Integer, ForeignKey("providers.id"))
    campground_id: Mapped[str | None] = mapped_column(String(128))
    kind: Mapped[str] = mapped_column(
        String(24), default="campground", server_default="campground"
    )
    facility_id: Mapped[str | None] = mapped_column(String(128))
    start_date: Mapped[datetime.date] = mapped_column(Date)
    end_date: Mapped[datetime.date] = mapped_column(Date)
    hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    last_checked_at: Mapped[datetime.datetime | None] = mapped_column()
    checked_permit_zones: Mapped[list[str] | None] = mapped_column(JSON)
    """Division IDs covered by the latest successful permit snapshot."""
    attempt_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    """Latest shared provider attempt, independent of the successful snapshot."""
    attempt_started_at: Mapped[datetime.datetime | None] = mapped_column()
    attempt_finished_at: Mapped[datetime.datetime | None] = mapped_column()
    attempt_error_category: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime.datetime] = mapped_column(
        default=partial(datetime.datetime.now, tz=datetime.timezone.utc),
        server_default=func.CURRENT_TIMESTAMP(),
    )

    __table_args__ = (
        CheckConstraint(
            "(kind = 'campground' AND campground_id IS NOT NULL AND facility_id IS NULL) "
            "OR (kind IN ('wilderness_permit', 'scheduled_tour') AND campground_id IS NULL "
            "AND facility_id IS NOT NULL AND end_date >= start_date)",
            name="ck_unique_target_kind",
        ),
        ForeignKeyConstraint(
            ["campground_id", "provider_id"],
            ["campgrounds.id", "campgrounds.provider_id"],
        ),
    )

    provider: Mapped["Provider"] = relationship(
        "Provider",
        foreign_keys=[provider_id],
    )
    campground: Mapped["Campground | None"] = relationship(
        "Campground",
        foreign_keys=[campground_id, provider_id],
        overlaps="provider",
    )
    user_scans: Mapped[list["UserScan"]] = relationship(
        back_populates="target",
    )
    scan_results: Mapped[list["ScanResult"]] = relationship(
        back_populates="target",
    )

    @staticmethod
    def calculate_hash(
        provider_id: int,
        campground_id: str,
        start_date: datetime.date,
        end_date: datetime.date,
    ) -> str:
        """
        Calculate hash for de-duplication
        """
        hash_input = f"{provider_id}:{campground_id}:{start_date.isoformat()}:{end_date.isoformat()}"
        return hashlib.sha256(hash_input.encode()).hexdigest()

    @staticmethod
    def offering_hash(
        kind: str,
        provider_id: int,
        facility_id: str,
        start_date: datetime.date,
        end_date: datetime.date,
    ) -> str:
        """Keep facility-window identities distinct from campground targets."""
        value = [
            kind,
            provider_id,
            facility_id,
            start_date.isoformat(),
            end_date.isoformat(),
        ]
        return hashlib.sha256(json.dumps(value).encode()).hexdigest()


@event.listens_for(UniqueTarget, "before_insert")
def receive_before_insert(mapper, connection, target: UniqueTarget):
    """
    Automatically calculate hash before insert
    """
    if target.hash:
        return
    if target.facility_id is not None:
        target.hash = UniqueTarget.offering_hash(
            target.kind,
            target.provider_id,
            target.facility_id,
            target.start_date,
            target.end_date,
        )
    elif target.campground_id is not None:
        target.hash = UniqueTarget.calculate_hash(
            target.provider_id, target.campground_id, target.start_date, target.end_date
        )
