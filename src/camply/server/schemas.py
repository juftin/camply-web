"""
Pydantic v2 request / response schemas for camply-backend API endpoints.
"""

from __future__ import annotations

import datetime
import uuid
from typing import Annotated, Literal, Optional

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from camply.db.eligibility import ScanStatus
from camply.db.notification_config import (
    NotificationProviderName,
    PushoverAppTokenSource,
    WebPushClientType,
    normalize_notification_providers,
    validate_ntfy_url,
    validate_web_push_endpoint,
)
from camply.notifications.token_crypto import is_encrypted_token
from camply.notifications.web_push import (
    validate_auth_secret,
    validate_p256_public_key,
)


def _ensure_utc(v: datetime.datetime) -> datetime.datetime:
    """
    Ensure datetimes (including naive ones from SQLAlchemy) are treated as UTC.

    When serialized to JSON, this ensures timestamps include a 'Z' UTC offset,
    preventing clients from incorrectly parsing them as local time.
    """
    if v.tzinfo is None:
        return v.replace(tzinfo=datetime.timezone.utc)
    return v.astimezone(datetime.timezone.utc)


UtcDateTime = Annotated[datetime.datetime, AfterValidator(_ensure_utc)]


def _validate_message_text(value: str) -> str:
    """Trim text and reject blank values and null characters."""
    value = value.strip()
    if not value or "\x00" in value:
        raise ValueError("Enter text without null characters.")
    return value


MessageText = Annotated[str, AfterValidator(_validate_message_text)]


class AdminMessageCreateRequest(BaseModel):
    """Subject and plain-text body submitted by an authenticated user."""

    subject: MessageText = Field(min_length=1, max_length=120)
    message: MessageText = Field(min_length=1, max_length=5000)


class AdminMessageStartRequest(AdminMessageCreateRequest):
    """An administrator's opening message to a user account."""

    participant_id: uuid.UUID


MessageInitiator = Literal["user", "admin"]
MessageInboxSort = Literal["activity", "newest", "oldest"]


class AdminMessageReplyRequest(BaseModel):
    """Plain-text reply from an authorized participant."""

    message: MessageText = Field(min_length=1, max_length=5000)


class AdminMessageCreateResponse(BaseModel):
    """Receipt for a stored message."""

    id: uuid.UUID


class AdminMessageItem(BaseModel):
    """Opening message with the conversation participant's current account details."""

    id: uuid.UUID
    sender_id: uuid.UUID
    sender_email: str
    subject: str
    message: str
    initiated_by_admin: bool
    created_at: UtcDateTime


class AdminMessageListItem(AdminMessageItem):
    """Inbox entry with the most recent post timestamp."""

    last_activity_at: UtcDateTime


class AdminMessageListResponse(BaseModel):
    """Page of conversations available to the signed-in account."""

    messages: list[AdminMessageListItem]
    total: int


class AdminMessageReplyItem(BaseModel):
    """Reply and the role of the participant who sent it."""

    id: uuid.UUID
    message: str
    author_is_admin: bool
    created_at: UtcDateTime


class AdminMessageThreadResponse(BaseModel):
    """Opening message and a newest-first page of replies."""

    message: AdminMessageItem
    replies: list[AdminMessageReplyItem]
    total: int


# ===========================================================================
# Providers
# ===========================================================================


class ProviderFilterCapabilitiesResponse(BaseModel):
    """Site-attribute monitor filters supported by a provider."""

    preferred_types: bool = True
    require_electric: bool = True
    require_accessible: bool = True
    min_rv_length: bool = True


class ProviderResponse(BaseModel):
    """Public provider representation."""

    id: int
    name: str
    description: Optional[str] = None
    url: str
    enabled: bool
    filter_capabilities: ProviderFilterCapabilitiesResponse = Field(
        default_factory=ProviderFilterCapabilitiesResponse
    )


# ===========================================================================
# Me / User profile
# ===========================================================================


def _validate_pushover_app_token(value: str) -> str:
    """Accept a plaintext application token, excluding Camply's storage format."""
    if is_encrypted_token(value):
        raise ValueError("Enter the application token from Pushover.")
    return value


PushoverAppToken = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=128, pattern=r"^[ -~]*$"),
    AfterValidator(_validate_pushover_app_token),
]


class MeResponse(BaseModel):
    """Current user profile returned by ``GET /me``."""

    id: uuid.UUID
    email: str
    is_invited: bool
    is_admin: bool = False
    scanning_enabled: bool = True
    pushover_token: Optional[str] = Field(
        default=None,
        repr=False,
        description="Always null in responses; use pushover_token_configured to check whether a key is saved.",
    )
    pushover_token_configured: bool = False
    pushover_app_token_source: PushoverAppTokenSource = "server"
    pushover_app_token_configured: bool = False
    notification_providers: list[NotificationProviderName] = Field(
        default_factory=list,
        description="Enabled notification methods delivering campsite alerts.",
    )
    ntfy_topic: str | None = None
    ntfy_server_url: str | None = Field(
        default=None,
        description="Optional user-selected custom ntfy server; null uses deployment defaults.",
    )
    ntfy_default_subscription_url: str | None = Field(
        default=None,
        description="Configured public application server, when custom publishing or subscription defaults are in use.",
    )
    ntfy_subscription_url: str = Field(
        default="https://ntfy.sh",
        description="Effective public subscription server. The deployment publish URL is never exposed.",
    )
    ntfy_access_token: str | None = Field(
        default=None,
        repr=False,
        description="Always null in responses; use ntfy_access_token_configured to check whether a token is saved.",
    )
    ntfy_access_token_configured: bool = False
    notifications_configured: bool = False
    active_web_push_count: int = 0
    active_mobile_app_push_count: int = 0
    active_pwa_push_count: int = 0
    active_browser_push_count: int = 0
    notification_onboarding_completed: bool = False
    pushover_configured: bool = Field(
        default=False,
        description="Whether the deployment offers a shared Pushover application token.",
    )
    must_change_password: bool = False
    invitation_status: Optional[Literal["pending", "approved", "rejected"]] = None


