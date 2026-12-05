
"""Tests for versioned RAG document governance models."""

from pgvector.sqlalchemy import Vector
from sqlalchemy import CheckConstraint, ForeignKeyConstraint, UniqueConstraint

from enterprise_flow_ai_api.db.session import Base
from enterprise_flow_ai_api.models.documents import (
    Document,
    DocumentChunk,
    DocumentChunkSet,
    DocumentExtraction,
    DocumentRetrievalDecision,
)


def get_table(model):
    return Base.metadata.tables[f"documents.{model.__tablename__}"]


def get_checks(table):
    return {
        constraint.name.removeprefix(f"ck_{table.name}_"): str(
            constraint.sqltext
        )
        for constraint in table.constraints
        if isinstance(constraint, CheckConstraint)
    }

def get_foreign_keys(table):
    return {
        constraint.name: constraint
        for constraint in table.constraints
        if isinstance(constraint, ForeignKeyConstraint)
    }


def get_unique_constraints(table):
    return {
        constraint.name: tuple(constraint.columns.keys())
        for constraint in table.constraints
        if isinstance(constraint, UniqueConstraint)
    }


def test_document_rag_models_are_registered():
    assert DocumentChunkSet.__tablename__ == "document_chunk_sets"
    assert DocumentChunk.__tablename__ == "document_chunks"
    assert DocumentRetrievalDecision.__tablename__ == (
        "document_retrieval_decisions"
    )

    assert get_table(DocumentChunkSet).schema == "documents"
    assert get_table(DocumentChunk).schema == "documents"
    assert get_table(DocumentRetrievalDecision).schema == "documents"


def test_chunk_set_has_tenant_and_source_relationships():
    table = get_table(DocumentChunkSet)
    foreign_keys = get_foreign_keys(table)

    assert "fk_document_chunk_sets_organization" in foreign_keys
    assert "fk_document_chunk_sets_document" in foreign_keys
    assert "fk_document_chunk_sets_version" in foreign_keys
    assert "fk_document_chunk_sets_extraction" in foreign_keys
    assert "fk_document_chunk_sets_document_facility" in foreign_keys

    facility_fk = foreign_keys[
        "fk_document_chunk_sets_document_facility"
    ]

    assert tuple(facility_fk.column_keys) == (
        "organization_id",
        "document_id",
        "facility_id",
    )

    assert tuple(
       element.target_fullname for element in facility_fk.elements
    ) == (
       "documents.documents.organization_id",
       "documents.documents.id",
        "documents.documents.facility_id",
    )


def test_extraction_has_composite_version_identity():
    table = get_table(DocumentExtraction)
    unique_constraints = get_unique_constraints(table)

    assert (
        "organization_id",
        "document_version_id",
        "id",
    ) in unique_constraints.values()


def test_chunk_set_has_lifecycle_and_scope_constraints():
    checks = get_checks(get_table(DocumentChunkSet))

    assert "scope_code_valid" in checks
    assert "status_valid" in checks
    assert "chunk_count_nonnegative" in checks
    assert "embedding_dimensions_positive" in checks
    assert "embedding_task_type_valid" in checks
    assert "chunked_state_consistent" in checks

    assert "MQT_QUALITY" in checks["scope_code_valid"]
    assert "CHUNKED" in checks["status_valid"]


def test_chunk_set_has_idempotency_and_version_uniqueness():
    unique_constraints = get_unique_constraints(
        get_table(DocumentChunkSet)
    )

    assert (
        "organization_id",
        "idempotency_key",
    ) in unique_constraints.values()

    assert (
        "organization_id",
        "document_id",
        "document_version_id",
        "id",
    ) in unique_constraints.values()


def test_chunks_have_provenance_and_integrity_constraints():
    table = get_table(DocumentChunk)
    checks = get_checks(table)
    foreign_keys = get_foreign_keys(table)
    unique_constraints = get_unique_constraints(table)

    assert "chunk_ordinal_nonnegative" in checks
    assert "content_sha256_length" in checks
    assert "page_start_positive" in checks
    assert "page_end_positive" in checks
    assert "page_range_valid" in checks

    assert "fk_document_chunks_chunk_set" in foreign_keys

    assert (
        "organization_id",
        "chunk_set_id",
        "chunk_ordinal",
    ) in unique_constraints.values()


