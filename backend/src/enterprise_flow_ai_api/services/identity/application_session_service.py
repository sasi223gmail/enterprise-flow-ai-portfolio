"""Application session lifecycle and security operations."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import case, update
from sqlalchemy.orm import Session

from enterprise_flow_ai_api.core.config import get_settings
from enterprise_flow_ai_api.core.crypto import (
    generate_opaque_token,
    hash_token,
    verify_token_hash,
)
from enterprise_flow_ai_api.models.identity.application_session import (
    ApplicationSession,
)


class ApplicationSessionError(ValueError):
    """Raised when an application session is invalid or expired."""

    def __init__(self) -> None:
        super().__init__("Invalid or expired application session.")


@dataclass(frozen=True, slots=True)
class CreatedApplicationSession:
    """One-time session credentials returned to the authentication layer."""

    session_id: str
    csrf_token: str
    idle_expires_at: datetime
    absolute_expires_at: datetime


@dataclass(frozen=True, slots=True)
class ValidatedApplicationSession:
    """Authenticated application session context."""

    session_id: UUID
    user_id: UUID
    csrf_token_hash: str
    last_seen_at: datetime
    idle_expires_at: datetime
    absolute_expires_at: datetime


def _require_aware_datetime(value: datetime) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Session time must be timezone-aware.")


def _session_expirations(
    now: datetime,
) -> tuple[datetime, datetime]:
    settings = get_settings()

    absolute_expiry = now + timedelta(hours=settings.session_absolute_timeout_hours)
    idle_expiry = min(
        now + timedelta(minutes=settings.session_idle_timeout_minutes),
        absolute_expiry,
    )

    return idle_expiry, absolute_expiry


def create_application_session(
    db: Session,
    *,
    user_id: UUID,
    now: datetime | None = None,
) -> CreatedApplicationSession:
    """Create a session. The caller owns commit and rollback."""
    session_time = now or datetime.now(UTC)
    _require_aware_datetime(session_time)

    raw_session_id = generate_opaque_token()
    raw_csrf_token = generate_opaque_token()
    idle_expiry, absolute_expiry = _session_expirations(session_time)

    db.add(
        ApplicationSession(
            user_id=user_id,
            session_id_hash=hash_token(raw_session_id),
            csrf_token_hash=hash_token(raw_csrf_token),
            created_at=session_time,
            last_seen_at=session_time,
            idle_expires_at=idle_expiry,
            absolute_expires_at=absolute_expiry,
        )
    )
    db.flush()

    return CreatedApplicationSession(
        session_id=raw_session_id,
        csrf_token=raw_csrf_token,
        idle_expires_at=idle_expiry,
        absolute_expires_at=absolute_expiry,
    )


def validate_application_session(
    db: Session,
    *,
    session_id: str,
    now: datetime | None = None,
) -> ValidatedApplicationSession:
    """Validate and atomically refresh an active session's idle expiry."""
    session_time = now or datetime.now(UTC)
    _require_aware_datetime(session_time)

    if not session_id:
        raise ApplicationSessionError()

    idle_expiry, _ = _session_expirations(session_time)

    statement = (
        update(ApplicationSession)
        .where(
            ApplicationSession.session_id_hash == hash_token(session_id),
            ApplicationSession.revoked_at.is_(None),
            ApplicationSession.idle_expires_at > session_time,
            ApplicationSession.absolute_expires_at > session_time,
        )
        .values(
            last_seen_at=session_time,
            idle_expires_at=case(
                (
                    ApplicationSession.absolute_expires_at <= idle_expiry,
                    ApplicationSession.absolute_expires_at,
                ),
                else_=idle_expiry,
            ),
        )
        .returning(
            ApplicationSession.id,
            ApplicationSession.user_id,
            ApplicationSession.csrf_token_hash,
            ApplicationSession.last_seen_at,
            ApplicationSession.idle_expires_at,
            ApplicationSession.absolute_expires_at,
        )
    )

    row = db.execute(statement).one_or_none()

    if row is None:
        raise ApplicationSessionError()

    return ValidatedApplicationSession(*row)


def verify_application_csrf_token(
    session: ValidatedApplicationSession,
    *,
    csrf_token: str,
) -> bool:
    """Verify a supplied CSRF token against the stored session hash."""
    return verify_token_hash(csrf_token, session.csrf_token_hash)


def revoke_application_session(
    db: Session,
    *,
    session_id: str,
    reason: str = "logout",
    now: datetime | None = None,
) -> bool:
    """Revoke an active session. Repeated revocation is harmless."""
    session_time = now or datetime.now(UTC)
    _require_aware_datetime(session_time)

    if not session_id:
        return False

    if not reason or len(reason) > 100:
        raise ValueError("Revocation reason must contain 1–100 characters.")

    statement = (
        update(ApplicationSession)
        .where(
            ApplicationSession.session_id_hash == hash_token(session_id),
            ApplicationSession.revoked_at.is_(None),
        )
        .values(
            revoked_at=session_time,
            revocation_reason=reason,
        )
        .returning(ApplicationSession.id)
    )

    return db.execute(statement).one_or_none() is not None


def rotate_application_session(
    db: Session,
    *,
    session_id: str,
    now: datetime | None = None,
) -> CreatedApplicationSession:
    """Revoke the old active session and issue new credentials atomically."""
    session_time = now or datetime.now(UTC)
    _require_aware_datetime(session_time)

    if not session_id:
        raise ApplicationSessionError()

    statement = (
        update(ApplicationSession)
        .where(
            ApplicationSession.session_id_hash == hash_token(session_id),
            ApplicationSession.revoked_at.is_(None),
            ApplicationSession.idle_expires_at > session_time,
            ApplicationSession.absolute_expires_at > session_time,
        )
        .values(
            revoked_at=session_time,
            revocation_reason="rotation",
        )
        .returning(ApplicationSession.user_id)
    )

    row = db.execute(statement).one_or_none()

    if row is None:
        raise ApplicationSessionError()

    # The caller must roll back if creation fails after revocation.
    return create_application_session(
        db,
        user_id=row[0],
        now=session_time,
    )
