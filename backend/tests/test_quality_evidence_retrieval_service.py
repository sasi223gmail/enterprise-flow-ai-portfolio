"""Bounded input tests for MQT approved-evidence retrieval."""
import asyncio
import pytest
from enterprise_flow_ai_api.services.documents.quality_evidence_retrieval_service import QualityEvidenceRetrievalError, search_approved_quality_evidence

@pytest.mark.asyncio
@pytest.mark.parametrize("query", ["", " ", "x" * 1201])
def test_retrieval_rejects_empty_or_oversized_queries(query: str) -> None:
    with pytest.raises(QualityEvidenceRetrievalError):
        asyncio.run(search_approved_quality_evidence(None, organization_id=None, facility_id=None, query=query))

@pytest.mark.asyncio
def test_retrieval_rejects_unbounded_result_limit() -> None:
    with pytest.raises(QualityEvidenceRetrievalError):
        asyncio.run(search_approved_quality_evidence(None, organization_id=None, facility_id=None, query="specification", limit=100))