class MeUpdateRequest(BaseModel):
    """Payload for ``PATCH /me``; omitted fields are preserved."""

    pushover_token: Optional[str] = None
    pushover_app_token_source: PushoverAppTokenSource | None = None
    pushover_app_token: PushoverAppToken | None = Field(default=None, repr=False)
    ntfy_topic: str | None = Field(
        default=None, min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$"
    )
    notification_providers: list[NotificationProviderName] | None = Field(
        default=None,
        description="Enabled notification methods (any combination of web_push, ntfy, and pushover).",
    )
    ntfy_server_url: str | None = Field(
        default=None,
        max_length=2048,
        description="Custom server used for publishing and subscribing; null restores deployment defaults.",
    )
    ntfy_access_token: str | None = Field(default=None, max_length=1024, repr=False)
    notification_onboarding_completed: bool | None = Field(
        default=None,
        description="Set to true when the user completes or skips notification onboarding.",
    )

    @field_validator("notification_providers")
    @classmethod
    def validate_notification_providers(
        cls, value: list[NotificationProviderName] | None
    ) -> list[NotificationProviderName] | None:
        """Deduplicate and order enabled notification methods canonically."""
        return normalize_notification_providers(value) if value is not None else None

    @field_validator("ntfy_topic")
    @classmethod
    def validate_ntfy_topic(cls, value: str | None) -> str:
        """Omit the field to preserve a topic; explicit null is not a topic."""
        if value is None:
            raise ValueError("Topic cannot be null")
        return value

    @field_validator("ntfy_server_url")
    @classmethod
    def validate_ntfy_server(cls, value: str | None) -> str | None:
        """Validate an optional custom server without exposing deployment internals."""
        return validate_ntfy_url(value) if value is not None else None

    @field_validator("ntfy_access_token")
    @classmethod
    def validate_ntfy_token(cls, value: str | None) -> str | None:
        """Reject header control characters."""
        if value and any(
            not char.isprintable() or not char.isascii() for char in value
        ):
            raise ValueError("Access token must contain printable ASCII characters")
        return value or None


class NotificationTestRequest(BaseModel):
    """Payload for ``POST /me/notifications/test``; never persists preferences."""

    notification_provider: NotificationProviderName | None = Field(
        default=None,
        description="Specific notification method to test without saving preferences.",
    )
    pushover_token: Optional[str] = None
    pushover_app_token_source: PushoverAppTokenSource | None = None
    pushover_app_token: PushoverAppToken | None = Field(default=None, repr=False)
    ntfy_topic: str | None = Field(
        default=None, min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$"
    )
    ntfy_server_url: str | None = Field(
        default=None,
        max_length=2048,
        description="Custom server used for publishing and subscribing; null restores deployment defaults.",
    )
    ntfy_access_token: str | None = Field(default=None, max_length=1024, repr=False)

    @field_validator("ntfy_topic")
    @classmethod
    def validate_ntfy_topic(cls, value: str | None) -> str:
        """Omit the field to preserve a topic; explicit null is not a topic."""
        if value is None:
            raise ValueError("Topic cannot be null")
        return value

    @field_validator("ntfy_server_url")
    @classmethod
    def validate_ntfy_server(cls, value: str | None) -> str | None:
        """Validate an optional custom server without exposing deployment internals."""
        return validate_ntfy_url(value) if value is not None else None

    @field_validator("ntfy_access_token")
    @classmethod
    def validate_ntfy_token(cls, value: str | None) -> str | None:
        """Reject header control characters."""
        if value and any(
            not char.isprintable() or not char.isascii() for char in value
        ):
            raise ValueError("Access token must contain printable ASCII characters")
        return value or None


class NotificationTestResponse(BaseModel):
    """Explicit upstream acceptance of a test message, without saving preferences."""

    status: Literal["sent"] = "sent"
    provider: NotificationProviderName


class WebPushConfigResponse(BaseModel):
    """Public VAPID configuration required for browser ``PushManager.subscribe``."""

    vapid_public_key: str = Field(
        description="Unpadded base64url-encoded ECDSA P-256 VAPID application server key."
    )


