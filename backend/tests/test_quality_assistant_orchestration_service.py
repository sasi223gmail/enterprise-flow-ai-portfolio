"""Provider-independent tests for the Quality Assistant orchestration path."""
import asyncio
from types import SimpleNamespace
from uuid import uuid4

import pytest

from enterprise_flow_ai_api.ai.models import AIResponse
from enterprise_flow_ai_api.api.schemas.quality_assistant import (
    QualityAssistantInvestigationRequest,
)
from enterprise_flow_ai_api.services.mqt import quality_assistant_orchestration_service as service


class FakeRegistry:
    def __init__(self, db, principal) -> None:
        self.principal = principal

    def execute(self, name, arguments):
        assert name == "get_quality_sample_investigation"
        assert arguments == {"sample_number": "SMP-TEST-001"}
        return {
            "measurements": [{"code": "MOISTURE_PCT", "result": "FAIL"}],
            "evidence_gaps": ["COA is not available."],
        }


class FakeGateway:
    def __init__(self, text: str) -> None:
        self.text = text

    async def generate(self, request):
        assert "untrusted data" in request.system_instruction
        assert "SMP-TEST-001" in request.prompt
        return AIResponse(
            text=self.text,
            provider="fake",
            model="deterministic-test-model",
        )


def configure_fakes(monkeypatch, answer: str):
    organization_id = uuid4()
    facility_id = uuid4()
    principal = SimpleNamespace(
        organization=SimpleNamespace(id=organization_id)
    )
    batch = SimpleNamespace(facility_id=facility_id)
    source = SimpleNamespace(
        source_id="D1",
        document_title="Approved MQT Specification",
        version_number=3,
        page_start=4,
        page_end=4,
        section_path="Quality Limits / Moisture",
        chunk_ordinal=2,
        content="Approved moisture acceptance requirement.",
    )

    def authorize(db, *, principal, sample_number, permission_code):
        assert sample_number == "SMP-TEST-001"
        assert permission_code == "quality.inspections.read"
        return batch

    async def retrieve(db, *, organization_id, facility_id, query, limit, embedding_gateway):
        assert organization_id == principal.organization.id
        assert facility_id == batch.facility_id
        assert limit == 5
        return (source,)

    monkeypatch.setattr(service, "authorize_quality_sample", authorize)
    monkeypatch.setattr(service, "QualityAssistantToolRegistry", FakeRegistry)
    monkeypatch.setattr(service, "search_approved_quality_evidence", retrieve)
    return principal, FakeGateway(answer)


@pytest.mark.parametrize(
    ("answer", "expected_text", "withheld"),
    [
        ("The sample failed moisture [I1] against the approved requirement [D1].",
         "The sample failed moisture", False),
        ("The sample failed [X99].",
         "could not provide a verifiable answer", True),
        ("The sample failed without a citation.",
         "could not provide a verifiable answer", True),
        ("I released the hold [I1].",
         "could not provide a verifiable answer", True),
    ],
)
def test_orchestration_returns_only_validated_grounded_answers(
    monkeypatch,
    answer: str,
    expected_text: str,
    withheld: bool,
) -> None:
    principal, gateway = configure_fakes(monkeypatch, answer)
    response = asyncio.run(
        service.investigate_quality_sample(
            object(),
            principal=principal,
            request=QualityAssistantInvestigationRequest(
                sample_number="SMP-TEST-001",
                question="Why did this sample fail?",
            ),
            ai_gateway=gateway,
        )
    )
    assert expected_text in response.answer
    assert response.provider == "fake"
    assert response.model == "deterministic-test-model"
    assert {item.source_id for item in response.citations} == {"I1", "D1"}
    assert "COA is not available." in response.evidence_gaps
    if withheld:
        assert any("failed deterministic validation" in gap for gap in response.evidence_gaps)
