"""API tests for the MQT Quality Assistant endpoint."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from enterprise_flow_ai_api.ai.exceptions import (
    AIConfigurationError,
    AIProviderError,
    AITimeoutError,
)
from enterprise_flow_ai_api.api.dependencies import get_current_principal
from enterprise_flow_ai_api.api.v1 import quality as quality_api
from enterprise_flow_ai_api.db.session import get_db
from enterprise_flow_ai_api.main import app
from enterprise_flow_ai_api.services.documents.quality_rag_service import (
    QualityRAGAnswer,
    QualityRAGCitation,
)


@pytest.fixture
def db():
    return SimpleNamespace(commit=Mock(), rollback=Mock())


@pytest.fixture
def principal():
    return SimpleNamespace(
        organization=SimpleNamespace(id=uuid4()),
        membership=SimpleNamespace(id=uuid4()),
    )


@pytest.fixture
def client(db, principal):
    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_principal] = lambda: principal

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()


def test_quality_assistant_returns_grounded_answer_and_citations(
    client,
    db,
    principal,
    monkeypatch,
):
    sample_number = "SMP-BAT-2026-000125-001"
    facility_id = uuid4()
    investigation = SimpleNamespace(
        facility=SimpleNamespace(id=facility_id),
    )
    citation = QualityRAGCitation(
        source_id="S1",
        document_id=uuid4(),
        document_title="MQT Quality Standard",
        document_version=2,
        chunk_id=uuid4(),
        chunk_set_id=uuid4(),
        page_start=4,
        page_end=5,
        section_path="3.2 Acceptance criteria",
        facility_id=facility_id,
    )
    generated = QualityRAGAnswer(
        answer="The approved inspection criteria are described in [S1].",
        status="ANSWERED",
        citations=(citation,),
        provider="gemini",
        model="gemini-3.5-flash-lite",
    )
    authorize = Mock()
    investigate = Mock(return_value=investigation)
    answer = AsyncMock(return_value=generated)

    monkeypatch.setattr(quality_api, "authorize_quality_sample", authorize)
    monkeypatch.setattr(quality_api, "get_quality_sample_investigation", investigate)
    monkeypatch.setattr(quality_api, "_require_authorized_human", Mock())
    monkeypatch.setattr(quality_api, "create_embedding_gateway", Mock(return_value=Mock()))
    monkeypatch.setattr(quality_api, "create_ai_gateway", Mock(return_value=Mock()))
    monkeypatch.setattr(quality_api, "answer_quality_question", answer)
    monkeypatch.setattr(
        quality_api,
        "build_quality_assistant_evidence_context",
        Mock(
            return_value=SimpleNamespace(
                evidence={"sample": {}},
                coa_chunk_set_ids=(),
            )
        ),
    )
    response = client.post(
        f"/api/v1/quality/samples/{sample_number}/assistant",
        json={"question": "What criteria apply to this sample?"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["sample_number"] == sample_number
    assert body["status"] == "ANSWERED"
    assert body["answer"] == generated.answer
    assert body["citations"][0]["source_id"] == "S1"
    assert body["citations"][0]["document_title"] == "MQT Quality Standard"
    assert body["citations"][0]["document_version"] == 2
    assert body["citations"][0]["chunk_id"] == str(citation.chunk_id)
    assert body["citations"][0]["chunk_set_id"] == str(citation.chunk_set_id)
    assert body["citations"][0]["page_start"] == 4
    assert body["citations"][0]["page_end"] == 5
    assert body["citations"][0]["section_path"] == "3.2 Acceptance criteria"

    authorize.assert_called_once_with(
        db,
        principal=principal,
        sample_number=sample_number,
        permission_code="quality.inspections.read",
    )
    preauthorize = quality_api._require_authorized_human
    preauthorize.assert_called_once_with(
        db,
        organization_id=principal.organization.id,
        membership_id=principal.membership.id,
        permission_code="documents.rag.retrieve",
        facility_id=facility_id,
    )
    kwargs = answer.await_args.kwargs
    assert kwargs["organization_id"] == principal.organization.id
    assert kwargs["membership_id"] == principal.membership.id
    assert kwargs["facility_id"] == facility_id
    assert kwargs["question"] == "What criteria apply to this sample?"
    assert kwargs["quality_evidence"] == {"sample": {}}
    assert kwargs["before_generation"] == db.rollback
    db.commit.assert_not_called()


def test_quality_assistant_does_not_call_ai_when_sample_authorization_fails(
    client,
    db,
    monkeypatch,
):
    monkeypatch.setattr(
        quality_api,
        "authorize_quality_sample",
        Mock(side_effect=HTTPException(status_code=403, detail="Forbidden")),
    )
    answer = AsyncMock()
    monkeypatch.setattr(quality_api, "answer_quality_question", answer)

    response = client.post(
        "/api/v1/quality/samples/SMP-BAT-2026-000125-001/assistant",
        json={"question": "What is the acceptance criteria?"},
    )

    assert response.status_code == 403
    answer.assert_not_awaited()
    db.rollback.assert_called_once()


def test_quality_assistant_rejects_blank_question(client, db, monkeypatch):
    answer = AsyncMock()
    monkeypatch.setattr(quality_api, "answer_quality_question", answer)

    response = client.post(
        "/api/v1/quality/samples/SMP-BAT-2026-000125-001/assistant",
        json={"question": "   "},
    )

    assert response.status_code == 422
    answer.assert_not_awaited()
    db.commit.assert_not_called()


def test_quality_assistant_maps_document_retrieval_permission_failure(
    client,
    db,
    principal,
    monkeypatch,
):
    investigation = SimpleNamespace(facility=SimpleNamespace(id=uuid4()))
    monkeypatch.setattr(
        quality_api,
        "authorize_quality_sample",
        Mock(return_value=SimpleNamespace(id=uuid4())),
    )
    monkeypatch.setattr(
        quality_api,
        "get_quality_sample_investigation",
        Mock(return_value=investigation),
    )
    preauthorize = Mock(
        side_effect=quality_api.DocumentRetrievalGovernanceAuthorizationError(
            "Missing retrieval permission."
        )
    )
    embedding_factory = Mock(return_value=Mock())
    answer = AsyncMock()
    monkeypatch.setattr(quality_api, "_require_authorized_human", preauthorize)
    monkeypatch.setattr(quality_api, "create_embedding_gateway", embedding_factory)
    monkeypatch.setattr(quality_api, "create_ai_gateway", Mock(return_value=Mock()))
    monkeypatch.setattr(quality_api, "answer_quality_question", answer)
    monkeypatch.setattr(
        quality_api,
        "build_quality_assistant_evidence_context",
        Mock(
            return_value=SimpleNamespace(
                evidence={"sample": {}},
                coa_chunk_set_ids=(),
            )
        ),
    )
    response = client.post(
        "/api/v1/quality/samples/SMP-BAT-2026-000125-001/assistant",
        json={"question": "What does the quality manual require?"},
    )
    assert response.status_code == 403
    assert "permission" in response.json()["detail"].lower()
    embedding_factory.assert_not_called()
    answer.assert_not_awaited()
    db.commit.assert_not_called()
    db.rollback.assert_called_once()



@pytest.mark.parametrize(
    ("provider_error", "expected_status"),
    [
        (AITimeoutError("provider timeout"), 504),
        (AIConfigurationError("missing configuration"), 503),
        (AIProviderError("provider unavailable"), 502),
    ],
)
def test_quality_assistant_maps_provider_failures(
    client,
    db,
    monkeypatch,
    provider_error,
    expected_status,
):
    investigation = SimpleNamespace(facility=SimpleNamespace(id=uuid4()))
    monkeypatch.setattr(
        quality_api,
        "authorize_quality_sample",
        Mock(return_value=SimpleNamespace(id=uuid4())),
    )
    monkeypatch.setattr(
        quality_api,
        "get_quality_sample_investigation",
        Mock(return_value=investigation),
    )
    monkeypatch.setattr(
        quality_api,
        "build_quality_assistant_evidence_context",
        Mock(
            return_value=SimpleNamespace(
                evidence={"sample": {}},
                coa_chunk_set_ids=(),
            )
        ),
    )
    monkeypatch.setattr(quality_api, "_require_authorized_human", Mock())
    monkeypatch.setattr(quality_api, "create_embedding_gateway", Mock(return_value=Mock()))
    monkeypatch.setattr(quality_api, "create_ai_gateway", Mock(return_value=Mock()))
    monkeypatch.setattr(
        quality_api,
        "answer_quality_question",
        AsyncMock(side_effect=provider_error),
    )
    response = client.post(
        "/api/v1/quality/samples/SMP-BAT-2026-000125-001/assistant",
        json={"question": "What does the quality manual require?"},
    )
    assert response.status_code == expected_status
    db.commit.assert_not_called()

def test_quality_assistant_hides_unknown_sample_with_not_found(
    client,
    db,
    monkeypatch,
):
    monkeypatch.setattr(
        quality_api,
        "authorize_quality_sample",
        Mock(
            side_effect=quality_api.QualityInspectionNotFoundError(
                "Sample not found."
            )
        ),
    )
    answer = AsyncMock()
    monkeypatch.setattr(quality_api, "answer_quality_question", answer)

    response = client.post(
        "/api/v1/quality/samples/SMP-BAT-2026-999999-001/assistant",
        json={"question": "What does the approved standard require?"},
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Sample not found."
    answer.assert_not_awaited()
    db.rollback.assert_called_once()


def test_quality_assistant_rejects_question_over_maximum_length(
    client,
    db,
    monkeypatch,
):
    answer = AsyncMock()
    monkeypatch.setattr(quality_api, "answer_quality_question", answer)

    response = client.post(
        "/api/v1/quality/samples/SMP-BAT-2026-000125-001/assistant",
        json={"question": "x" * 2001},
    )

    assert response.status_code == 422
    answer.assert_not_awaited()
    db.commit.assert_not_called()
