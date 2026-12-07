"""Orchestration for the versioned document embedding lifecycle."""

from __future__ import annotations

import hashlib
import math
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from enterprise_flow_ai_api.ai.embedding_gateway import EmbeddingGateway
from enterprise_flow_ai_api.db.tenant_context import set_organization_context
from enterprise_flow_ai_api.ai.exceptions import (
    AIConfigurationError,
    AIEmbeddingDimensionError,
    AIEmbeddingError,
    AIProviderError,
    AITimeoutError,
)
from enterprise_flow_ai_api.ai.models import (
    EmbeddingRequest,
    EmbeddingTaskType,
)
from enterprise_flow_ai_api.models.documents.document_rag import (
    DocumentChunk,
    DocumentChunkSet,
)
from enterprise_flow_ai_api.services.documents.document_chunk_set_service import (
    _require_source_eligibility,
)
from enterprise_flow_ai_api.services.documents.document_embedding_persistence_service import (
    DocumentEmbeddingPersistenceConflictError,
    persist_document_chunk_embeddings,
)

DEFAULT_EMBEDDING_LEASE = timedelta(minutes=5)
EMBEDDING_DIMENSIONS = 768


class DocumentEmbeddingError(ValueError):
    """Base error for document embedding lifecycle operations."""


class DocumentEmbeddingNotFoundError(DocumentEmbeddingError):
    """The tenant-scoped chunk set does not exist."""


class DocumentEmbeddingConflictError(DocumentEmbeddingError):
    """The requested embedding lifecycle transition is not valid."""


class DocumentEmbeddingProviderFailureError(DocumentEmbeddingError):
    """The embedding provider returned an error or invalid vector."""


@dataclass(frozen=True, slots=True)
class DocumentEmbeddingResult:
    chunk_set_id: UUID
    status: str
    attempt_count: int
    provider: str | None
    model: str | None
    dimensions: int | None


@dataclass(frozen=True, slots=True)
class _ChunkInput:
    id: UUID
    ordinal: int
    content: str
    content_sha256: str


