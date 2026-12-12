"""Query-shape and validation tests for approved MQT evidence retrieval."""
import asyncio
from uuid import uuid4

import pytest
from sqlalchemy.dialects import postgresql

from enterprise_flow_ai_api.ai.models import EmbeddingResponse
from enterprise_flow_ai_api.services.documents.quality_evidence_retrieval_service import (
    QualityEvidenceEmbeddingError,
    QualityEvidenceRetrievalError,
    search_approved_quality_evidence,
)


class FakeEmbeddingGateway:
    def __init__(self, dimensions: int = 768) -> None:
        self.dimensions = dimensions

    async def embed(self, request):
        return EmbeddingResponse(
            values=tuple(0.01 for _ in range(self.dimensions)),
            provider="gemini",
            model="gemini-embedding-2",
            dimensions=self.dimensions,
        )


class FakeResult:
    def all(self):
        return []


class FakeSession:
    def __init__(self) -> None:
        self.statement = None

    def execute(self, statement):
        self.statement = statement
        return FakeResult()


@pytest.mark.parametrize("query", ["", " ", "x" * 1201])
def test_retrieval_rejects_empty_or_oversized_queries(query: str) -> None:
    with pytest.raises(QualityEvidenceRetrievalError):
        asyncio.run(
            search_approved_quality_evidence(
                None,
                organization_id=None,
                facility_id=None,
                query=query,
            )
        )


def test_retrieval_rejects_unbounded_result_limit() -> None:
    with pytest.raises(QualityEvidenceRetrievalError):
        asyncio.run(
            search_approved_quality_evidence(
                None,
                organization_id=None,
                facility_id=None,
                query="specification",
                limit=100,
            )
        )


def test_vector_query_is_scoped_to_latest_approved_mqt_evidence() -> None:
    session = FakeSession()
    asyncio.run(
        search_approved_quality_evidence(
            session,
            organization_id=uuid4(),
            facility_id=uuid4(),
            query="viscosity acceptance requirement",
            embedding_gateway=FakeEmbeddingGateway(),
        )
    )
    compiled = session.statement.compile(dialect=postgresql.dialect())
    sql = str(compiled)
    parameters = list(compiled.params.values())
    assert "MQT_QUALITY" in parameters
    assert "APPROVED" in parameters
    assert "EMBEDDED" in parameters
    assert "gemini-embedding-2" in parameters
    assert "facility_id" in sql
    assert "document_retrieval_decisions" in sql


def test_retrieval_rejects_wrong_query_embedding_dimension() -> None:
    with pytest.raises(QualityEvidenceEmbeddingError):
        asyncio.run(
            search_approved_quality_evidence(
                FakeSession(),
                organization_id=uuid4(),
                facility_id=uuid4(),
                query="viscosity acceptance requirement",
                embedding_gateway=FakeEmbeddingGateway(dimensions=767),
            )
        )
