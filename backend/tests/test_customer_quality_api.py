"""API tests for standalone customer-aware MQT Quality Assistant."""
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from enterprise_flow_ai_api.api.dependencies import get_current_principal
from enterprise_flow_ai_api.api.v1 import customer_quality as api
from enterprise_flow_ai_api.db.session import get_db
from enterprise_flow_ai_api.main import app
from enterprise_flow_ai_api.services.documents.quality_rag_service import QualityRAGAnswer


@pytest.fixture
def db():
    return SimpleNamespace(commit=Mock(), rollback=Mock(), scalars=Mock())


@pytest.fixture
def principal():
    return SimpleNamespace(organization=SimpleNamespace(id=uuid4()), membership=SimpleNamespace(id=uuid4()))


@pytest.fixture
def client(db, principal):
    def override_db():
        yield db
    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_principal] = lambda: principal
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def test_standalone_assistant_works_without_sample_number(client, db, principal, monkeypatch):
    citation = SimpleNamespace(source_id="S1", document_id=uuid4(), document_title="Northstar Quality Standard",
        document_version=2, chunk_id=uuid4(), chunk_set_id=uuid4(), page_start=4, page_end=4, section_path="4.2")
    answer = QualityRAGAnswer("The approved criteria are in [S1].", "ANSWERED", (citation,), "gemini", "gemini-test")
    monkeypatch.setattr(api, "require_permission", Mock())
    monkeypatch.setattr(api, "_require_authorized_human", Mock())
    monkeypatch.setattr(api, "create_embedding_gateway", Mock(return_value=Mock()))
    monkeypatch.setattr(api, "create_ai_gateway", Mock(return_value=Mock()))
    generate = AsyncMock(return_value=answer)
    monkeypatch.setattr(api, "answer_quality_question", generate)
    response = client.post("/api/v1/quality/assistant", json={"question": "What are the criteria?"})
    assert response.status_code == 200
    assert response.json()["status"] == "ANSWERED"
    assert response.json()["citations"][0]["document_title"] == "Northstar Quality Standard"
    assert generate.await_args.kwargs["customer_chunk_set_id"] is None
    assert generate.await_args.kwargs["before_generation"] == db.rollback
    db.commit.assert_not_called()


def test_customer_context_scopes_retrieval_to_selected_customer_spec(client, db, monkeypatch):
    chunk_set_id = uuid4()
    spec = SimpleNamespace(source_chunk_set_id=chunk_set_id)
    resolved = SimpleNamespace(specification=spec, resolution_level="CUSTOMER_PRODUCT")
    monkeypatch.setattr(api, "require_permission", Mock())
    monkeypatch.setattr(api, "_require_authorized_human", Mock())
    monkeypatch.setattr(api, "resolve_customer_specification", Mock(return_value=resolved))
    monkeypatch.setattr(api, "create_embedding_gateway", Mock(return_value=Mock()))
    monkeypatch.setattr(api, "create_ai_gateway", Mock(return_value=Mock()))
    generated = QualityRAGAnswer("See [S1].", "ANSWERED", (), "gemini", "gemini-test")
    answer = AsyncMock(return_value=generated)
    monkeypatch.setattr(api, "answer_quality_question", answer)
    response = client.post("/api/v1/quality/assistant", json={
        "question": "What is the moisture limit?", "customer_code": "MARS01",
        "product_code": "NS-CHIPS", "effective_on": "2026-12-05",
    })
    assert response.status_code == 200
    assert answer.await_args.kwargs["customer_chunk_set_id"] == chunk_set_id
    assert response.json()["specification_resolution"] == "CUSTOMER_PRODUCT"


def test_customer_question_abstains_when_no_approved_specification(client, db, monkeypatch):
    resolved = SimpleNamespace(specification=None, resolution_level="NORTHSTAR_SOURCE_REQUIRED")
    monkeypatch.setattr(api, "require_permission", Mock())
    monkeypatch.setattr(api, "_require_authorized_human", Mock())
    monkeypatch.setattr(api, "resolve_customer_specification", Mock(return_value=resolved))
    answer = AsyncMock()
    monkeypatch.setattr(api, "answer_quality_question", answer)
    response = client.post("/api/v1/quality/assistant", json={
        "question": "What is the customer moisture limit?", "customer_code": "MARS01",
        "product_code": "NS-CHIPS",
    })
    assert response.status_code == 200
    assert response.json()["status"] == "INSUFFICIENT_EVIDENCE"
    assert response.json()["citations"] == []
    answer.assert_not_awaited()
    db.commit.assert_not_called()


def test_customer_and_product_context_must_be_supplied_together(client, monkeypatch):
    monkeypatch.setattr(api, "require_permission", Mock())
    response = client.post("/api/v1/quality/assistant", json={
        "question": "What does this customer require?", "customer_code": "MARS01",
    })
    assert response.status_code == 422