class DocumentEmbeddingService:
    """Claim, generate, validate, and atomically persist a complete vector set.

    The service uses short-lived synchronous SQLAlchemy sessions for claim,
    lease renewal, and completion. Provider calls happen outside DB transactions.
    """

    def __init__(
        self,
        *,
        session_factory: Callable[[], Session],
        gateway: EmbeddingGateway,
        lease_duration: timedelta = DEFAULT_EMBEDDING_LEASE,
    ) -> None:
        if lease_duration.total_seconds() <= 0:
            raise ValueError("Embedding lease duration must be positive.")
        self._session_factory = session_factory
        self._gateway = gateway
        self._lease_duration = lease_duration

    async def embed_chunk_set(
        self,
        *,
        organization_id: UUID,
        chunk_set_id: UUID,
    ) -> DocumentEmbeddingResult:
        """Embed every chunk sequentially and complete the set as one unit."""
        claim = self._claim(
            organization_id=organization_id,
            chunk_set_id=chunk_set_id,
        )
        if isinstance(claim, DocumentEmbeddingResult):
            return claim

        claim_token = claim
        chunks = self._load_chunks(
            organization_id=organization_id,
            chunk_set_id=chunk_set_id,
            claim_token=claim_token,
        )
        if not chunks:
            raise DocumentEmbeddingConflictError(
                "A chunk set cannot be embedded without persisted chunks."
            )

        vectors: list[tuple[float, ...]] = []
        provider_name: str | None = None
        model_name: str | None = None

        for index, chunk in enumerate(chunks):
            if index:
                self._renew_claim(
                    organization_id=organization_id,
                    chunk_set_id=chunk_set_id,
                    claim_token=claim_token,
                )

            try:
                response = await self._gateway.embed(
                    EmbeddingRequest(
                        text=chunk.content,
                        task_type=EmbeddingTaskType.RETRIEVAL_DOCUMENT,
                    )
                )
                vector = self._validate_response(response)
                if provider_name is None:
                    provider_name = response.provider.strip()
                    model_name = response.model.strip()
                elif (
                    response.provider.strip() != provider_name
                    or response.model.strip() != model_name
                ):
                    raise DocumentEmbeddingProviderFailureError(
                        "The provider or model changed during one embedding run."
                    )
                vectors.append(vector)
            except Exception as exc:
                self._mark_failed(
                    organization_id=organization_id,
                    chunk_set_id=chunk_set_id,
                    claim_token=claim_token,
                    error_code=self._error_code(exc),
                    error_message=self._safe_error_message(exc),
                )
                if isinstance(exc, DocumentEmbeddingError):
                    raise
                raise DocumentEmbeddingProviderFailureError(
                    "The embedding provider request failed."
                ) from exc

        return self._complete(
            organization_id=organization_id,
            chunk_set_id=chunk_set_id,
            claim_token=claim_token,
            chunks=chunks,
            vectors=tuple(vectors),
            provider=provider_name or "",
            model=model_name or "",
        )

    def _claim(
        self,
        *,
        organization_id: UUID,
        chunk_set_id: UUID,
    ) -> UUID | DocumentEmbeddingResult:
        with self._session_factory() as db:
            set_organization_context(db, organization_id)
            chunk_set = self._get_locked_chunk_set(
                db,
                organization_id=organization_id,
                chunk_set_id=chunk_set_id,
            )
            now = datetime.now(UTC)
            if chunk_set.status != "CHUNKED" or chunk_set.chunk_count <= 0:
                raise DocumentEmbeddingConflictError(
                    "Only a completed non-empty chunk set can be embedded."
                )
            _require_source_eligibility(db, chunk_set=chunk_set)

            chunks = self._get_locked_chunks(
                db,
                organization_id=organization_id,
                chunk_set_id=chunk_set_id,
            )
            self._validate_chunk_integrity(chunk_set, chunks)

            if chunk_set.embedding_status == "EMBEDDED":
                if any(chunk.embedding is None for chunk in chunks):
                    raise DocumentEmbeddingConflictError(
                        "The completed embedding set has missing vectors."
                    )
                return self._result(chunk_set)

            if chunk_set.embedding_status == "PROCESSING":
                if (
                    chunk_set.embedding_lease_expires_at is not None
                    and chunk_set.embedding_lease_expires_at > now
                ):
                    raise DocumentEmbeddingConflictError(
                        "Another worker currently owns the embedding claim."
                    )
            elif chunk_set.embedding_status not in {"PENDING", "FAILED"}:
                raise DocumentEmbeddingConflictError(
                    "The embedding lifecycle cannot be claimed from its current state."
                )

            if any(chunk.embedding is not None for chunk in chunks):
                raise DocumentEmbeddingConflictError(
                    "Unexpected partial vector state prevents embedding."
                )

            claim_token = uuid4()
            chunk_set.embedding_status = "PROCESSING"
            chunk_set.embedding_started_at = now
            chunk_set.embedding_completed_at = None
            chunk_set.embedding_error_code = None
            chunk_set.embedding_error_message = None
            chunk_set.embedding_attempt_count += 1
            chunk_set.embedding_claim_token = claim_token
            chunk_set.embedding_lease_expires_at = now + self._lease_duration
            db.commit()
            return claim_token

    def _load_chunks(
        self,
        *,
        organization_id: UUID,
        chunk_set_id: UUID,
        claim_token: UUID,
    ) -> tuple[_ChunkInput, ...]:
        with self._session_factory() as db:
            set_organization_context(db, organization_id)
            chunk_set = self._get_locked_chunk_set(
                db,
                organization_id=organization_id,
                chunk_set_id=chunk_set_id,
            )
            self._require_owned_live_claim(chunk_set, claim_token)
            _require_source_eligibility(db, chunk_set=chunk_set)
            chunks = self._get_locked_chunks(
                db,
                organization_id=organization_id,
                chunk_set_id=chunk_set_id,
            )
            self._validate_chunk_integrity(chunk_set, chunks)
            if any(chunk.embedding is not None for chunk in chunks):
                raise DocumentEmbeddingConflictError(
                    "Unexpected partial vector state prevents embedding."
                )
            return tuple(
                _ChunkInput(
                    id=chunk.id,
                    ordinal=chunk.chunk_ordinal,
                    content=chunk.content,
                    content_sha256=chunk.content_sha256,
                )
                for chunk in chunks
            )

    def _renew_claim(
        self,
        *,
        organization_id: UUID,
        chunk_set_id: UUID,
        claim_token: UUID,
    ) -> None:
        with self._session_factory() as db:
            set_organization_context(db, organization_id)
            chunk_set = self._get_locked_chunk_set(
                db,
                organization_id=organization_id,
                chunk_set_id=chunk_set_id,
            )
            now = datetime.now(UTC)
            self._require_owned_live_claim(chunk_set, claim_token, now=now)
            chunk_set.embedding_lease_expires_at = now + self._lease_duration
            db.commit()

    def _complete(
        self,
        *,
        organization_id: UUID,
        chunk_set_id: UUID,
        claim_token: UUID,
        chunks: tuple[_ChunkInput, ...],
        vectors: tuple[tuple[float, ...], ...],
        provider: str,
        model: str,
    ) -> DocumentEmbeddingResult:
        with self._session_factory() as db:
            set_organization_context(db, organization_id)
            chunk_set = self._get_locked_chunk_set(
                db,
                organization_id=organization_id,
                chunk_set_id=chunk_set_id,
            )
            now = datetime.now(UTC)
            self._require_owned_live_claim(chunk_set, claim_token, now=now)
            _require_source_eligibility(db, chunk_set=chunk_set)
            persisted_chunks = self._get_locked_chunks(
                db,
                organization_id=organization_id,
                chunk_set_id=chunk_set_id,
            )
            self._validate_chunk_integrity(chunk_set, persisted_chunks)

            current_snapshot = tuple(
                (chunk.id, chunk.content_sha256) for chunk in persisted_chunks
            )
            expected_snapshot = tuple(
                (chunk.id, chunk.content_sha256) for chunk in chunks
            )
            if current_snapshot != expected_snapshot:
                raise DocumentEmbeddingConflictError(
                    "The immutable chunk set changed during embedding."
                )

            try:
                persist_document_chunk_embeddings(
                    db,
                    organization_id=organization_id,
                    chunk_set_id=chunk_set_id,
                    claim_token=claim_token,
                    vectors=vectors,
                    provider=provider,
                    model=model,
                    dimensions=EMBEDDING_DIMENSIONS,
                    task_type=EmbeddingTaskType.RETRIEVAL_DOCUMENT.value,
                    now=now,
                )
            except DocumentEmbeddingPersistenceConflictError as exc:
                raise DocumentEmbeddingConflictError(str(exc)) from exc

            db.commit()
            return self._result(chunk_set)

    def _mark_failed(
        self,
        *,
        organization_id: UUID,
        chunk_set_id: UUID,
        claim_token: UUID,
        error_code: str,
        error_message: str,
    ) -> None:
        with self._session_factory() as db:
            set_organization_context(db, organization_id)
            chunk_set = self._get_locked_chunk_set(
                db,
                organization_id=organization_id,
                chunk_set_id=chunk_set_id,
            )
            now = datetime.now(UTC)
            if (
                chunk_set.embedding_status != "PROCESSING"
                or chunk_set.embedding_claim_token != claim_token
            ):
                return
            chunk_set.embedding_status = "FAILED"
            chunk_set.embedding_completed_at = now
            chunk_set.embedding_error_code = error_code
            chunk_set.embedding_error_message = error_message
            chunk_set.embedding_claim_token = None
            chunk_set.embedding_lease_expires_at = None
            db.commit()

    @staticmethod
    def _get_locked_chunk_set(
        db: Session,
        *,
        organization_id: UUID,
        chunk_set_id: UUID,
    ) -> DocumentChunkSet:
        chunk_set = db.scalar(
            select(DocumentChunkSet)
            .where(
                DocumentChunkSet.organization_id == organization_id,
                DocumentChunkSet.id == chunk_set_id,
            )
            .with_for_update()
        )
        if chunk_set is None:
            raise DocumentEmbeddingNotFoundError(
                "The document chunk set was not found."
            )
        return chunk_set

    @staticmethod
    def _get_locked_chunks(
        db: Session,
        *,
        organization_id: UUID,
        chunk_set_id: UUID,
    ) -> list[DocumentChunk]:
        return list(
            db.scalars(
                select(DocumentChunk)
                .where(
                    DocumentChunk.organization_id == organization_id,
                    DocumentChunk.chunk_set_id == chunk_set_id,
                )
                .order_by(DocumentChunk.chunk_ordinal)
                .with_for_update()
            ).all()
        )

    @staticmethod
    def _validate_chunk_integrity(
        chunk_set: DocumentChunkSet,
        chunks: list[DocumentChunk],
    ) -> None:
        if (
            not chunks
            or len(chunks) != chunk_set.chunk_count
            or [chunk.chunk_ordinal for chunk in chunks]
            != list(range(len(chunks)))
        ):
            raise DocumentEmbeddingConflictError(
                "Persisted chunks do not match the completed chunk-set metadata."
            )

        for chunk in chunks:
            actual_hash = hashlib.sha256(
                chunk.content.encode("utf-8")
            ).hexdigest()
            if actual_hash != chunk.content_sha256:
                raise DocumentEmbeddingConflictError(
                    "A persisted chunk failed its content-hash integrity check."
                )

    @staticmethod
    def _require_owned_live_claim(
        chunk_set: DocumentChunkSet,
        claim_token: UUID,
        *,
        now: datetime | None = None,
    ) -> None:
        current_time = now or datetime.now(UTC)
        if (
            chunk_set.embedding_status != "PROCESSING"
            or chunk_set.embedding_claim_token != claim_token
            or chunk_set.embedding_lease_expires_at is None
            or chunk_set.embedding_lease_expires_at <= current_time
        ):
            raise DocumentEmbeddingConflictError(
                "The embedding claim is stale or its lease has expired."
            )

    @staticmethod
    def _validate_response(response: object) -> tuple[float, ...]:
        try:
            values = tuple(float(value) for value in response.values)
            provider = response.provider.strip()
            model = response.model.strip()
            dimensions = response.dimensions
        except (AttributeError, TypeError, ValueError, OverflowError) as exc:
            raise DocumentEmbeddingProviderFailureError(
                "The embedding provider returned an invalid response."
            ) from exc

        if (
            not provider
            or not model
            or len(provider) > 100
            or len(model) > 150
        ):
            raise DocumentEmbeddingProviderFailureError(
                "The embedding provider returned invalid model metadata."
            )
        if dimensions != EMBEDDING_DIMENSIONS or len(values) != EMBEDDING_DIMENSIONS:
            raise AIEmbeddingDimensionError(
                "The embedding provider returned an unexpected vector dimension."
            )
        if not all(math.isfinite(value) for value in values):
            raise AIEmbeddingError(
                "The embedding provider returned non-finite vector values."
            )
        return values

    @staticmethod
    def _error_code(exc: Exception) -> str:
        if isinstance(exc, AITimeoutError):
            return "PROVIDER_TIMEOUT"
        if isinstance(exc, AIEmbeddingDimensionError):
            return "INVALID_DIMENSIONS"
        if isinstance(exc, AIEmbeddingError):
            return "INVALID_VECTOR"
        if isinstance(exc, AIConfigurationError):
            return "PROVIDER_CONFIGURATION"
        if isinstance(exc, AIProviderError):
            return "PROVIDER_FAILURE"
        return "INVALID_PROVIDER_RESPONSE"

    @staticmethod
    def _safe_error_message(exc: Exception) -> str:
        if isinstance(exc, AITimeoutError):
            return "The embedding provider request timed out."
        if isinstance(exc, AIEmbeddingDimensionError):
            return "The embedding provider returned an invalid vector dimension."
        if isinstance(exc, AIEmbeddingError):
            return "The embedding provider returned an invalid vector."
        if isinstance(exc, AIConfigurationError):
            return "The embedding provider is not configured correctly."
        if isinstance(exc, AIProviderError):
            return "The embedding provider request failed."
        return "The embedding provider returned an invalid response."

    @staticmethod
    def _result(chunk_set: DocumentChunkSet) -> DocumentEmbeddingResult:
        return DocumentEmbeddingResult(
            chunk_set_id=chunk_set.id,
            status=chunk_set.embedding_status,
            attempt_count=chunk_set.embedding_attempt_count,
            provider=chunk_set.embedding_provider,
            model=chunk_set.embedding_model,
            dimensions=chunk_set.embedding_dimensions,
        )
