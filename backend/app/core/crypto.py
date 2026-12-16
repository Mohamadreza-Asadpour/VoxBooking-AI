"""Encryption-at-rest for stored provider credentials.

Provider API keys are never persisted in plaintext and never touch the
frontend. This module implements a small ``SecretBox`` on top of Fernet
(AES-128-CBC + HMAC-SHA256 via ``cryptography``):

* The master key comes from ``VOXBOOKING_SECRET_ENCRYPTION_KEY`` (any
  passphrase; stretched with PBKDF2-HMAC-SHA256, 390k iterations).
* Without a configured key, dev/test environments use an explicit,
  clearly-logged development key so local testing still works; **production
  refuses to encrypt/store credentials without a real key** (honest failure).
* Ciphertext format: ``enc:v1:<fernet-token>`` so rotations/versions stay
  detectable in the database.
* Payload size limits guard against nonsense writes.
"""

from __future__ import annotations

import base64
import hashlib
import secrets

from cryptography.fernet import Fernet, InvalidToken

from app.core.logging import get_logger

logger = get_logger(__name__)

CIPHER_PREFIX = "enc:v1:"
_PBKDF2_ITERATIONS = 390_000
_MAX_PLAINTEXT_BYTES = 4096

# Fixed dev key (documented!) — only used when no VOXBOOKING_SECRET_ENCRYPTION_KEY
# is configured AND the environment is not production. Exists so contributors can
# test provider storage locally without extra setup.
DEV_FALLBACK_PASSPHRASE = "voxbooking-dev-only-not-for-production"


class EncryptionKeyMissingError(RuntimeError):
    """Raised when credentials must be stored but no encryption key is set."""


def derive_key(passphrase: str) -> bytes:
    """Stretch a passphrase into a Fernet-compatible 32-byte key."""
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        passphrase.encode("utf-8"),
        b"voxbooking.secretbox.v1",
        _PBKDF2_ITERATIONS,
    )
    return base64.urlsafe_b64encode(digest)


def is_encrypted(value: str | None) -> bool:
    return bool(value) and value.startswith(CIPHER_PREFIX)


class SecretBox:
    """Encrypts/decrypts short secrets with Fernet (authenticated encryption)."""

    def __init__(self, passphrase: str) -> None:
        self._fernet = Fernet(derive_key(passphrase))

    def encrypt(self, plaintext: str) -> str:
        if not plaintext:
            raise ValueError("cannot encrypt an empty secret")
        raw = plaintext.encode("utf-8")
        if len(raw) > _MAX_PLAINTEXT_BYTES:
            raise ValueError("secret exceeds maximum allowed length")
        token = self._fernet.encrypt(raw).decode("ascii")
        return f"{CIPHER_PREFIX}{token}"

    def decrypt(self, ciphertext: str) -> str:
        if not is_encrypted(ciphertext):
            raise ValueError("value is not an encrypted payload")
        token = ciphertext[len(CIPHER_PREFIX):].encode("ascii")
        try:
            return self._fernet.decrypt(token, ttl=None).decode("utf-8")
        except InvalidToken as exc:  # wrong key or corrupted value
            raise ValueError("secret decryption failed (wrong encryption key?)") from exc

    @staticmethod
    def mask(secret: str | None, *, keep_suffix: int = 4) -> str | None:
        """Return a UI-safe preview (``sk-…a1b2``). Never returns the secret."""
        if not secret:
            return None
        clean = secret.strip()
        if len(clean) <= keep_suffix:
            return "•" * len(clean)
        return f"••••{clean[-keep_suffix:]}"


def dev_secret_box() -> SecretBox:
    logger.warning(
        "Using the built-in development encryption key — set VOXBOOKING_SECRET_ENCRYPTION_KEY "
        "before storing real provider credentials."
    )
    return SecretBox(DEV_FALLBACK_PASSPHRASE)


def new_secret_passphrase() -> str:
    """Helper for generating strong keys: ``openssl rand -hex 32`` equivalent."""
    return secrets.token_hex(32)


__all__ = [
    "CIPHER_PREFIX",
    "DEV_FALLBACK_PASSPHRASE",
    "EncryptionKeyMissingError",
    "SecretBox",
    "derive_key",
    "dev_secret_box",
    "is_encrypted",
    "new_secret_passphrase",
]