class WebPushSubscriptionCreateRequest(BaseModel):
    """Browser or installed PWA push subscription registration payload."""

    endpoint: str = Field(
        min_length=1,
        max_length=2048,
        description="HTTPS push service endpoint URL.",
    )
    p256dh: str = Field(
        min_length=1,
        max_length=255,
        repr=False,
        description="Base64url-encoded 65-byte uncompressed P-256 client public key.",
    )
    auth: str = Field(
        min_length=1,
        max_length=255,
        repr=False,
        description="Base64url-encoded 16-byte Web Push authentication secret.",
    )
    device_label: str | None = Field(
        default=None,
        max_length=120,
        description="Optional human-readable browser or device label.",
    )
    client_type: WebPushClientType | None = Field(
        default=None,
        description="Client runtime enrolling this subscription (mobile_app, pwa, or browser).",
    )

    subscription_id: uuid.UUID | None = Field(
        default=None,
        description="Identifier prepared by a hosted mobile shell for enrollment recovery.",
    )
    replace_subscription_id: uuid.UUID | None = Field(
        default=None,
        description="Existing enrollment to replace during renewal. A removed enrollment cannot be renewed.",
    )

    @field_validator("endpoint")
    @classmethod
    def validate_endpoint(cls, value: str) -> str:
        """Require a valid HTTPS endpoint without embedded credentials."""
        return validate_web_push_endpoint(value)

    @field_validator("p256dh")
    @classmethod
    def validate_p256dh(cls, value: str) -> str:
        """Ensure ``p256dh`` decodes to a valid uncompressed P-256 curve point."""
        validate_p256_public_key(value)
        return value.strip()

    @field_validator("auth")
    @classmethod
    def validate_auth(cls, value: str) -> str:
        """Ensure ``auth`` decodes to a 16-byte Web Push secret."""
        validate_auth_secret(value)
        return value.strip()

    @field_validator("device_label")
    @classmethod
    def normalize_device_label(cls, value: str | None) -> str | None:
        """Trim outer whitespace and treat blank labels as unset."""
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class WebPushSubscriptionItem(BaseModel):
    """Registered browser/PWA push subscription exposed without secret key material."""

    id: uuid.UUID
    endpoint: str
    device_label: str | None = None
    client_type: WebPushClientType = Field(
        default="browser",
        description="Resolved client runtime for this push subscription.",
    )
    user_agent: str | None = None
    created_at: UtcDateTime
    last_used_at: UtcDateTime | None = None
    expired_at: UtcDateTime | None = None
    pending_replacement: bool = Field(
        default_factory=bool,
        description="Whether this replacement is awaiting activation.",
    )


class WebPushSubscriptionListResponse(BaseModel):
    """List of Web Push subscriptions registered by the current user."""

    items: list[WebPushSubscriptionItem]


class ChangePasswordRequest(BaseModel):
    """Payload for changing the authenticated user's password."""

    current_password: str = Field(min_length=1, max_length=1024, repr=False)
    new_password: str = Field(min_length=1, max_length=1024, repr=False)


class SessionLoginRequest(BaseModel):
    """Credentials submitted through the app's shared-account login form."""

    username: str = Field(min_length=1, max_length=255)
    password: str = Field(min_length=1, max_length=1024, repr=False)


class NativeLoginChallenge(BaseModel):
    """PKCE challenge for browser-to-app login handoff."""

    code_challenge: str = Field(
        min_length=43,
        max_length=128,
        pattern=r"^[A-Za-z0-9_-]{43,128}$",
    )


class NativeLoginCodeRequest(SessionLoginRequest, NativeLoginChallenge):
    """Credentials and challenge for browser-to-app login handoff."""


class NativeLoginApprovalRequest(NativeLoginChallenge):
    """Browser account the camper explicitly approved."""

    expected_user_id: uuid.UUID


class NativeLoginCodeResponse(BaseModel):
    """Single-use handoff code returned to redirect back into the mobile app."""

    code: str


class NativeLoginExchangeRequest(BaseModel):
    """Single-use handoff code and PKCE verifier exchanged for a hosted session cookie."""

    code: str = Field(min_length=1, max_length=2048, repr=False)
    code_verifier: str = Field(
        min_length=43,
        max_length=128,
        pattern=r"^[A-Za-z0-9._~-]{43,128}$",
        repr=False,
    )


class UserSessionItem(BaseModel):
    """Active server-side password session belonging to the current user."""

    id: uuid.UUID
    user_agent: Optional[str] = None
    ip_address: Optional[str] = None
    created_at: UtcDateTime
    expires_at: UtcDateTime
    is_current: bool


class UserSessionListResponse(BaseModel):
    """List of active password sessions for the current user."""

    items: list[UserSessionItem]


# ===========================================================================
# Access Requests
# ===========================================================================

_MIN_EMAIL_LENGTH = 3
"""Minimum length for a valid ``local@domain`` email address."""
_MAX_EMAIL_LENGTH = 255
"""Maximum length for a stored email address."""


class AccessRequestCreate(BaseModel):
    """Payload for ``POST /request-access``."""

    email: str = Field(
        ...,
        min_length=_MIN_EMAIL_LENGTH,
        max_length=_MAX_EMAIL_LENGTH,
        description="Email address requesting an invitation",
    )
    name: Optional[str] = Field(
        default=None, max_length=255, description="Optional name"
    )

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        """
        Strip outer whitespace and validate basic ``local@domain`` structure.

        Parameters
        ----------
        value : str
            Raw submitted email address.

        Returns
        -------
        str
            Stripped email address.

        Raises
        ------
        ValueError
            When the trimmed email length, whitespace, or ``local@domain`` format is invalid.
        """
        cleaned = value.strip()
        if not (_MIN_EMAIL_LENGTH <= len(cleaned) <= _MAX_EMAIL_LENGTH):
            raise ValueError(
                f"Email address must be between {_MIN_EMAIL_LENGTH} and {_MAX_EMAIL_LENGTH} characters"
            )
        if any(char.isspace() for char in cleaned):
            raise ValueError("Email address must not contain whitespace")
        if cleaned.count("@") != 1:
            raise ValueError("Email address must contain a single '@' separator")
        local, domain = cleaned.split("@", 1)
        if not local or not domain or "." not in domain or not all(domain.split(".")):
            raise ValueError("Email address must be a valid email address")
        return cleaned


