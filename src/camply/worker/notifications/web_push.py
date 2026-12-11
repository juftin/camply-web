"""Compatibility imports for the shared Web Push provider."""

from camply.notifications.web_push import (
    VapidKeyPair,
    WebPushDeliveryResult,
    WebPushPermanentError,
    WebPushProvider,
    WebPushTarget,
    WebPushTransientError,
    get_or_create_vapid_keys,
    load_user_web_push_targets,
    prune_and_touch_subscriptions,
)

__all__ = [
    "VapidKeyPair",
    "WebPushDeliveryResult",
    "WebPushPermanentError",
    "WebPushProvider",
    "WebPushTarget",
    "WebPushTransientError",
    "get_or_create_vapid_keys",
    "load_user_web_push_targets",
    "prune_and_touch_subscriptions",
]
