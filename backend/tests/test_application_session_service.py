"""Tests for application session lifecycle operations."""

from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock
from uuid import UUID

import pytest
from sqlalchemy.dialects import postgresql

from enterprise_flow_ai_api.core.config import Settings
from enterprise_flow_ai_api.core.crypto import hash_token
from enterprise_flow_ai_api.models.identity.application_session import (
    ApplicationSession,
)
from enterprise_flow_ai_api.services.identity import (
    application_session_service as service,
)


@pytest.fixture
def db():
    return MagicMock()


@pytest.fixture
def fixed_time():
    return datetime(2026, 11, 25, 12, 0, tzinfo=UTC)


@pytest.fixture
def settings(monkeypatch):
    configured = Settings(
        _env_file=None,
        session_idle_timeout_minutes=15,
        session_absolute_timeout_hours=8,
    )
    monkeypatch.setattr(service, "get_settings", lambda: configured)
    return configured


def test_create_session_stores_only_token_hashes(db, fixed_time, settings, monkeypatch):
    user_id = UUID("12345678-1234-5678-1234-567812345678")

    monkeypatch.setattr(
        service,
        "generate_opaque_token",
        iter(["raw-session-token", "raw-csrf-token"]).__next__,
    )

    result = service.create_application_session(db, user_id=user_id, now=fixed_time)

    stored = db.add.call_args.args[0]

    assert isinstance(stored, ApplicationSession)
    assert stored.user_id == user_id
    assert stored.session_id_hash == hash_token("raw-session-token")
    assert stored.csrf_token_hash == hash_token("raw-csrf-token")
    assert stored.session_id_hash != "raw-session-token"
    assert stored.csrf_token_hash != "raw-csrf-token"
    assert result.session_id == "raw-session-token"
    assert result.csrf_token == "raw-csrf-token"
    assert result.idle_expires_at == fixed_time + timedelta(minutes=15)
    assert result.absolute_expires_at == fixed_time + timedelta(hours=8)
    db.commit.assert_not_called()


def test_validate_session_refreshes_idle_expiry(db, fixed_time, settings):
    session_uuid = UUID("12345678-1234-5678-1234-567812345678")
    user_uuid = UUID("87654321-4321-8765-4321-876543218765")
    csrf_hash = hash_token("csrf-token")

    db.execute.return_value.one_or_none.return_value = (
        session_uuid,
        user_uuid,
        csrf_hash,
        fixed_time,
        fixed_time + timedelta(minutes=15),
        fixed_time + timedelta(hours=8),
    )

    result = service.validate_application_session(
        db, session_id="raw-session-token", now=fixed_time
    )

    assert result.session_id == session_uuid
    assert result.user_id == user_uuid
    assert result.csrf_token_hash == csrf_hash

    statement = db.execute.call_args.args[0]
    sql = str(statement.compile(dialect=postgresql.dialect()))

    assert "session_id_hash" in sql
    assert "revoked_at" in sql
    assert "idle_expires_at" in sql
    assert "absolute_expires_at" in sql
    assert "RETURNING" in sql.upper()
    db.commit.assert_not_called()


def test_rejects_invalid_or_expired_session(db, fixed_time, settings):
    db.execute.return_value.one_or_none.return_value = None

    with pytest.raises(service.ApplicationSessionError):
        service.validate_application_session(
            db, session_id="expired-session", now=fixed_time
        )


def test_rejects_empty_session_id(db, fixed_time):
    with pytest.raises(service.ApplicationSessionError):
        service.validate_application_session(db, session_id="", now=fixed_time)

    db.execute.assert_not_called()


def test_rejects_naive_session_time(db):
    with pytest.raises(ValueError, match="timezone-aware"):
        service.create_application_session(
            db,
            user_id=UUID("12345678-1234-5678-1234-567812345678"),
            now=datetime(2026, 11, 25, 12, 0),
        )

    db.add.assert_not_called()


def test_csrf_token_verification(db, fixed_time, settings):
    session = service.ValidatedApplicationSession(
        session_id=UUID("12345678-1234-5678-1234-567812345678"),
        user_id=UUID("87654321-4321-8765-4321-876543218765"),
        csrf_token_hash=hash_token("correct-csrf"),
        last_seen_at=fixed_time,
        idle_expires_at=fixed_time + timedelta(minutes=15),
        absolute_expires_at=fixed_time + timedelta(hours=8),
    )

    assert service.verify_application_csrf_token(session, csrf_token="correct-csrf")
    assert not service.verify_application_csrf_token(session, csrf_token="wrong-csrf")


def test_revoke_session_is_idempotent(db, fixed_time):
    db.execute.return_value.one_or_none.return_value = None

    result = service.revoke_application_session(
        db,
        session_id="already-revoked-session",
        now=fixed_time,
    )

    assert result is False
    statement = db.execute.call_args.args[0]
    sql = str(statement.compile(dialect=postgresql.dialect()))
    assert "revoked_at" in sql
    assert "session_id_hash" in sql


def test_rotate_revokes_old_session_and_creates_new_one(
    db, fixed_time, settings, monkeypatch
):
    user_id = UUID("12345678-1234-5678-1234-567812345678")
    db.execute.return_value.one_or_none.return_value = (user_id,)

    monkeypatch.setattr(
        service,
        "generate_opaque_token",
        iter(["new-session-token", "new-csrf-token"]).__next__,
    )

    result = service.rotate_application_session(
        db,
        session_id="old-session-token",
        now=fixed_time,
    )

    statement = db.execute.call_args.args[0]
    sql = str(statement.compile(dialect=postgresql.dialect()))

    assert "revoked_at" in sql
    assert "idle_expires_at" in sql
    assert "absolute_expires_at" in sql
    assert result.session_id == "new-session-token"
    assert result.csrf_token == "new-csrf-token"
    assert db.add.call_args.args[0].user_id == user_id
    db.commit.assert_not_called()


def test_rotate_rejects_invalid_old_session(db, fixed_time):
    db.execute.return_value.one_or_none.return_value = None

    with pytest.raises(service.ApplicationSessionError):
        service.rotate_application_session(
            db,
            session_id="invalid-session",
            now=fixed_time,
        )

    db.add.assert_not_called()
