"""Private publishing defaults and public subscription defaults resolve separately."""

import pytest
from pydantic import ValidationError

from camply.db.notification_config import (
    ApnsConfig,
    FcmConfig,
    GorushConfig,
    MobilePushConfig,
    NtfyConfig,
)


def test_ntfy_environment_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(
        "CAMPLY_NTFY_SUBSCRIPTION_URL", "https://public.example.test/push/"
    )
    monkeypatch.setenv("CAMPLY_NTFY_PUBLISH_URL", "http://ntfy.internal:80/publish/")
    config = NtfyConfig()
    assert config.subscription_server(None) == "https://public.example.test/push"
    assert config.publish_server(None) == "http://ntfy.internal:80/publish"
    assert "ntfy.internal" not in repr(config)
    assert (
        config.publish_server("https://custom.example.test")
        == "https://custom.example.test"
    )
    assert (
        config.subscription_server("https://custom.example.test")
        == "https://custom.example.test"
    )
    monkeypatch.setenv("CAMPLY_NTFY_PUBLISH_URL", "")
    assert NtfyConfig().publish_server(None) == "https://public.example.test/push"
    monkeypatch.delenv("CAMPLY_NTFY_PUBLISH_URL")
    assert NtfyConfig().publish_server(None) == "https://public.example.test/push"


@pytest.mark.parametrize("field", ["publish_url", "subscription_url"])
def test_ntfy_deployment_url_validation(field: str) -> None:
    with pytest.raises(ValidationError):
        NtfyConfig(**{field: "https://user:secret@example.test"})


def test_gorush_config_environment_and_redaction(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Gorush config parses URL/platforms, redacts API keys, and reports platforms."""
    monkeypatch.setenv("CAMPLY_GORUSH_URL", "https://push.camply.rocks/")
    monkeypatch.setenv("CAMPLY_GORUSH_API_KEY", "synthetic-relay-secret")
    monkeypatch.setenv("CAMPLY_GORUSH_PLATFORMS", "ios,android")
    config = GorushConfig()
    assert config.url == "https://push.camply.rocks"
    assert config.is_configured is True
    assert set(config.platforms) == {"ios", "android"}
    assert "synthetic-relay-secret" not in repr(config)

    mobile_cfg = MobilePushConfig(
        apns=ApnsConfig(),
        fcm=FcmConfig(),
        gorush=config,
    )
    assert mobile_cfg.configured_platforms() == ["android", "ios"]

    with pytest.raises(ValidationError):
        GorushConfig(url="https://user:secret@push.camply.rocks")


class TestWebPushValidationAndConfig:
    """Verify Web Push endpoint, VAPID subject, and key-pair validation rules."""

    @pytest.mark.parametrize(
        "endpoint",
        [
            "",
            "   ",
            "https://push.example.test/" + "a" * 2048,
            "https://push.example.test/has space",
            "https://push.example.test/has\nnewline",
            "http://insecure.example.test/push",
            "https://user:pass@push.example.test/push",
        ],
    )
    def test_validate_web_push_endpoint_rejects_invalid_values(
        self, endpoint: str
    ) -> None:
        """Endpoints must be bounded, printable HTTPS URLs without credentials."""
        from camply.db.notification_config import validate_web_push_endpoint

        with pytest.raises(ValueError):
            validate_web_push_endpoint(endpoint)

    @pytest.mark.parametrize(
        "subject",
        [
            "mailto:ops@camply.rocks",
            "https://camply.rocks/contact",
        ],
    )
    def test_validate_vapid_subject_accepts_rfc8292_uris(self, subject: str) -> None:
        """Valid mailto: and https:// VAPID subjects pass validation."""
        from camply.db.notification_config import validate_vapid_subject

        assert validate_vapid_subject(f"  {subject}  ") == subject

    @pytest.mark.parametrize(
        "subject",
        [
            "",
            "mailto:no-at-sign",
            "mailto:a@b@c.com",
            "mailto:@example.com",
            "mailto:user@localhost",
            "mailto:user@bad..domain",
            "http://camply.rocks",
            "https://user:pass@camply.rocks",
            "mailto:has space@example.com",
        ],
    )
    def test_validate_vapid_subject_rejects_malformed_uris(self, subject: str) -> None:
        """Malformed mailto: and non-HTTPS subjects are rejected."""
        from camply.db.notification_config import validate_vapid_subject

        with pytest.raises(ValueError):
            validate_vapid_subject(subject)

    def test_default_vapid_subject_and_web_push_config(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """CAMPLY_ADMIN_EMAIL produces a mailto: subject and falls back safely when invalid."""
        from camply.db.notification_config import (
            DEFAULT_VAPID_EMAIL,
            WebPushConfig,
            default_vapid_subject,
        )

        monkeypatch.setenv("CAMPLY_ADMIN_EMAIL", "alerts@example.org")
        assert default_vapid_subject() == "mailto:alerts@example.org"

        monkeypatch.setenv("CAMPLY_ADMIN_EMAIL", "not-an-email")
        assert default_vapid_subject() == f"mailto:{DEFAULT_VAPID_EMAIL}"

        with pytest.raises(ValidationError):
            WebPushConfig(public_key="only-public-key", private_key=None)

        cfg = WebPushConfig(public_key="  ", private_key="  ", subject="  ")
        assert cfg.public_key is None
        assert cfg.private_key is None
        assert cfg.resolved_subject() == f"mailto:{DEFAULT_VAPID_EMAIL}"