def test_retrieval_decisions_reference_exact_chunk_set():
    table = get_table(DocumentRetrievalDecision)
    foreign_keys = get_foreign_keys(table)

    decision_fk = foreign_keys[
        "fk_document_retrieval_decisions_chunk_set"
    ]

    assert tuple(decision_fk.column_keys) == (
        "organization_id",
        "document_id",
        "document_version_id",
        "chunk_set_id",
    )

    assert tuple(
        element.target_fullname for element in decision_fk.elements
    ) == (
        "documents.document_chunk_sets.organization_id",
        "documents.document_chunk_sets.document_id",
        "documents.document_chunk_sets.document_version_id",
        "documents.document_chunk_sets.id",
    )


def test_retrieval_decisions_enforce_valid_types_and_sequence():
    table = get_table(DocumentRetrievalDecision)
    checks = get_checks(table)
    unique_constraints = get_unique_constraints(table)

    assert "decision_type_valid" in checks
    assert "decision_sequence_positive" in checks

    assert "APPROVED" in checks["decision_type_valid"]
    assert "REVOKED" in checks["decision_type_valid"]

    assert (
        "organization_id",
        "chunk_set_id",
        "decision_sequence",
    ) in unique_constraints.values()


def test_retrieval_decisions_reference_tenant_membership():
    foreign_keys = get_foreign_keys(
        get_table(DocumentRetrievalDecision)
    )

    membership_fk = foreign_keys[
        "fk_document_retrieval_decisions_membership"
    ]

    assert tuple(membership_fk.column_keys) == (
        "organization_id",
        "decided_by_membership_id",
    )

    assert tuple(
        element.target_fullname for element in membership_fk.elements
    ) == (
        "identity.organization_memberships.organization_id",
        "identity.organization_memberships.id",
    )

def test_document_has_composite_facility_identity():
    unique_constraints = get_unique_constraints(get_table(Document))

    assert unique_constraints[
        "uq_documents_org_id_facility"
    ] == (
        "organization_id",
        "id",
        "facility_id",
    )

def test_document_chunk_embedding_is_nullable_768_dimension_vector():
    embedding = get_table(DocumentChunk).c.embedding

    assert isinstance(embedding.type, Vector)
    assert embedding.type.dim == 768
    assert embedding.nullable is True

def test_chunk_set_has_embedding_lifecycle_fields():
    table = get_table(DocumentChunkSet)

    expected_fields = {
        "embedding_status",
        "embedding_started_at",
        "embedding_completed_at",
        "embedding_error_code",
        "embedding_error_message",
        "embedding_attempt_count",
        "embedding_claim_token",
        "embedding_lease_expires_at",
    }

    assert expected_fields.issubset(table.columns.keys())

    assert table.c.embedding_status.nullable is False
    assert table.c.embedding_attempt_count.nullable is False
    assert table.c.embedding_attempt_count.default.arg == 0

    assert table.c.embedding_status.default.arg == "PENDING"
    assert table.c.embedding_status.server_default.arg.text == "'PENDING'"
    assert table.c.embedding_attempt_count.server_default.arg.text == "0"

    for field in (
        "embedding_started_at",
        "embedding_completed_at",
        "embedding_error_code",
        "embedding_error_message",
        "embedding_claim_token",
        "embedding_lease_expires_at",
    ):
        assert table.c[field].nullable is True


def test_chunk_set_has_embedding_lifecycle_constraints():
    checks = get_checks(get_table(DocumentChunkSet))

    assert "embedding_status_valid" in checks
    assert "embedding_attempt_count_nonnegative" in checks
    assert "embedding_claim_consistent" in checks
    assert "embedding_completed_consistent" in checks
    assert "embedding_failed_consistent" in checks

    assert "PROCESSING" in checks["embedding_status_valid"]
    assert "EMBEDDED" in checks["embedding_status_valid"]
    assert "FAILED" in checks["embedding_status_valid"]
    assert "embedding_claim_token" in checks["embedding_claim_consistent"]
    assert "embedding_completed_at" in checks["embedding_completed_consistent"]
    assert "embedding_error_code" in checks["embedding_failed_consistent"]
