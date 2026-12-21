"""
Public config router — ``/api/auth-config``.

Exposes non-sensitive configuration so the frontend can determine
whether to render in-app password login, Auth0, or automatic login.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from camply.server.config import AuthMode, backend_config

auth_config_router = APIRouter(tags=["config"])
well_known_router = APIRouter(include_in_schema=False)


class AuthConfigResponse(BaseModel):
    """Public auth configuration exposed to the frontend."""

    auth_mode: AuthMode
    auth0_domain: str | None = None
    auth0_client_id: str | None = None
    auth0_mobile_client_id: str | None = None
    auth0_mobile_callback_url: str | None = None
    auth0_audience: str | None = None
    invite_only: bool
    auto_login: bool
    signup_enabled: bool
    native_password_sessions: bool = False
    native_browser_login: bool = False
    account_deletion_enabled: bool = False
    auth0_identity_deletion_enabled: bool = False
    sentry_dsn: str | None = None
    sentry_environment: str | None = None
    sentry_traces_sample_rate: float = 0.0


@auth_config_router.get("/auth-config")
async def auth_config() -> AuthConfigResponse:
    """Return the current authentication mode and (if Auth0) the domain, client ID, audience, and login capabilities."""
    return AuthConfigResponse(
        auth_mode=backend_config.auth_mode,
        auth0_domain=backend_config.auth0_domain,
        auth0_client_id=backend_config.auth0_client_id,
        auth0_mobile_client_id=backend_config.auth0_mobile_client_id,
        auth0_mobile_callback_url=backend_config.auth0_mobile_callback_url,
        auth0_audience=backend_config.auth0_audience,
        invite_only=backend_config.invite_only,
        auto_login=backend_config.auto_login,
        signup_enabled=backend_config.signup_enabled,
        native_password_sessions=backend_config.auth_mode == AuthMode.SESSION,
        native_browser_login=backend_config.auth_mode == AuthMode.SESSION,
        account_deletion_enabled=backend_config.auth_mode != AuthMode.NONE,
        auth0_identity_deletion_enabled=backend_config.auth0_management_enabled,
        sentry_dsn=backend_config.frontend_sentry_dsn,
        sentry_environment=(
            backend_config.environment if backend_config.frontend_sentry_dsn else None
        ),
        sentry_traces_sample_rate=backend_config.sentry_traces_sample_rate,
    )


@well_known_router.get("/.well-known/assetlinks.json")
async def android_assetlinks() -> list[dict[str, object]]:
    """Serve Android Digital Asset Links when signing certificate fingerprints are configured."""
    fingerprints = [
        fp.strip()
        for fp in backend_config.android_app_link_sha256.split(",")
        if fp.strip()
    ]
    if not fingerprints:
        raise HTTPException(status_code=404, detail="Android App Links not configured")
    return [
        {
            "relation": ["delegate_permission/common.handle_all_urls"],
            "target": {
                "namespace": "android_app",
                "package_name": backend_config.android_app_link_package,
                "sha256_cert_fingerprints": fingerprints,
            },
        }
    ]
