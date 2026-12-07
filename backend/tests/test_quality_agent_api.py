"""HTTP-level tests for the Quality Team Agent endpoint."""

from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from enterprise_flow_ai_api.ai.exceptions import AIConfigurationError
from enterprise_flow_ai_api.api.dependencies import get_current_principal
from enterprise_flow_ai_api.api.v1 import quality as quality_api
from enterprise_flow_ai_api.db.session import get_db
from enterprise_flow_ai_api.main import app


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


def test_agent_endpoint_returns_structured_investigation_and_releases_read_transaction(
    client,
    db,
    principal,
    monkeypatch,
):
    result = SimpleNamespace(
        tool_name="get_quality_sample_investigation",
        summary="The sample failed its recorded pH test.",
        key_findings=("The pH measurement is recorded as FAIL.",),
        evidence_gaps=("No approved quality document is available.",),
        investigation={
            "sample": {"sample_number": "SMP-001", "status": "FAILED"},
            "evidence_gaps": ["No approved quality document is available."],
        },
        provider="test-provider",
        model="test-model",
    )

    async def run_agent(*args, **kwargs):
        assert kwargs["principal"] is principal
        assert kwargs["sample_number"] == "SMP-001"
        assert kwargs["question"] == "Why did the sample fail?"
        kwargs["before_response"]()
        return result

    gateway = object()
    monkeypatch.setattr(quality_api, "create_ai_gateway", Mock(return_value=gateway))
    run = Mock(side_effect=run_agent)
    monkeypatch.setattr(quality_api, "run_quality_team_agent_investigation", run)

    response = client.post(
        "/api/v1/quality/agent/investigations",
        json={"sample_number": "smp-001", "question": "Why did the sample fail?"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["sample_number"] == "SMP-001"
    assert body["tool_name"] == "get_quality_sample_investigation"
    assert body["summary"] == result.summary
    assert body["key_findings"] == list(result.key_findings)
    assert body["evidence_gaps"] == list(result.evidence_gaps)
    assert body["investigation"] == result.investigation
    assert body["provider"] == "test-provider"
    assert body["model"] == "test-model"
    assert run.call_args.args[0] is db
    assert run.call_args.kwargs["ai_gateway"] is gateway
    db.rollback.assert_called_once()
    db.commit.assert_not_called()


def test_agent_endpoint_rejects_client_supplied_authorization_scope(
    client,
    db,
    monkeypatch,
):
    run = Mock()
    monkeypatch.setattr(quality_api, "run_quality_team_agent_investigation", run)

    response = client.post(
        "/api/v1/quality/agent/investigations",
        json={
            "sample_number": "SMP-001",
            "question": "Investigate this sample.",
            "organization_id": str(uuid4()),
            "facility_id": str(uuid4()),
        },
    )

    assert response.status_code == 422
    run.assert_not_called()
    db.commit.assert_not_called()


def test_agent_endpoint_maps_missing_ai_configuration_to_safe_503(
    client,
    db,
    monkeypatch,
):
    monkeypatch.setattr(
        quality_api,
        "create_ai_gateway",
        Mock(side_effect=AIConfigurationError("private provider configuration detail")),
    )

    response = client.post(
        "/api/v1/quality/agent/investigations",
        json={"sample_number": "SMP-001", "question": "Investigate this sample."},
    )

    assert response.status_code == 503
    assert response.json()["detail"] == "The Quality Team Agent is not configured."
    assert "private provider configuration detail" not in response.text
    db.rollback.assert_called_once()
    db.commit.assert_not_called()


def test_agent_endpoint_propagates_sample_authorization_failure_safely(
    client,
    db,
    monkeypatch,
):
    async def denied(*args, **kwargs):
        raise HTTPException(status_code=403, detail="The required permission is not assigned.")

    monkeypatch.setattr(quality_api, "create_ai_gateway", Mock(return_value=object()))
    monkeypatch.setattr(
        quality_api,
        "run_quality_team_agent_investigation",
        denied,
    )

    response = client.post(
        "/api/v1/quality/agent/investigations",
        json={"sample_number": "SMP-001", "question": "Investigate this sample."},
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "The required permission is not assigned."
    db.rollback.assert_called_once()
    db.commit.assert_not_called()