class AccessRequestResponse(BaseModel):
    """Response for a successful access request submission."""

    message: str


# ===========================================================================
# Scans
# ===========================================================================


def _normalize_weekdays(days: list[int]) -> list[int]:
    """Treat day selections as unordered sets while retaining stable responses."""
    return sorted(set(days))


AllowedWeekdays = Annotated[
    list[Annotated[int, Field(strict=True, ge=0, le=6)]],
    Field(min_length=1),
    AfterValidator(_normalize_weekdays),
]
"""Nonempty booking weekdays, using Monday=0 through Sunday=6."""


class ScanDefinition(BaseModel):
    """Validate a complete scan definition, including previously saved selections."""

    model_config = ConfigDict(extra="forbid")

    provider_id: int = Field(..., description="Provider identifier")
    destination_type: Literal["campground", "recreation_area"] = "campground"
    campground_id: str | None = None
    recreation_area_id: str | None = None
    coverage_mode: Literal["all", "selected"] | None = None
    campground_ids: list[str] | None = None
    start_date: datetime.date = Field(..., description="Check-in date")
    end_date: datetime.date = Field(..., description="Check-out date")
    min_stay_length: int = Field(
        default=1, ge=1, description="Minimum consecutive nights"
    )
    preferred_types: list[str] = Field(default_factory=list)
    require_electric: bool = Field(
        default=False, description="Only alert on electric hookup sites"
    )
    require_accessible: bool = Field(
        default=False, description="Only alert on ADA-accessible sites"
    )
    min_rv_length: int | None = Field(
        default=None,
        ge=1,
        le=200,
        description="Minimum required RV or trailer length in feet",
    )
    allowed_weekdays: AllowedWeekdays = Field(
        default_factory=lambda: list(range(7)),
        description="Allowed occupied nights, Monday=0 through Sunday=6; all seven means any night",
    )

    @model_validator(mode="after")
    def validate_destination(self) -> ScanDefinition:
        """Reject mixed shapes and impossible date/stay definitions before writes."""
        if self.end_date <= self.start_date:
            raise ValueError("Check-out must be after check-in")
        if self.min_stay_length > (self.end_date - self.start_date).days:
            raise ValueError("Minimum stay exceeds date window")
        if self.destination_type == "campground":
            if (
                not self.campground_id
                or self.recreation_area_id is not None
                or self.coverage_mode is not None
                or self.campground_ids is not None
            ):
                raise ValueError("Choose one campground destination")
        elif (
            not self.recreation_area_id
            or self.campground_id is not None
            or self.coverage_mode is None
        ):
            raise ValueError("Choose an area and all or selected coverage")
        elif self.coverage_mode == "all" and self.campground_ids is not None:
            raise ValueError("All coverage does not accept fixed selections")
        elif self.coverage_mode == "selected" and not self.campground_ids:
            raise ValueError("Select at least one campground")
        return self


class ScanCreateRequest(ScanDefinition):
    """Payload for creating a new user scan."""

    campground_id: str | None = Field(default=None, min_length=1, max_length=128)
    recreation_area_id: str | None = Field(default=None, min_length=1, max_length=128)
    campground_ids: list[Annotated[str, Field(min_length=1, max_length=128)]] | None = (
        Field(default=None, max_length=500)
    )
    preferred_types: list[Annotated[str, Field(min_length=1, max_length=64)]] = Field(
        default_factory=list,
        max_length=50,
        description="Preferred campsite types (TENT, RV, CABIN, …)",
    )


OfferingKind = Literal["wilderness_permit", "scheduled_tour"]


class OfferingItem(BaseModel):
    """One public permit or tour catalog listing."""

    offering_id: uuid.UUID
    kind: OfferingKind
    name: str
    facility_name: str
    timezone: str
    booking_url: str
    provider_id: int
    party_limit: int | None
    monitorable: bool = True
    check_dates: bool = False


class OfferingMapPin(BaseModel):
    """One position shared by one or more filtered listings."""

    latitude: float
    longitude: float
    count: int
    area_count: int
    name: str


class OfferingScanCreateRequest(BaseModel):
    """Watch one offering over inclusive local dates."""

    model_config = ConfigDict(extra="forbid")

    destination_type: OfferingKind
    offering_id: uuid.UUID
    party_size: int = Field(ge=1, strict=True)
    start_date: datetime.date
    end_date: datetime.date


class _OpeningFields(BaseModel):
    """Matching entry date or scheduled departure."""

    opening_id: str
    offering_id: uuid.UUID
    local_date: datetime.date
    remaining: int
    booking_url: str
    timezone: str
    is_stale: bool


class PermitOpeningItem(_OpeningFields):
    """A local entry date measured in people."""

    unit: Literal["people"]
    starts_at: None = None


class TourOpeningItem(_OpeningFields):
    """A scheduled departure with an offset-aware start and ticket count."""

    unit: Literal["tickets"]
    starts_at: AwareDatetime


OfferingOpeningItem = Annotated[
    PermitOpeningItem | TourOpeningItem, Field(discriminator="unit")
]


