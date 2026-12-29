"""Provider-scoped discoverable permit zones and tours."""

import uuid

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    String,
    UniqueConstraint,
    false,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column

from camply.db.models.base import Base


class Offering(Base):
    """A stable catalog entry for non-camping inventory."""

    __tablename__ = "offerings"
    __table_args__ = (
        UniqueConstraint("provider_id", "kind", "facility_id", "native_id"),
        CheckConstraint(
            "kind IN ('wilderness_permit', 'scheduled_tour')", name="ck_offering_kind"
        ),
        CheckConstraint(
            "party_limit IS NULL OR party_limit > 0", name="ck_offering_party"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    provider_id: Mapped[int] = mapped_column(ForeignKey("providers.id"))
    kind: Mapped[str] = mapped_column(String(24))
    facility_id: Mapped[str] = mapped_column(String(128))
    native_id: Mapped[str] = mapped_column(String(128))
    name: Mapped[str] = mapped_column(String(255))
    facility_name: Mapped[str] = mapped_column(String(255))
    recreation_area_id: Mapped[str | None] = mapped_column(String(128))
    latitude: Mapped[float | None] = mapped_column()
    longitude: Mapped[float | None] = mapped_column()
    timezone: Mapped[str] = mapped_column(String(64))
    booking_url: Mapped[str] = mapped_column(String(2048))
    party_limit: Mapped[int | None] = mapped_column()
    reservable: Mapped[bool | None] = mapped_column()
    """Public booking status when the provider publishes it."""
    monitorable: Mapped[bool] = mapped_column(default=True, server_default=true())
    check_dates: Mapped[bool] = mapped_column(default=False, server_default=false())
    active: Mapped[bool] = mapped_column(default=True, server_default=true())
