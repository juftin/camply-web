"""
Pushover notification provider implementation.
"""

from typing import Any, ClassVar

import httpx2
import jiter
import structlog
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from camply.notifications.base import BaseNotificationProvider, NotificationDTO

logger = structlog.getLogger(__name__)


class PushoverConfig(BaseSettings):
    """
    Pushover-specific configuration.
    """

    model_config: ClassVar[SettingsConfigDict] = SettingsConfigDict(
        env_prefix="PUSHOVER_",
        case_sensitive=False,
    )

    app_token: str = Field(default="", repr=False)
    api_url: str = "https://api.pushover.net/1/messages.json"


class PushoverProvider(BaseNotificationProvider):
    """
    Sends notifications via the Pushover API.

    Requires a Pushover user key and either a per-send application token
    or the configured PUSHOVER_APP_TOKEN.
    """

    config: ClassVar[PushoverConfig] = PushoverConfig()

    def __init__(self, client: httpx2.AsyncClient | None = None) -> None:
        self._client = client

    @property
    def provider_id(self) -> str:
        return "pushover"

    async def send_alert(
        self, user_config: dict[str, Any], payload: NotificationDTO
    ) -> None:
        """
        Send a push notification via Pushover.

        Args:
            user_config: Contains "user_key" and an optional "app_token" override.
            payload: The notification content.
        """
        await self._send_alert(user_config, payload, require_acceptance=False)

    async def send_accepted(
        self, user_key: str, payload: NotificationDTO, *, app_token: str | None = None
    ) -> bool:
        """Require explicit upstream acceptance before acknowledging durable delivery."""
        return await self._send_alert(
            {"user_key": user_key, "app_token": app_token},
            payload,
            require_acceptance=True,
        )

    async def _send_alert(
        self,
        user_config: dict[str, Any],
        payload: NotificationDTO,
        *,
        require_acceptance: bool,
    ) -> bool:
        """Share request construction while preserving legacy delivery behavior."""
        user_key = str(user_config.get("user_key", ""))
        if not user_key:
            logger.warning("No user_key in Pushover config, skipping")
            return False

        app_token = user_config.get("app_token")
        if app_token is None:
            app_token = self.config.app_token.strip()
        if not app_token:
            logger.error("Pushover application token missing, cannot send")
            return False

        message_data = {
            "token": app_token,
            "user": user_key,
            "title": payload.title,
            "message": payload.message,
            "priority": 1,  # High priority (bypasses quiet hours)
            "sound": "pushover",
        }

        if payload.booking_url:
            message_data["url"] = payload.booking_url
            message_data["url_title"] = payload.url_title

        if self._client is not None:
            response = await self._client.post(
                url=self.config.api_url, json=message_data, timeout=10.0
            )
            response.raise_for_status()
            if (
                require_acceptance
                and jiter.from_json(response.content).get("status") != 1
            ):
                return False
        else:
            async with httpx2.AsyncClient() as client:
                response = await client.post(
                    url=self.config.api_url, json=message_data, timeout=10.0
                )
                response.raise_for_status()
                if (
                    require_acceptance
                    and jiter.from_json(response.content).get("status") != 1
                ):
                    return False

        logger.info(
            "Pushover notification sent",
            title=payload.title,
        )
        return True