class ScanUpdateRequest(BaseModel):
    """Payload for ``PATCH /scans/{id}`` — all fields optional."""

    model_config = ConfigDict(extra="forbid")

    destination_type: (
        Literal["campground", "recreation_area", "wilderness_permit", "scheduled_tour"]
        | None
    ) = None
    offering_id: uuid.UUID | None = None
    party_size: int | None = Field(default=None, ge=1, strict=True)
    recreation_area_id: str | None = Field(default=None, min_length=1, max_length=128)
    coverage_mode: Literal["all", "selected"] | None = None
    campground_ids: list[Annotated[str, Field(min_length=1, max_length=128)]] | None = (
        Field(default=None, max_length=500)
    )
    row_version: int | None = Field(default=None, ge=1)
    is_active: Optional[bool] = None
    provider_id: int | None = Field(default=None, ge=1)
    campground_id: str | None = Field(default=None, min_length=1, max_length=128)
    start_date: datetime.date | None = None
    end_date: datetime.date | None = None
    min_stay_length: Optional[int] = Field(default=None, ge=1)
    preferred_types: Optional[
        list[Annotated[str, Field(min_length=1, max_length=64)]]
    ] = Field(default=None, max_length=50)
    require_electric: Optional[bool] = None
    require_accessible: Optional[bool] = None
    min_rv_length: Optional[int] = Field(default=None, ge=1, le=200)
    allowed_weekdays: AllowedWeekdays = Field(
        default_factory=lambda: list(range(7)),
        description="Allowed occupied nights; omitted preserves the saved selection",
    )


class ScanResultItem(BaseModel):
    """A single campsite availability entry returned as part of scan detail."""

    provider_id: int = 0
    campground_id: str = ""
    campground_name: str = ""
    last_checked_at: UtcDateTime | None = None
    is_stale: bool = False
    campsite_id: str
    campsite_name: str = ""
    available_dates: list[str] = Field(default_factory=list)
    campsite_type: str | None = None
    is_electric: bool | None = None
    is_accessible: bool | None = None
    permitted_equipment: list[str] = Field(default_factory=list)
    max_vehicle_length: int | None = None
    booking_url: str = ""


class ScanChoiceItem(BaseModel):
    """Saved campground identifier and fallback label for area selections."""

    id: str
    name: str


class _ScanFields(BaseModel):
    """User scan representation returned by the API."""

    destination_name: str = ""
    recreation_area_id: str | None = None
    coverage_mode: Literal["all", "selected"] | None = None
    campground_ids: list[str] = Field(default_factory=list)
    selected_campgrounds: list[ScanChoiceItem] = Field(default_factory=list)
    eligible_campground_count: int = 1
    unavailable_selection_count: int = 0
    matching_campground_count: int = 0
    destination_available: bool = True
    coverage_status: str = "waiting"
    checked_campground_count: int = 0
    failed_campground_count: int = 0
    pending_campground_count: int = 0
    last_full_checked_at: UtcDateTime | None = None
    row_version: int = 1
    id: uuid.UUID
    provider_id: int
    campground_id: str | None
    campground_name: str | None = ""
    recreation_area_name: str = ""
    start_date: datetime.date
    end_date: datetime.date
    status: ScanStatus
    is_active: bool
    min_stay_length: int
    preferred_types: list[str] = Field(default_factory=list)
    require_electric: bool
    require_accessible: bool = False
    min_rv_length: int | None = None
    allowed_weekdays: list[int] = Field(default_factory=lambda: list(range(7)))
    last_checked_at: Optional[UtcDateTime] = None
    found_count: int = 0
    created_at: UtcDateTime


class ScanResponse(_ScanFields):
    """Campground or recreation-area scan with its existing response fields."""

    destination_type: Literal["campground", "recreation_area"] = "campground"
    offering_id: None = None
    party_size: None = None
    check_status: None = None


class OfferingScanResponse(_ScanFields):
    """Permit or tour scan with required offering criteria and status."""

    destination_type: OfferingKind
    offering_id: uuid.UUID
    party_size: int = Field(ge=1)
    check_status: Literal["pending", "success", "failed", "paused", "retired"]


SavedScanResponse = Annotated[
    ScanResponse | OfferingScanResponse, Field(discriminator="destination_type")
]


class ScanListResponse(BaseModel):
    """Wrapper for ``GET /scans`` to include counts."""

    scans: list[SavedScanResponse]
    total: int


class ScanCampgroundItem(BaseModel):
    """One saved or resolved member, including retained unavailable selections."""

    provider_id: int
    campground_id: str
    campground_name: str
    eligible: bool
    unavailable_reason: str | None = None
    target_id: uuid.UUID | None = None
    outcome: str = "pending"
    last_checked_at: UtcDateTime | None = None
    attempt_started_at: UtcDateTime | None = None
    error_category: str | None = None


class _ScanDetailFields(BaseModel):
    """Detailed scan view that includes recent results."""

    campgrounds: list[ScanCampgroundItem] = Field(default_factory=list)
    results: list[ScanResultItem] = Field(default_factory=list)
    openings: list[OfferingOpeningItem] = Field(default_factory=list)


class ScanDetailResponse(ScanResponse, _ScanDetailFields):
    """Campsite scan detail."""


class OfferingScanDetailResponse(OfferingScanResponse, _ScanDetailFields):
    """Permit or tour scan detail."""


SavedScanDetailResponse = Annotated[
    ScanDetailResponse | OfferingScanDetailResponse,
    Field(discriminator="destination_type"),
]


# ===========================================================================
# Search
# ===========================================================================


