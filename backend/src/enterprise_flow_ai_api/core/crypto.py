"""Cryptographic utilities for authentication and session security."""

import hashlib
import hmac
import secrets

from cryptography.fernet import Fernet

from enterprise_flow_ai_api.core.config import get_settings


class CryptoConfigurationError(RuntimeError):
    """Raised when required cryptographic configuration is invalid."""


def generate_opaque_token() -> str:
    """Generate a URL-safe token containing 256 bits of randomness."""
    return secrets.token_urlsafe(32)


def hash_token(value: str) -> str:
    """Return the SHA-256 hexadecimal digest of a non-empty token."""
    if not value:
        raise ValueError("Token must not be empty.")

    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def verify_token_hash(value: str, expected_hash: str) -> bool:
    """Compare a token with its stored hash using constant-time comparison."""
    if not value or not expected_hash:
        return False

    return hmac.compare_digest(hash_token(value), expected_hash)


def _get_fernet(key: str | None = None) -> Fernet:
    """Build a Fernet cipher from an explicitly supplied or configured key."""
    if key is None:
        key = get_settings().oidc_encryption_key.get_secret_value()

    if not key:
        raise CryptoConfigurationError(
            "OIDC_ENCRYPTION_KEY is required for PKCE verifier encryption."
        )

    try:
        return Fernet(key.encode("ascii"))
    except (ValueError, UnicodeEncodeError) as exc:
        raise CryptoConfigurationError(
            "OIDC_ENCRYPTION_KEY must be a valid Fernet key."
        ) from exc


def encrypt_pkce_verifier(
    verifier: str,
    *,
    key: str | None = None,
) -> str:
    """Encrypt a PKCE verifier using authenticated encryption."""
    if not verifier:
        raise ValueError("PKCE verifier must not be empty.")

    encrypted = _get_fernet(key).encrypt(verifier.encode("utf-8"))
    return encrypted.decode("ascii")


def decrypt_pkce_verifier(
    encrypted_verifier: str,
    *,
    key: str | None = None,
) -> str:
    """Authenticate and decrypt a previously encrypted PKCE verifier."""
    if not encrypted_verifier:
        raise ValueError("Encrypted PKCE verifier must not be empty.")

    decrypted = _get_fernet(key).decrypt(encrypted_verifier.encode("ascii"))
    return decrypted.decode("utf-8")
