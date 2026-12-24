"""Optional authenticated encryption at rest for per-user notification tokens."""

from __future__ import annotations

from pathlib import Path
from typing import ClassVar

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

try:
    from cryptography.fernet import Fernet, InvalidToken

    _HAS_CRYPTOGRAPHY = True
except ModuleNotFoundError as exc:  # pragma: no cover - exercised in base-only wheel
    if exc.name != "cryptography":
        raise
    _HAS_CRYPTOGRAPHY = False

# Versioned prefix marking encrypted notification tokens stored in the database.
ENCRYPTED_PREFIX = "enc:v1:"


def _require_cryptography() -> None:
    """Ensure the optional ``cryptography`` dependency is available before crypto use."""
    if not _HAS_CRYPTOGRAPHY:
        raise RuntimeError(
            "Notification token encryption requires installing 'camply-web[server]' "
            "or 'camply-web[distributed]'."
        )


def _validate_fernet_key(
    raw: str | bytes, *, source: str = "CAMPLY_ENCRYPTION_KEY"
) -> bytes:
    """Validate and normalize a URL-safe base64-encoded 32-byte Fernet key."""
    _require_cryptography()
    key_bytes = raw.encode("ascii") if isinstance(raw, str) else raw
    try:
        Fernet(key_bytes)
    except Exception as exc:
        raise ValueError(
            f"{source} must be a valid URL-safe base64-encoded 32-byte Fernet key"
        ) from exc
    return key_bytes


class EncryptionConfig(BaseSettings):
    """Optional encryption key read from ``CAMPLY_ENCRYPTION_KEY`` or ``CAMPLY_ENCRYPTION_KEY_FILE``."""

    model_config: ClassVar[SettingsConfigDict] = SettingsConfigDict(
        env_prefix="CAMPLY_",
        case_sensitive=False,
    )

    encryption_key: str | None = Field(default=None, repr=False)
    """Optional URL-safe base64-encoded 32-byte Fernet key for encrypting stored tokens."""

    encryption_key_file: str | None = Field(default=None, repr=False)
    """Optional path to a file containing a URL-safe base64-encoded 32-byte Fernet key."""

    @field_validator("encryption_key", "encryption_key_file", mode="before")
    @classmethod
    def empty_to_none(cls, value: str | None) -> str | None:
        """Treat blank environment variables as unset."""
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value

    def resolve_key(self) -> bytes | None:
        """Resolve the configured Fernet key from env var or file, or return ``None``."""
        if self.encryption_key is not None and self.encryption_key_file is not None:
            raise ValueError(
                "Set only one of CAMPLY_ENCRYPTION_KEY or CAMPLY_ENCRYPTION_KEY_FILE, not both"
            )
        if self.encryption_key is not None:
            return _validate_fernet_key(
                self.encryption_key, source="CAMPLY_ENCRYPTION_KEY"
            )
        if self.encryption_key_file is not None:
            path = Path(self.encryption_key_file)
            try:
                raw = path.read_text(encoding="utf-8").strip()
            except OSError as exc:
                raise ValueError(
                    f"Unable to read CAMPLY_ENCRYPTION_KEY_FILE: {exc}"
                ) from exc
            if not raw:
                raise ValueError("CAMPLY_ENCRYPTION_KEY_FILE is empty")
            return _validate_fernet_key(raw, source="CAMPLY_ENCRYPTION_KEY_FILE")
        return None


encryption_config = EncryptionConfig()


def generate_encryption_key() -> str:
    """Generate a fresh URL-safe base64-encoded 32-byte Fernet key."""
    _require_cryptography()
    return Fernet.generate_key().decode("ascii")


def is_encrypted_token(value: str | None) -> bool:
    """Return True when ``value`` carries the versioned ciphertext prefix."""
    return bool(value and value.startswith(ENCRYPTED_PREFIX))


def has_token(value: str | None) -> bool:
    """Return True when a stored token column holds a non-empty value."""
    return bool(value and value.strip())


def encrypt_token(plaintext: str | None, key: str | bytes) -> str | None:
    """
    Encrypt a plaintext notification token with authenticated Fernet encryption.

    Empty or whitespace-only values normalize to ``None``. Values that already
    carry the ``enc:v1:`` prefix are returned unchanged to avoid double encryption.
    """
    if plaintext is None or not plaintext.strip():
        return None
    if plaintext.startswith(ENCRYPTED_PREFIX):
        return plaintext
    fernet = Fernet(_validate_fernet_key(key))
    ciphertext = fernet.encrypt(plaintext.encode("utf-8")).decode("ascii")
    return f"{ENCRYPTED_PREFIX}{ciphertext}"


def decrypt_token(stored: str | None, key: str | bytes) -> str | None:
    """
    Decrypt a stored notification token.

    Legacy plaintext values (without the ``enc:v1:`` prefix) are returned as-is.
    """
    if stored is None or not stored.strip():
        return None
    if not stored.startswith(ENCRYPTED_PREFIX):
        return stored
    fernet = Fernet(_validate_fernet_key(key))
    ciphertext = stored.removeprefix(ENCRYPTED_PREFIX).encode("ascii")
    try:
        return fernet.decrypt(ciphertext).decode("utf-8")
    except (InvalidToken, UnicodeDecodeError) as exc:
        raise ValueError("Failed to decrypt stored notification token") from exc


def encrypt_notification_token(
    value: str | None,
    *,
    config: EncryptionConfig | None = None,
) -> str | None:
    """
    Encrypt a notification token when ``CAMPLY_ENCRYPTION_KEY`` or
    ``CAMPLY_ENCRYPTION_KEY_FILE`` is configured.

    When unset, returns non-empty plaintext values unchanged without warning.
    Empty or whitespace-only values normalize to ``None``.
    """
    if value is None or not value.strip():
        return None
    if value.startswith(ENCRYPTED_PREFIX):
        return value
    cfg = config or encryption_config
    key = cfg.resolve_key()
    if key is None:
        return value
    return encrypt_token(value, key)


def decrypt_notification_token(
    value: str | None,
    *,
    config: EncryptionConfig | None = None,
) -> str | None:
    """
    Decrypt a stored notification token when it carries the ``enc:v1:`` prefix.

    Plaintext values pass through unchanged. Raises ``ValueError`` if an
    encrypted value is encountered without ``CAMPLY_ENCRYPTION_KEY`` or
    ``CAMPLY_ENCRYPTION_KEY_FILE`` set.
    """
    if value is None or not value.strip():
        return None
    if not value.startswith(ENCRYPTED_PREFIX):
        return value
    cfg = config or encryption_config
    key = cfg.resolve_key()
    if key is None:
        raise ValueError(
            "CAMPLY_ENCRYPTION_KEY or CAMPLY_ENCRYPTION_KEY_FILE is required "
            "to decrypt stored notification tokens"
        )
    return decrypt_token(value, key)