class SearchResultResponse(BaseModel):
    """Single search hit with enriched location and amenities."""

    id: str
    entity_type: str
    provider_id: int
    provider_name: str
    recreation_area_id: Optional[str] = None
    recreation_area_name: Optional[str] = None
    campground_id: Optional[str] = None
    campground_name: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    country: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    reservable: bool = True
    campsite_types: list[str] = Field(default_factory=list)
    has_electric: bool = False
    has_water: bool = False
    has_sewer: bool = False
    pets_allowed: bool = False
    ada_accessible: bool = False
    max_rv_length: Optional[int] = None


class SearchFacets(BaseModel):
    """Faceted counts for search results."""

    providers: dict[str, int] = Field(default_factory=dict)
    states: dict[str, int] = Field(default_factory=dict)
    entity_types: dict[str, int] = Field(default_factory=dict)


class SearchExploreResponse(BaseModel):
    """Paginated search response with faceted metadata."""

    items: list[SearchResultResponse] = Field(default_factory=list)
    total: int
    page: int
    page_size: int
    total_pages: int
    facets: SearchFacets


# ===========================================================================
# Admin
# ===========================================================================


class AdminOverviewHealthSummary(BaseModel):
    """High-level runtime health rollup attached to the administration overview."""

    runtime_mode: Literal["standalone", "distributed"] = "distributed"
    queue_status: Literal["connected", "disconnected", "standalone", "unknown"] = (
        "unknown"
    )
    scheduler_status: Literal["running", "stopping", "failed"] | None = None
    responding_workers: int | None = None
    operations_stale: bool = False
    historical_trends_enabled: bool = True
    monitoring_available: bool | None = None
    degraded_providers: int = 0
    overall_status: Literal["healthy", "degraded", "offline"] = "healthy"
    error_message: Optional[str] = None


class AdminActivityHighlights(BaseModel):
    """Compact 24-hour operational activity pulse for the administration overview."""

    window: Literal["24h"] = "24h"
    checks_performed_24h: Optional[float] = None
    notifications_sent_24h: Optional[float] = None
    notifications_failed_24h: Optional[float] = None
    api_error_rate_pct: Optional[float] = None
    provider_error_rate_pct: Optional[float] = None


class AdminProviderOption(BaseModel):
    """Canonical booking provider filter option across admin views."""

    id: Optional[int] = None
    key: str
    name: str
    enabled: bool = True


class ProviderHealthItem(BaseModel):
    """Per-provider operational health rollup combining DB targets and trend volume."""

    provider_id: Optional[int] = None
    provider_key: str
    provider_name: str
    enabled: bool = True
    active_targets: int = 0
    overdue_targets: int = 0
    checks_total: Optional[float] = None
    errors_total: Optional[float] = None
    error_rate_pct: Optional[float] = None
    status: Literal["healthy", "degraded", "idle", "unavailable"] = "unavailable"


class AdminOverviewResponse(BaseModel):
    """Aggregate statistics for the administration overview."""

    total_users: int
    scanning_enabled_users: int
    total_scans: int
    saved_active_scans: int
    eligible_scans: int
    total_targets: int
    eligible_targets: int
    overdue_targets: int
    suspended_users: int
    dormant_targets: int
    pending_access_requests: int = 0
    deduplication_ratio: Optional[float] = None
    heartbeat_interval_seconds: int
    target_cooldown_seconds: int
    overdue_threshold_seconds: int
    version: str
    health: AdminOverviewHealthSummary = Field(
        default_factory=AdminOverviewHealthSummary
    )
    activity_highlights: Optional[AdminActivityHighlights] = None


class AdminUserItem(BaseModel):
    """User row in admin user list."""

    id: uuid.UUID
    email: str
    is_admin: bool
    is_invited: bool
    scanning_enabled: bool
    has_pushover_token: bool
    must_change_password: bool = False
    total_scans: int
    active_scans: int
    created_at: UtcDateTime


class AdminUserListResponse(BaseModel):
    """Paginated admin user list."""

    users: list[AdminUserItem]
    total: int


class AdminUserDetailResponse(BaseModel):
    """Admin detailed user representation."""

    id: uuid.UUID
    email: str
    auth0_id: Optional[str] = None
    is_admin: bool
    is_invited: bool
    scanning_enabled: bool
    has_pushover_token: bool
    must_change_password: bool = False
    total_scans: int
    active_scans: int
    created_at: UtcDateTime
    updated_at: UtcDateTime


class AdminUserCreateRequest(BaseModel):
    """Payload for creating a user in session authentication mode."""

    email: str = Field(min_length=3, max_length=255, description="User email address")
    password: str = Field(
        min_length=1, max_length=1024, repr=False, description="Initial password"
    )
    is_admin: bool = Field(default=False, description="Grant administrator privileges")
    must_change_password: bool = Field(
        default=False, description="Force password change on first sign in"
    )
    is_invited: bool = Field(default=True, description="Invitation status")
    scanning_enabled: bool = Field(default=True, description="Enable campsite scanning")


class AccountDeleteRequest(BaseModel):
    """Confirmation payload for permanently deleting the current user's account."""

    confirm_email: str = Field(min_length=1, max_length=255)
    current_password: Optional[str] = Field(default=None, max_length=1024, repr=False)


class AccountDeleteResponse(BaseModel):
    """Response confirming permanent self-service account deletion."""

    status: Literal["deleted"] = "deleted"
    auth0_identity_deleted: bool = False


