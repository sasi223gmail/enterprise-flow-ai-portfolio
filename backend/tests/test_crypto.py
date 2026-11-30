"""Tests for authentication cryptographic utilities."""

import pytest
from cryptography.fernet import Fernet, InvalidToken

from enterprise_flow_ai_api.core.crypto import (
    CryptoConfigurationError,
    decrypt_pkce_verifier,
    encrypt_pkce_verifier,
    generate_opaque_token,
    hash_token,
    verify_token_hash,
)


@pytest.fixture
def encryption_key() -> str:
    return Fernet.generate_key().decode("ascii")


def test_generate_opaque_token_has_sufficient_randomness():
    token = generate_opaque_token()

    assert len(token) >= 43
    assert generate_opaque_token() != token


def test_hash_token_returns_sha256_hex_digest():
    digest = hash_token("sample-token")

    assert len(digest) == 64
    assert digest == hash_token("sample-token")
    assert digest != "sample-token"


def test_verify_token_hash():
    digest = hash_token("sample-token")

    assert verify_token_hash("sample-token", digest) is True
    assert verify_token_hash("different-token", digest) is False
    assert verify_token_hash("", digest) is False


def test_encrypt_and_decrypt_pkce_verifier(encryption_key):
    verifier = "sample-pkce-verifier-value"

    encrypted = encrypt_pkce_verifier(
        verifier,
        key=encryption_key,
    )

    assert encrypted != verifier
    assert verifier not in encrypted
    assert (
        decrypt_pkce_verifier(
            encrypted,
            key=encryption_key,
        )
        == verifier
    )


def test_encrypted_verifier_rejects_tampering(encryption_key):
    encrypted = encrypt_pkce_verifier(
        "sample-pkce-verifier",
        key=encryption_key,
    )
    replacement = "A" if encrypted[-1] != "A" else "B"
    tampered = encrypted[:-1] + replacement

    with pytest.raises(InvalidToken):
        decrypt_pkce_verifier(tampered, key=encryption_key)


def test_encrypted_verifier_rejects_wrong_key(encryption_key):
    encrypted = encrypt_pkce_verifier(
        "sample-pkce-verifier",
        key=encryption_key,
    )
    wrong_key = Fernet.generate_key().decode("ascii")

    with pytest.raises(InvalidToken):
        decrypt_pkce_verifier(encrypted, key=wrong_key)


def test_encryption_requires_configured_key(monkeypatch):
    from enterprise_flow_ai_api.core.config import Settings

    monkeypatch.setattr(
        "enterprise_flow_ai_api.core.crypto.get_settings",
        lambda: Settings(_env_file=None),
    )

    with pytest.raises(CryptoConfigurationError):
        encrypt_pkce_verifier("sample-pkce-verifier")


def test_encryption_rejects_invalid_key():
    with pytest.raises(CryptoConfigurationError):
        encrypt_pkce_verifier(
            "sample-pkce-verifier",
            key="invalid-key",
        )


def test_empty_tokens_are_rejected():
    with pytest.raises(ValueError):
        hash_token("")

    with pytest.raises(ValueError):
        encrypt_pkce_verifier("")

    with pytest.raises(ValueError):
        decrypt_pkce_verifier("")
