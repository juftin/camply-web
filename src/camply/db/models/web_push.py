"""
Web Push VAPID keypair and per-user subscription models.
"""

import datetime
import uuid
from functools import partial
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from camply.db.models.base import Base

if TYPE_CHECKING:
    from camply.db.models.users import User


class WebPushVapidKey(Base):
    """Singleton auto-generated VAPID ECDSA P-256 keypair persisted in the database."""

    __tablename__ = "web_push_vapid_keys"
    __table_args__ = (
        CheckConstraint("id = 1", name="ck_web_push_vapid_keys_singleton"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    """Singleton row identifier (always 1)."""
    public_key: Mapped[str] = mapped_column(String(255), nullable=False)
    """Unpadded base64url-encoded 65-byte uncompressed P-256 public key."""
    private_key: Mapped[str] = mapped_column(String(255), nullable=False)
    """Unpadded base64url-encoded 32-byte raw P-256 private scalar."""
    subject: Mapped[str] = mapped_column(String(255), nullable=False)
    """RFC 8292 VAPID subject URI (``mailto:`` or ``https:``)."""
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True),
        default=partial(datetime.datetime.now, tz=datetime.timezone.utc),
        server_default=func.CURRENT_TIMESTAMP(),
        nullable=False,
    )
    """UTC timestamp when the keypair was generated."""
    updated_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True),
        default=partial(datetime.datetime.now, tz=datetime.timezone.utc),
        server_default=func.CURRENT_TIMESTAMP(),
        onupdate=func.CURRENT_TIMESTAMP(),
        nullable=False,
    )
    """UTC timestamp when the keypair record was last updated."""


class WebPushSubscription(Base):
    """Per-user browser, installed PWA, or native push subscription."""

    __tablename__ = "web_push_subscriptions"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    """Unique subscription record identifier."""
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    """Owner of this push subscription."""
    endpoint: Mapped[str] = mapped_column(
        String(2048), unique=True, index=True, nullable=False
    )
    """Unique HTTPS push service endpoint URL."""
    p256dh: Mapped[str] = mapped_column(String(255), nullable=False)
    """Base64url-encoded client ECDH P-256 public key."""
    auth: Mapped[str] = mapped_column(String(255), nullable=False)
    """Base64url-encoded 16-byte Web Push authentication secret."""
    device_label: Mapped[str | None] = mapped_column(String(120), nullable=True)
    """Human-readable browser or device label."""
    client_type: Mapped[str | None] = mapped_column(String(16), nullable=True)
    """Enrolled client runtime (``mobile_app``, ``pwa``, or ``browser``)."""
    user_agent: Mapped[str | None] = mapped_column(String(512), nullable=True)
    """Truncated User-Agent recorded when the subscription was registered."""
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True),
        default=partial(datetime.datetime.now, tz=datetime.timezone.utc),
        server_default=func.CURRENT_TIMESTAMP(),
        nullable=False,
    )
    """UTC timestamp when this subscription was first registered."""
    updated_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True),
        default=partial(datetime.datetime.now, tz=datetime.timezone.utc),
        server_default=func.CURRENT_TIMESTAMP(),
        onupdate=func.CURRENT_TIMESTAMP(),
        nullable=False,
    )
    """UTC timestamp when this subscription was last updated or re-registered."""
    last_used_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    """UTC timestamp of the most recent accepted push delivery to this endpoint."""

    expired_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    """Time the native endpoint stopped accepting deliveries."""

    expiry_reminder_attempted_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    """Time the one-time native registration expiry warning was claimed."""

    pending_replacement_of: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    """Prior subscription for a staged, inactive native replacement."""

    replaced_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    """Successor of a retired registration, retained for removal from stale settings."""

    user: Mapped["User"] = relationship(
        "User",
        back_populates="web_push_subscriptions",
    )