class AdminUserDeleteResponse(BaseModel):
    """Response confirming permanent administrator-initiated account deletion."""

    status: Literal["deleted"] = "deleted"
    user_id: uuid.UUID
    auth0_identity_deleted: bool = False


class AdminUserUpdateRequest(BaseModel):
    """Payload to update an existing user."""

    is_admin: Optional[bool] = None
    is_invited: Optional[bool] = None
    scanning_enabled: Optional[bool] = None
    must_change_password: Optional[bool] = None
    password: Optional[str] = Field(
        default=None, min_length=1, max_length=1024, repr=False
    )


class AdminAccessRequestItem(BaseModel):
    """Invitation request row in the admin access request list."""

    id: uuid.UUID
    email: str
    name: Optional[str] = None
    status: Literal["pending", "approved", "rejected"]
    created_at: UtcDateTime
    updated_at: UtcDateTime
    reviewed_at: Optional[UtcDateTime] = None
    reviewed_by_id: Optional[uuid.UUID] = None
    user_id: Optional[uuid.UUID] = None


class AdminAccessRequestListResponse(BaseModel):
    """Paginated admin invitation request list."""

    access_requests: list[AdminAccessRequestItem]
    total: int


class AdminAccessRequestUpdateRequest(BaseModel):
    """Payload to approve or reject (revoke) an invitation request."""

    status: Literal["approved", "rejected"]


class _AdminScanFields(BaseModel):
    """Cross-user fields shared by authorized admin scan responses."""

    user_id: uuid.UUID
    user_email: str
    target_id: uuid.UUID | None
    provider_name: str = ""
    is_eligible: bool
    user_scanning_enabled: bool


class AdminScanItem(ScanResponse, _AdminScanFields):
    """Campsite scan summary in the admin scan list."""


class AdminOfferingScanItem(OfferingScanResponse, _AdminScanFields):
    """Permit or tour summary in the admin scan list."""


AdminSavedScanItem = Annotated[
    AdminScanItem | AdminOfferingScanItem, Field(discriminator="destination_type")
]


class AdminScanListResponse(BaseModel):
    """Paginated admin scan list."""

    scans: list[AdminSavedScanItem]
    total: int


class AdminScanDetailResponse(ScanDetailResponse, _AdminScanFields):
    """Admin detailed campsite scan view."""


class AdminOfferingScanDetailResponse(OfferingScanDetailResponse, _AdminScanFields):
    """Admin detailed permit or tour scan view."""


AdminSavedScanDetailResponse = Annotated[
    AdminScanDetailResponse | AdminOfferingScanDetailResponse,
    Field(discriminator="destination_type"),
]


class AdminScanUpdateRequest(BaseModel):
    """Payload to toggle is_active for a scan."""

    is_active: bool


class AdminTargetSubscriberItem(BaseModel):
    """A subscriber attached to a unique target."""

    scan_id: uuid.UUID
    user_id: uuid.UUID
    user_email: str
    is_active: bool
    is_eligible: bool
    user_scanning_enabled: bool
    created_at: UtcDateTime


class AdminTargetDetailResponse(BaseModel):
    """Admin detailed view of a shared unique target."""

    id: uuid.UUID
    provider_id: int
    provider_name: str = ""
    campground_id: str
    campground_name: str
    start_date: datetime.date
    end_date: datetime.date
    hash: str
    last_checked_at: Optional[UtcDateTime] = None
    created_at: UtcDateTime
    total_subscribers: int
    eligible_subscribers: int
    overdue_threshold_seconds: int
    status: Literal["active", "overdue", "dormant"]
    subscribers: list[AdminTargetSubscriberItem] = Field(default_factory=list)
    subscribers_total: int


class AdminAuditEventItem(BaseModel):
    """Admin audit event log record."""

    id: uuid.UUID
    actor_id: Optional[uuid.UUID] = None
    actor_email: str
    action: str
    subject_type: str
    subject_id: uuid.UUID
    prev_value: Optional[bool] = None
    new_value: Optional[bool] = None
    created_at: UtcDateTime


class AdminAuditListResponse(BaseModel):
    """Paginated list of admin audit records."""

    events: list[AdminAuditEventItem]
    total: int


# ===========================================================================
# Admin Operations
# ===========================================================================


class AdminWorkerItem(BaseModel):
    """Status and queue workload for a single Celery worker node."""

    name: str
    status: str
    active_tasks: int | None
    reserved_tasks: int | None
    scheduled_tasks: int | None


class AdminDiscoveryMetadata(BaseModel):
    """Metadata from the last completed target discovery cycle."""

    timestamp: UtcDateTime
    targets_discovered: int
    targets_enqueued: int
    status: str


class RuntimeCapabilities(BaseModel):
    """Monitoring features supported by the selected execution runtime."""

    broker: bool = True
    historical_trends: bool = True
    persistent_job_history: bool = True


class AdminOperationsResponse(BaseModel):
    """Overview of worker execution nodes, queue depth, and discovery status."""

    workers: list[AdminWorkerItem]
    queue_depth: int
    active_tasks_total: int | None
    reserved_tasks_total: int | None
    scheduled_tasks_total: int | None
    last_discovery: Optional[AdminDiscoveryMetadata] = None
    broker_connected: bool | None
    runtime_mode: Literal["standalone", "distributed"] = "distributed"
    capabilities: RuntimeCapabilities = Field(default_factory=RuntimeCapabilities)
    scheduler_status: Literal["running", "stopping", "failed"] | None = None
    snapshot_at: UtcDateTime
    inspection_available: bool = True
    telemetry_available: bool = True
    stale: bool = False
    last_successful_at: Optional[UtcDateTime] = None
    error_message: Optional[str] = None


