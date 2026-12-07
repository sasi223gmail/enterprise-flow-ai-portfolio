"""Tests for authorization-aware approved-document retrieval."""

from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from sqlalchemy.dialects import postgresql

from enterprise_flow_ai_api.core.permission_catalog import DOCUMENTS_RAG_RETRIEVE
from enterprise_flow_ai_api.services.documents import (
    document_retrieval_service as retrieval,
)


def test_retrieval_requires_human_retrieval_permission(monkeypatch):
    db = MagicMock()
    membership = SimpleNamespace(id=uuid4())
    calls = []

    def authorize(*args, **kwargs):
        calls.append(kwargs)
        return membership

    facility_id = uuid4()
    monkeypatch.setattr(retrieval, "resolve_authorized_facility_scope", lambda *args, **kwargs: frozenset({facility_id}))
    monkeypatch.setattr(retrieval, "_require_authorized_human", authorize)
    db.execute.return_value.all.return_value = []

    results = retrieval.retrieve_approved_document_chunks(
        db,
        organization_id=uuid4(),
        membership_id=membership.id,
        facility_id=facility_id,
        query_embedding=[0.01] * 768,
    )

    assert results == []
    assert calls[0]["permission_code"] == DOCUMENTS_RAG_RETRIEVE.code
    assert calls[0]["facility_id"] is not None


def test_retrieval_query_filters_to_latest_approved_decision(monkeypatch):
    db = MagicMock()
    monkeypatch.setattr(retrieval, "resolve_authorized_facility_scope", lambda *args, **kwargs: None)
    monkeypatch.setattr(
        retrieval,
        "_require_authorized_human",
        lambda *args, **kwargs: SimpleNamespace(id=uuid4()),
    )
    db.execute.return_value.all.return_value = []

    retrieval.retrieve_approved_document_chunks(
        db,
        organization_id=uuid4(),
        membership_id=uuid4(),
        facility_id=None,
        query_embedding=[0.02] * 768,
    )

    statement = db.execute.call_args.args[0]
    sql = str(statement.compile(dialect=postgresql.dialect()))
    assert "document_retrieval_decisions.decision_sequence" in sql
    assert "document_retrieval_decisions.decision_type" in sql
    assert "documents.document_chunk_sets.embedding_status" in sql
    assert "documents.documents.status" in sql
    assert "documents.document_versions.status" in sql
    assert "documents.document_extractions.status" in sql
    assert "documents.document_chunks.embedding IS NOT NULL" in sql


def test_retrieval_includes_shared_and_requested_facility_documents(monkeypatch):
    db = MagicMock()
    facility_id = uuid4()
    monkeypatch.setattr(
        retrieval,
        "resolve_authorized_facility_scope",
        lambda *args, **kwargs: frozenset({facility_id}),
    )
    monkeypatch.setattr(
        retrieval,
        "_require_authorized_human",
        lambda *args, **kwargs: SimpleNamespace(id=uuid4()),
    )
    db.execute.return_value.all.return_value = []

    retrieval.retrieve_approved_document_chunks(
        db,
        organization_id=uuid4(),
        membership_id=uuid4(),
        facility_id=facility_id,
        query_embedding=[0.03] * 768,
    )

    statement = db.execute.call_args.args[0]
    sql = str(statement.compile(dialect=postgresql.dialect()))
    assert "documents.document_chunk_sets.facility_id IS NULL" in sql
    assert "documents.document_chunk_sets.facility_id =" in sql



def test_unscoped_retrieval_filters_shared_and_authorized_facilities(monkeypatch):
    db = MagicMock()
    allowed = frozenset({uuid4(), uuid4()})
    monkeypatch.setattr(
        retrieval, "resolve_authorized_facility_scope",
        lambda *args, **kwargs: allowed,
    )
    db.execute.return_value.all.return_value = []
    retrieval.retrieve_approved_document_chunks(
        db, organization_id=uuid4(), membership_id=uuid4(), facility_id=None,
        query_embedding=[0.05] * 768,
    )
    sql = str(db.execute.call_args.args[0].compile(dialect=postgresql.dialect()))
    assert "documents.document_chunk_sets.facility_id IS NULL" in sql
    assert "documents.document_chunk_sets.facility_id IN" in sql


@pytest.mark.parametrize(
    ("vector", "limit", "message"),
    [
        ([0.1] * 767, 8, "exactly 768 dimensions"),
        ([float("nan")] + [0.1] * 767, 8, "finite numbers"),
        ([0.1] * 768, 0, "between 1 and 50"),
        ([0.1] * 768, 51, "between 1 and 50"),
    ],
)
def test_retrieval_rejects_invalid_query_before_database_access(
    vector, limit, message
):
    db = MagicMock()

    with pytest.raises(retrieval.DocumentRetrievalInputError, match=message):
        retrieval.retrieve_approved_document_chunks(
            db,
            organization_id=uuid4(),
            membership_id=uuid4(),
            facility_id=None,
            query_embedding=vector,
            limit=limit,
        )

    db.execute.assert_not_called()



