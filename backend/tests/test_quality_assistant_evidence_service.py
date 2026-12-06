"""Tests for batch-scoped, governed COA evidence selection."""
from types import SimpleNamespace
from uuid import uuid4

from sqlalchemy.dialects import postgresql

from enterprise_flow_ai_api.services.mqt import quality_assistant_evidence_service as evidence


class CapturingDB:
    def scalars(self, statement):
        self.statement = statement
        return SimpleNamespace(all=lambda: [])


def test_coa_lookup_is_batch_scoped_and_requires_latest_approval():
    db = CapturingDB()
    batch = SimpleNamespace(id=uuid4(), facility_id=uuid4())
    result = evidence._approved_coa_chunk_sets(
        db, organization_id=uuid4(), batch=batch
    )
    sql = str(db.statement.compile(dialect=postgresql.dialect()))
    assert result == ()
    assert "document_production_batches" in sql
    assert "production_batch_reference_id" in sql
    assert "purpose" in sql
    assert "COA" in str(db.statement.compile(
        dialect=postgresql.dialect(),
        compile_kwargs={"literal_binds": True},
    ))
    assert "APPROVED" in str(db.statement.compile(
        dialect=postgresql.dialect(),
        compile_kwargs={"literal_binds": True},
    ))
    assert "EMBEDDED" in str(db.statement.compile(
        dialect=postgresql.dialect(),
        compile_kwargs={"literal_binds": True},
    ))