class AdminTaskTelemetryItem(BaseModel):
    """Allowlisted metadata record of a background task execution."""

    task_id: str
    event_id: str | None = None
    attempt: int | None = None
    task_name: str
    worker: str
    finished_at: UtcDateTime
    duration_ms: float
    entity_type: Optional[str] = None
    entity_id: Optional[str] = None
    outcome: str
    reason: Optional[str] = None
    provider_id: Optional[int] = None
    provider_name: Optional[str] = None
    search_name: Optional[str] = None
    search_dates: Optional[str] = None


class AdminOperationsTasksResponse(BaseModel):
    """List of recent task executions."""

    tasks: list[AdminTaskTelemetryItem]
    total: int
    available: bool = True
    error_message: Optional[str] = None
    available_providers: list[AdminProviderOption] = Field(default_factory=list)


class AdminOperationsTaskDetail(AdminTaskTelemetryItem):
    """Detailed view of a single task attempt, using the same safe metadata as history."""


class AdminSyncProvidersResponse(BaseModel):
    """Response returned when triggering provider metadata synchronization."""

    task_id: str
    status: str
    message: str


# ===========================================================================
# Admin Trends & Prometheus Metrics
# ===========================================================================


class TrendPoint(BaseModel):
    """A single time-value data point."""

    timestamp: UtcDateTime
    value: float | None


class TrendSeriesSummary(BaseModel):
    """Server-computed summary statistics across non-null points in a series."""

    latest: Optional[float] = None
    average: Optional[float] = None
    min: Optional[float] = None
    max: Optional[float] = None
    total: Optional[float] = None
    delta: Optional[float] = None
    delta_pct: Optional[float] = None
    sample_count: int = 0


class TrendMetricSummary(BaseModel):
    """Inline headline summary displayed inside a chart card header."""

    headline_label: str
    headline_value: Optional[float] = None
    secondary_label: Optional[str] = None
    secondary_value: Optional[float] = None


class TrendDomainKpi(BaseModel):
    """Scannable domain-level KPI card for the top of a metrics domain."""

    id: str
    label: str
    value: Optional[float] = None
    unit: str
    context: Optional[str] = None
    status: Literal["neutral", "good", "warning", "danger", "unavailable"] = "neutral"
    sparkline: list[float | None] = Field(default_factory=list)


class TrendSeries(BaseModel):
    """A named time series containing data points."""

    name: str
    labels: dict[str, str] = Field(default_factory=dict)
    points: list[TrendPoint] = Field(default_factory=list)
    summary: Optional[TrendSeriesSummary] = None


class TrendMetric(BaseModel):
    """A single metric panel containing one or more series."""

    metric_id: str
    title: str
    description: str
    unit: str
    chart_type: str
    tier: Literal["primary", "secondary"] = "primary"
    layout: Literal["wide", "standard"] = "standard"
    summary: Optional[TrendMetricSummary] = None
    has_anomaly: bool = False
    series: list[TrendSeries] = Field(default_factory=list)


class AdminTrendsResponse(BaseModel):
    """Aggregated historical trend metrics from Prometheus."""

    group: str
    range: str
    step_seconds: int
    start_time: UtcDateTime
    end_time: UtcDateTime
    timezone: str = "UTC"
    last_successful_at: Optional[UtcDateTime] = None
    available: bool
    error_message: Optional[str] = None
    kpis: list[TrendDomainKpi] = Field(default_factory=list)
    provider_health: list[ProviderHealthItem] = Field(default_factory=list)
    available_providers: list[AdminProviderOption] = Field(default_factory=list)
    metrics: list[TrendMetric] = Field(default_factory=list)


class GeographicBounds(BaseModel):
    """A geographic extent; west greater than east crosses the dateline."""

    west: float = Field(ge=-180, le=180, allow_inf_nan=False)
    south: float = Field(ge=-90, le=90, allow_inf_nan=False)
    east: float = Field(ge=-180, le=180, allow_inf_nan=False)
    north: float = Field(ge=-90, le=90, allow_inf_nan=False)


class SearchMapSummaryResponse(BaseModel):
    """Counts and initial extent for the entire filtered catalog."""

    total: int = Field(ge=0)
    mappable_total: int = Field(ge=0)
    unmappable_total: int = Field(ge=0)
    bounds: GeographicBounds | None


class SearchMapLocation(BaseModel):
    """One independently actionable mapped catalog location."""

    kind: Literal["location"] = "location"
    cell_id: str
    item: SearchResultResponse


class SearchMapGroup(BaseModel):
    """An explorable bounded group, including exactly overlapping places."""

    kind: Literal["group"] = "group"
    cell_id: str
    count: int = Field(ge=2)
    latitude: float
    longitude: float
    bounds: GeographicBounds


class SearchMapResponse(BaseModel):
    """A complete bounded representation of the filtered visible area."""

    viewport: GeographicBounds
    grid_level: int = Field(ge=1, le=20)
    represented_total: int = Field(ge=0)
    features: list[SearchMapLocation | SearchMapGroup] = Field(max_length=512)


class SearchMapMembersResponse(BaseModel):
    """A keyset page for a selected group and its original viewport."""

    items: list[SearchResultResponse] = Field(max_length=100)
    total: int = Field(ge=0)
    next_cursor: str | None
