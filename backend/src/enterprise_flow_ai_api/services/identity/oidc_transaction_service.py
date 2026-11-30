"""OIDC login transaction creation and lifecycle operations."""

import base64
import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import text, update
from sqlalchemy.orm import Session

from enterprise_flow_ai_api.core.crypto import (
    decrypt_pkce_verifier,
    encrypt_pkce_verifier,
    generate_opaque_token,
    hash_token,
)
from enterprise_flow_ai_api.models.identity.oidc_login_transaction import (
    OIDCLoginTransaction,
)

OIDC_TRANSACTION_TTL = timedelta(minutes=10)


@dataclass(frozen=True, slots=True)
class OIDCLoginTransactionResult:
    """One-time values required to initiate an OIDC authorization request."""

    transaction_id: UUID
    state: str
    nonce: str
    pkce_verifier: str
    pkce_challenge: str
    browser_binding: str
    expires_at: datetime


def _browser_lock_key(browser_binding_hash: str) -> int:
    """Derive a stable signed PostgreSQL advisory-lock key for a browser."""
    digest = hashlib.sha256(
        b"enterprise-flow-ai:oidc-browser-lock:" + browser_binding_hash.encode("ascii")
    ).digest()

    return int.from_bytes(digest[:8], byteorder="big", signed=True)


def _create_pkce_challenge(verifier: str) -> str:
    """Create the RFC 7636 S256 challenge for a PKCE verifier."""
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def create_login_transaction(
    db: Session,
    *,
    browser_binding: str | None = None,
    now: datetime | None = None,
) -> OIDCLoginTransactionResult:
    """Create a pending OIDC transaction and supersede the browser's prior one.

    The caller owns the SQLAlchemy transaction and must commit or roll it back.
    PostgreSQL's transaction-level advisory lock serializes concurrent login
    creation requests for the same browser until that transaction ends.
    """
    transaction_time = now or datetime.now(UTC)

    if transaction_time.tzinfo is None or transaction_time.utcoffset() is None:
        raise ValueError("Transaction time must be timezone-aware.")

    if browser_binding is None:
        binding = generate_opaque_token()
    else:
        binding = browser_binding

    if not binding:
        raise ValueError("Browser binding must not be empty.")

    state = generate_opaque_token()
    nonce = generate_opaque_token()
    verifier = generate_opaque_token()

    binding_hash = hash_token(binding)
    state_hash = hash_token(state)

    # Serialize login creation for this browser. The lock is held until the
    # caller commits or rolls back the surrounding database transaction.
    db.execute(
        text("SELECT pg_advisory_xact_lock(:lock_key)"),
        {"lock_key": _browser_lock_key(binding_hash)},
    )

    # Invalidate the previous pending attempt before inserting its replacement.
    db.execute(
        update(OIDCLoginTransaction)
        .where(
            OIDCLoginTransaction.browser_binding_hash == binding_hash,
            OIDCLoginTransaction.status == "PENDING",
        )
        .values(
            status="SUPERSEDED",
            completed_at=transaction_time,
        )
    )

    expires_at = transaction_time + OIDC_TRANSACTION_TTL

    transaction = OIDCLoginTransaction(
        id=uuid4(),
        browser_binding_hash=binding_hash,
        state_hash=state_hash,
        nonce_hash=hash_token(nonce),
        pkce_verifier_encrypted=encrypt_pkce_verifier(verifier),
        status="PENDING",
        expires_at=expires_at,
    )

    db.add(transaction)
    db.flush()

    return OIDCLoginTransactionResult(
        transaction_id=transaction.id,
        state=state,
        nonce=nonce,
        pkce_verifier=verifier,
        pkce_challenge=_create_pkce_challenge(verifier),
        browser_binding=binding,
        expires_at=expires_at,
    )


class OIDCTransactionValidationError(ValueError):
    """Raised when an OIDC login transaction is invalid or expired."""

    def __init__(self) -> None:
        super().__init__("Invalid or expired OIDC login transaction.")


@dataclass(frozen=True, slots=True)
class OIDCConsumedTransaction:
    transaction_id: UUID
    nonce_hash: str
    pkce_verifier: str
    consumed_at: datetime


def consume_login_transaction(
    db: Session,
    *,
    state: str,
    browser_binding: str,
    now: datetime | None = None,
) -> OIDCConsumedTransaction:
    """Atomically validate and consume a pending OIDC login transaction.

    The caller owns the database transaction and must commit or roll it back.
    A transaction can be consumed only once.
    """
    transaction_time = now or datetime.now(UTC)

    if (
        not state
        or not browser_binding
        or transaction_time.tzinfo is None
        or transaction_time.utcoffset() is None
    ):
        raise OIDCTransactionValidationError()

    statement = (
        update(OIDCLoginTransaction)
        .where(
            OIDCLoginTransaction.state_hash == hash_token(state),
            OIDCLoginTransaction.browser_binding_hash == hash_token(browser_binding),
            OIDCLoginTransaction.status == "PENDING",
            OIDCLoginTransaction.expires_at > transaction_time,
        )
        .values(
            status="CONSUMED",
            completed_at=transaction_time,
        )
        .returning(
            OIDCLoginTransaction.id,
            OIDCLoginTransaction.nonce_hash,
            OIDCLoginTransaction.pkce_verifier_encrypted,
        )
    )

    row = db.execute(statement).one_or_none()

    if row is None:
        raise OIDCTransactionValidationError()

    transaction_id, nonce_hash, encrypted_verifier = row

    # If decryption fails, the caller must roll back the database transaction.
    verifier = decrypt_pkce_verifier(encrypted_verifier)

    return OIDCConsumedTransaction(
        transaction_id=transaction_id,
        nonce_hash=nonce_hash,
        pkce_verifier=verifier,
        consumed_at=transaction_time,
    )
