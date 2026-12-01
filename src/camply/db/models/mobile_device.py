"""Mobile push device registration model."""

import datetime
import uuid
from functools import partial
from typing import TYPE_CHECKING, Literal

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from camply.db.models.base import Base

if TYPE_CHECKING:
    from camply.db.models.users import User

MobilePlatform = Literal["ios", "android"]
# Supported native mobile push notification platforms.


class MobileDevice(Base):
    """Registered iOS (APNs) or Android (FCM) device token belonging to a user."""

    __tablename__ = "mobile_devices"
    __table_args__ = (
        CheckConstraint(
            "platform IN ('ios', 'android')",
            name="ck_mobile_devices_platform",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    """Stable identifier for this registered mobile device."""
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    """Owner of this device registration."""
    platform: Mapped[MobilePlatform] = mapped_column(String(16), nullable=False)
    """Native push transport platform (``ios`` or ``android``)."""
    push_token: Mapped[str] = mapped_column(
        String(512), unique=True, index=True, nullable=False
    )
    """Raw APNs device token or FCM registration token; never serialized in responses."""
    device_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    """Optional human-readable label displayed in Profile settings."""
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True),
        default=partial(datetime.datetime.now, tz=datetime.timezone.utc),
        server_default=func.CURRENT_TIMESTAMP(),
        nullable=False,
    )
    """UTC timestamp when the device token was first registered."""
    updated_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True),
        default=partial(datetime.datetime.now, tz=datetime.timezone.utc),
        server_default=func.CURRENT_TIMESTAMP(),
        onupdate=func.CURRENT_TIMESTAMP(),
        nullable=False,
    )
    """UTC timestamp when this device registration was last updated."""
    last_seen_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True),
        default=partial(datetime.datetime.now, tz=datetime.timezone.utc),
        server_default=func.CURRENT_TIMESTAMP(),
        nullable=False,
    )
    """UTC timestamp when the mobile app last confirmed or refreshed this token."""

    user: Mapped["User"] = relationship(
        "User",
        back_populates="mobile_devices",
    )
