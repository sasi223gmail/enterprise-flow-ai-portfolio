"""Tests for OIDC login transaction creation."""

import base64
import hashlib
from datetime import UTC, datetime
from unittest.mock import MagicMock
from uuid import UUID

import pytest
from sqlalchemy.dialects import postgresql
from sqlalchemy.sql import Update

from enterprise_flow_ai_api.core.crypto import (
    hash_token,
)
from enterprise_flow_ai_api.services.identity.oidc_transaction_service import (
    OIDC_TRANSACTION_TTL,
    OIDCTransactionValidationError,
    _browser_lock_key,
    consume_login_transaction,
    create_login_transaction,
)


@pytest.fixture
def db():
    return MagicMock()


@pytest.fixture
def fixed_time():
    return datetime(2026, 11, 25, 12, 0, tzinfo=UTC)


def test_creates_transaction_with_secure_protocol_values(db, fixed_time, monkeypatch):
    monkeypatch.setattr(
        "enterprise_flow_ai_api.services.identity.oidc_transaction_service."
        "encrypt_pkce_verifier",
        lambda value: "test-ciphertext-not-the-original-verifier",
    )

    result = create_login_transaction(
        db,
        browser_binding="test-browser-binding",
        now=fixed_time,
    )

    assert isinstance(result.transaction_id, UUID)
    assert len(result.state) >= 43
    assert len(result.nonce) >= 43
    assert len(result.pkce_verifier) >= 43
    assert result.browser_binding == "test-browser-binding"
    assert result.expires_at == fixed_time + OIDC_TRANSACTION_TTL

    expected_challenge = (
        base64.urlsafe_b64encode(
            hashlib.sha256(result.pkce_verifier.encode("ascii")).digest()
        )
        .rstrip(b"=")
        .decode("ascii")
    )

    assert result.pkce_challenge == expected_challenge


def test_persists_only_hashed_and_encrypted_protocol_values(
    db, fixed_time, monkeypatch
):
    monkeypatch.setattr(
        "enterprise_flow_ai_api.services.identity.oidc_transaction_service."
        "encrypt_pkce_verifier",
        lambda value: "test-ciphertext-not-the-original-verifier",
    )

    result = create_login_transaction(
        db,
        browser_binding="test-browser-binding",
        now=fixed_time,
    )

    transaction = db.add.call_args.args[0]

    assert transaction.browser_binding_hash == hash_token(result.browser_binding)
    assert transaction.state_hash == hash_token(result.state)
    assert transaction.nonce_hash == hash_token(result.nonce)
    assert transaction.pkce_verifier_encrypted == (
        "test-ciphertext-not-the-original-verifier"
    )

    assert result.state not in transaction.state_hash
    assert result.nonce not in transaction.nonce_hash
    assert result.pkce_verifier not in transaction.pkce_verifier_encrypted


def test_serializes_creation_and_supersedes_previous_transaction(
    db, fixed_time, monkeypatch
):
    monkeypatch.setattr(
        "enterprise_flow_ai_api.services.identity.oidc_transaction_service."
        "encrypt_pkce_verifier",
        lambda value: "test-ciphertext-not-the-original-verifier",
    )

    create_login_transaction(
        db,
        browser_binding="test-browser-binding",
        now=fixed_time,
    )

    assert db.execute.call_count == 2

    lock_statement = db.execute.call_args_list[0].args[0]
    assert "pg_advisory_xact_lock" in str(lock_statement)

    supersede_statement = db.execute.call_args_list[1].args[0]
    assert isinstance(supersede_statement, Update)

    compiled = supersede_statement.compile()
    assert compiled.params["status"] == "SUPERSEDED"
    assert compiled.params["completed_at"] == fixed_time


def test_generates_browser_binding_when_missing(db, fixed_time, monkeypatch):
    monkeypatch.setattr(
        "enterprise_flow_ai_api.services.identity.oidc_transaction_service."
        "encrypt_pkce_verifier",
        lambda value: "test-ciphertext-not-the-original-verifier",
    )

    result = create_login_transaction(db, now=fixed_time)

    assert len(result.browser_binding) >= 43


def test_rejects_naive_datetime(db):
    with pytest.raises(ValueError, match="timezone-aware"):
        create_login_transaction(
            db,
            now=datetime(2026, 11, 25, 12, 0),
        )

    db.execute.assert_not_called()


def test_rejects_empty_browser_binding(db, fixed_time):
    with pytest.raises(ValueError, match="Browser binding"):
        create_login_transaction(
            db,
            browser_binding="",
            now=fixed_time,
        )

    db.execute.assert_not_called()


def test_browser_lock_key_is_stable_and_signed():
    first = _browser_lock_key(hash_token("browser-one"))
    second = _browser_lock_key(hash_token("browser-one"))
    different = _browser_lock_key(hash_token("browser-two"))

    assert first == second
    assert first != different
    assert -(2**63) <= first < 2**63


def test_consumes_matching_transaction_atomically(db, fixed_time, monkeypatch):
    transaction_id = UUID("12345678-1234-5678-1234-567812345678")
    db.execute.return_value.one_or_none.return_value = (
        transaction_id,
        hash_token("valid-nonce"),
        "encrypted-verifier",
    )

    monkeypatch.setattr(
        "enterprise_flow_ai_api.services.identity.oidc_transaction_service."
        "decrypt_pkce_verifier",
        lambda value: "decrypted-pkce-verifier",
    )

    result = consume_login_transaction(
        db,
        state="valid-state",
        browser_binding="valid-browser",
        now=fixed_time,
    )

    assert result.transaction_id == transaction_id
    assert result.pkce_verifier == "decrypted-pkce-verifier"
    assert result.consumed_at == fixed_time
    assert result.nonce_hash == hash_token("valid-nonce")
    db.commit.assert_not_called()


def test_consumption_requires_all_security_conditions(db, fixed_time):
    db.execute.return_value.one_or_none.return_value = None

    with pytest.raises(OIDCTransactionValidationError):
        consume_login_transaction(
            db,
            state="wrong-state",
            browser_binding="wrong-browser",
            now=fixed_time,
        )

    statement = db.execute.call_args.args[0]
    sql = str(statement.compile(dialect=postgresql.dialect()))

    assert "state_hash" in sql
    assert "nonce_hash" in sql
    assert "browser_binding_hash" in sql
    assert "status" in sql
    assert "expires_at" in sql
    assert "RETURNING" in sql.upper()


@pytest.mark.parametrize(
    "field,value",
    [
        ("state", ""),
        ("browser_binding", ""),
    ],
)
def test_rejects_empty_transaction_credentials(db, fixed_time, field, value):
    credentials = {
        "state": "valid-state",
        "browser_binding": "valid-browser",
    }
    credentials[field] = value

    with pytest.raises(OIDCTransactionValidationError):
        consume_login_transaction(db, **credentials, now=fixed_time)

    db.execute.assert_not_called()


def test_rejects_naive_consumption_time(db):
    with pytest.raises(OIDCTransactionValidationError):
        consume_login_transaction(
            db,
            state="valid-state",
            browser_binding="valid-browser",
            now=datetime(2026, 11, 25, 12, 0),
        )

    db.execute.assert_not_called()


def test_rejects_missing_or_already_consumed_transaction(db, fixed_time):
    db.execute.return_value.one_or_none.return_value = None

    with pytest.raises(OIDCTransactionValidationError):
        consume_login_transaction(
            db,
            state="replayed-state",
            browser_binding="valid-browser",
            now=fixed_time,
        )
