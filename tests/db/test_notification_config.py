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