def test_retrieval_excludes_superseded_document_versions(monkeypatch):
    db = MagicMock()
    monkeypatch.setattr(retrieval, "resolve_authorized_facility_scope", lambda *args, **kwargs: None)
    monkeypatch.setattr(
        retrieval,
        "_require_authorized_human",
        lambda *args, **kwargs: SimpleNamespace(id=uuid4()),
    )
    db.execute.return_value.all.return_value = []

    retrieval.retrieve_approved_document_chunks(
        db,
        organization_id=uuid4(),
        membership_id=uuid4(),
        facility_id=None,
        query_embedding=[0.04] * 768,
    )

    statement = db.execute.call_args.args[0]
    sql = str(statement.compile(dialect=postgresql.dialect()))
    assert "max(documents.document_versions.version_number)" in sql


def test_unscoped_retrieval_includes_every_authorized_facility_and_no_others(monkeypatch):
    db = MagicMock()
    allowed_facilities = {uuid4(), uuid4(), uuid4()}
    unauthorized_facility = uuid4()
    monkeypatch.setattr(
        retrieval,
        "resolve_authorized_facility_scope",
        lambda *args, **kwargs: frozenset(allowed_facilities),
    )
    monkeypatch.setattr(
        retrieval,
        "_require_authorized_human",
        lambda *args, **kwargs: SimpleNamespace(id=uuid4()),
    )
    db.execute.return_value.all.return_value = []

    retrieval.retrieve_approved_document_chunks(
        db,
        organization_id=uuid4(),
        membership_id=uuid4(),
        facility_id=None,
        query_embedding=[0.06] * 768,
    )

    compiled = db.execute.call_args.args[0].compile(
        dialect=postgresql.dialect(),
        compile_kwargs={"render_postcompile": True},
    )
    assert "documents.document_chunk_sets.facility_id IS NULL" in str(compiled)
    assert "documents.document_chunk_sets.facility_id IN" in str(compiled)
    bound_values = tuple(compiled.params.values())
    assert all(
        any(value == facility_id for value in bound_values)
        for facility_id in allowed_facilities
    )
    assert not any(value == unauthorized_facility for value in bound_values)


def test_operational_retrieval_is_limited_to_selected_facility_and_org_documents(monkeypatch):
    db = MagicMock()
    selected_facility = uuid4()
    another_authorized_facility = uuid4()
    monkeypatch.setattr(
        retrieval,
        "resolve_authorized_facility_scope",
        lambda *args, **kwargs: frozenset(
            {selected_facility, another_authorized_facility}
        ),
    )
    authorize = MagicMock(return_value=SimpleNamespace(id=uuid4()))
    monkeypatch.setattr(retrieval, "_require_authorized_human", authorize)
    db.execute.return_value.all.return_value = []

    retrieval.retrieve_approved_document_chunks(
        db,
        organization_id=uuid4(),
        membership_id=uuid4(),
        facility_id=selected_facility,
        query_embedding=[0.07] * 768,
    )

    authorize.assert_called_once()
    compiled = db.execute.call_args.args[0].compile(
        dialect=postgresql.dialect(),
        compile_kwargs={"render_postcompile": True},
    )
    sql = str(compiled)
    assert "documents.document_chunk_sets.facility_id IS NULL" in sql
    assert "documents.document_chunk_sets.facility_id =" in sql
    bound_values = tuple(compiled.params.values())
    assert any(value == selected_facility for value in bound_values)
    assert not any(value == another_authorized_facility for value in bound_values)

def test_operational_retrieval_rejects_facility_outside_intersected_permission_scope(monkeypatch):
    db = MagicMock()
    requested_facility = uuid4()
    quality_authorized_facility = uuid4()
    monkeypatch.setattr(
        retrieval,
        "resolve_authorized_facility_scope",
        lambda *args, **kwargs: frozenset({quality_authorized_facility}),
    )
    authorize = MagicMock()
    monkeypatch.setattr(retrieval, "_require_authorized_human", authorize)

    with pytest.raises(
        retrieval.DocumentRetrievalGovernanceAuthorizationError,
        match="across all required permissions",
    ):
        retrieval.retrieve_approved_document_chunks(
            db,
            organization_id=uuid4(),
            membership_id=uuid4(),
            facility_id=requested_facility,
            query_embedding=[0.08] * 768,
            authorization_permission_codes=(
                "quality.inspections.read",
                DOCUMENTS_RAG_RETRIEVE.code,
            ),
        )

    authorize.assert_not_called()
    # The tenant context is set before scoped permission queries; no retrieval
    # query is issued after the facility authorization check fails.
    assert db.execute.call_count == 1
    assert "set_config" in str(db.execute.call_args.args[0])


def test_empty_intersected_scope_allows_only_organization_level_documents(monkeypatch):
    db = MagicMock()
    monkeypatch.setattr(
        retrieval,
        "resolve_authorized_facility_scope",
        lambda *args, **kwargs: frozenset(),
    )
    db.execute.return_value.all.return_value = []

    retrieval.retrieve_approved_document_chunks(
        db,
        organization_id=uuid4(),
        membership_id=uuid4(),
        facility_id=None,
        query_embedding=[0.09] * 768,
        authorization_permission_codes=(
            "quality.inspections.read",
            DOCUMENTS_RAG_RETRIEVE.code,
        ),
    )

    sql = str(
        db.execute.call_args.args[0].compile(dialect=postgresql.dialect())
    )
    assert "documents.document_chunk_sets.facility_id IS NULL" in sql
    assert "documents.document_chunk_sets.facility_id IN" not in sql

