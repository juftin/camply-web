"""
User Model
"""

import datetime
import uuid
from functools import partial
from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, Boolean, DateTime, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.engine.default import DefaultExecutionContext
from sqlalchemy.orm import Mapped, mapped_column, relationship

from camply.db.models.base import Base
from camply.db.notification_config import (
    NotificationProviderName,
    PushoverAppTokenSource,
    normalize_notification_providers,
)

if TYPE_CHECKING:
    from camply.db.models.admin_audit import AdminAuditEvent
    from camply.db.models.user_scans import UserScan
    from camply.db.models.user_session import UserSession
    from camply.db.models.web_push import WebPushSubscription


def default_ntfy_topic(context: DefaultExecutionContext) -> str:
    """Derive the topic for ORM bulk inserts from the generated account ID."""
    return f"camply-{str(context.get_current_parameters()['id'])[:7]}"


class User(Base):
    """
    User Model
    """

    __tablename__ = "users"

    def __init__(self, **kwargs: Any) -> None:
        """Initialize invitation and scanning flags before persistence."""
        if kwargs.get("id") is None:
            kwargs["id"] = uuid.uuid4()
        kwargs.setdefault("ntfy_topic", f"camply-{str(kwargs['id'])[:7]}")
        legacy_provider = kwargs.pop("notification_provider", None)
        if "notification_providers" in kwargs:
            kwargs["notification_providers"] = normalize_notification_providers(
                kwargs["notification_providers"]
            )
        elif legacy_provider is not None:
            kwargs["notification_providers"] = normalize_notification_providers(
                [legacy_provider]
            )
        elif (
            isinstance(kwargs.get("pushover_token"), str)
            and kwargs["pushover_token"].strip()
        ):
            kwargs["notification_providers"] = ["pushover"]
        else:
            kwargs["notification_providers"] = []
        kwargs.setdefault("pushover_app_token_source", "server")
        kwargs.setdefault("is_admin", False)
        kwargs.setdefault("scanning_enabled", True)
        kwargs.setdefault("is_invited", False)
        kwargs.setdefault("must_change_password", False)
        super().__init__(**kwargs)

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    auth0_id: Mapped[str | None] = mapped_column(String(255), unique=True, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    is_invited: Mapped[bool] = mapped_column(
        "is_early_access_user", Boolean, default=False
    )
    """Invitation eligibility, backed by the existing access column."""
    pushover_token: Mapped[str | None] = mapped_column(String(512))
    pushover_app_token: Mapped[str | None] = mapped_column(String(512))
    pushover_app_token_source: Mapped[PushoverAppTokenSource] = mapped_column(
        String(8), default="server", server_default="server", nullable=False
    )
    ntfy_topic: Mapped[str] = mapped_column(
        String(64),
        unique=True,
        index=True,
        default=default_ntfy_topic,
        server_default="",
    )
    notification_providers: Mapped[list[str]] = mapped_column(
        JSON, default=list, server_default="[]", nullable=False
    )
    """Enabled notification methods receiving campsite alerts simultaneously."""

    @property
    def notification_provider(self) -> NotificationProviderName:
        """Compatibility accessor returning the primary enabled provider."""
        enabled = normalize_notification_providers(self.notification_providers)
        return enabled[0] if enabled else "pushover"

    @notification_provider.setter
    def notification_provider(self, value: NotificationProviderName) -> None:
        """Compatibility setter replacing enabled methods with a single provider."""
        self.notification_providers = [
            str(item) for item in normalize_notification_providers([value])
        ]

    ntfy_server_url: Mapped[str | None] = mapped_column(String(2048))
    """Optional user-selected custom server; absent means deployment defaults."""
    ntfy_access_token: Mapped[str | None] = mapped_column(String(2048))
    notification_onboarding_completed_at: Mapped[datetime.datetime | None] = (
        mapped_column(DateTime(timezone=True), nullable=True)
    )
    """UTC timestamp when post-signup notification onboarding was completed or skipped."""
    is_admin: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=func.false()
    )
    scanning_enabled: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=func.true()
    )
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    must_change_password: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=func.false()
    )
    created_at: Mapped[datetime.datetime] = mapped_column(
        default=partial(datetime.datetime.now, tz=datetime.timezone.utc),
        server_default=func.CURRENT_TIMESTAMP(),
    )
    updated_at: Mapped[datetime.datetime] = mapped_column(
        default=partial(datetime.datetime.now, tz=datetime.timezone.utc),
        server_default=func.CURRENT_TIMESTAMP(),
        onupdate=func.CURRENT_TIMESTAMP(),
    )

    user_scans: Mapped[list["UserScan"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    audit_events: Mapped[list["AdminAuditEvent"]] = relationship(
        back_populates="actor",
        foreign_keys="AdminAuditEvent.actor_id",
        passive_deletes=True,
    )
    sessions: Mapped[list["UserSession"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    web_push_subscriptions: Mapped[list["WebPushSubscription"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
