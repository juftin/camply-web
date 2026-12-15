"""Tombstones for recently deleted external identities to block stale token replay."""

import datetime

from sqlalchemy import DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from camply.db.models.base import Base


class DeletedIdentity(Base):
    """Non-PII hash of a deleted Auth0 subject retained until pre-deletion tokens expire."""

    __tablename__ = "deleted_identities"

    subject_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    """Lowercase SHA-256 hex digest of the deleted Auth0 subject identifier."""
    deleted_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    """UTC timestamp when the account was deleted."""
    expires_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    """UTC timestamp after which stale tokens have expired and the tombstone can be pruned."""
