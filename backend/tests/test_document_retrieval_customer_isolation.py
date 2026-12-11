"""SQL-shape tests that prevent cross-customer retrieval."""
from types import SimpleNamespace
from uuid import uuid4

from sqlalchemy.dialects import postgresql

from enterprise_flow_ai_api.services.documents import (
    document_retrieval_service as retrieval,
)


class CapturingDB:
    def __init__(self):
        self.info = {}
    def execute(self, statement, params=None):
        self.statement = statement
        self.params = params
        return SimpleNamespace(all=list)

def _run(monkeypatch, customer_chunk_set_id=None):
    db = CapturingDB()
    monkeypatch.setattr(retrieval, "_require_authorized_human", lambda *args, **kwargs: None)
    # These tests inspect customer-filter SQL only; facility authorization is
    # covered by governance/retrieval authorization tests. Treat this fixture
    # as an organization-wide authorized scope without querying a real Session.
    monkeypatch.setattr(
        retrieval,
        "resolve_authorized_facility_scope",
        lambda *args, **kwargs: None,
    )
    retrieval.retrieve_approved_document_chunks(
        db,
        organization_id=uuid4(),
        membership_id=uuid4(),
        facility_id=None,
        query_embedding=[0.01] * retrieval.EMBEDDING_DIMENSIONS,
        customer_chunk_set_id=customer_chunk_set_id,
    )
    return db.statement.compile(dialect=postgresql.dialect())


def test_unscoped_retrieval_excludes_all_customer_specific_chunk_sets(monkeypatch):
    compiled = _run(monkeypatch)
    sql = str(compiled)
    assert "customer_quality_specifications" in sql
    assert "customer_id IS NOT NULL" in sql
    assert "NOT (EXISTS" in sql


def test_customer_scoped_retrieval_allows_only_selected_customer_chunk_set(monkeypatch):
    selected = uuid4()
    compiled = _run(monkeypatch, selected)
    sql = str(compiled)
    assert "customer_quality_specifications" in sql
    assert "customer_id IS NOT NULL" in sql
    assert " OR " in sql
    assert selected in compiled.params.values()
