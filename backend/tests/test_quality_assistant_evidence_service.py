"""Tests for batch-scoped, governed COA evidence selection."""
from types import SimpleNamespace
from uuid import uuid4

from sqlalchemy.dialects import postgresql

from enterprise_flow_ai_api.services.mqt import (
    quality_assistant_evidence_service as evidence,
)


class CapturingDB:
    def scalars(self, statement):
        self.statement = statement
        return SimpleNamespace(all=list)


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



def test_extracts_sample_and_batch_numbers_from_question():
    sample, batch = evidence.extract_quality_context_identifiers(
        "Explain SMP-BAT-2026-000125-001 in batch BAT-2026-000125."
    )
    assert sample == "SMP-BAT-2026-000125-001"
    assert batch == "BAT-2026-000125"


def test_rejects_multiple_sample_or_batch_identifiers():
    import pytest

    with pytest.raises(ValueError, match="one sample and one batch"):
        evidence.extract_quality_context_identifiers(
            "Compare SMP-BAT-2026-000125-001 and SMP-BAT-2026-000126-001."
        )


def test_identifier_extraction_normalizes_case_before_ambiguity_check():
    sample, batch = evidence.extract_quality_context_identifiers(
        "Review smp-bat-2026-000125-001 and SMP-BAT-2026-000125-001 "
        "for batch bat-2026-000125 and BAT-2026-000125."
    )
    assert sample == "SMP-BAT-2026-000125-001"
    assert batch == "BAT-2026-000125"


def test_sample_identifier_does_not_create_an_implicit_batch_context():
    sample, batch = evidence.extract_quality_context_identifiers(
        "Please investigate SMP-BAT-2026-000125-001."
    )
    assert sample == "SMP-BAT-2026-000125-001"
    assert batch is None
