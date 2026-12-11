"""Tests for the server-directed Quality Team Agent runtime."""

import asyncio
from typing import ClassVar

import pytest

from enterprise_flow_ai_api.ai.models import AIResponse
from enterprise_flow_ai_api.services.mqt import quality_agent_runtime as runtime


class FakeGateway:
    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []

    async def generate(self, request):
        self.requests.append(request)
        text = self.responses.pop(0)
        return AIResponse(text=text, provider="test-provider", model="test-model")


class FakeRegistry:
    instances: ClassVar[list["FakeRegistry"]] = []

    def __init__(self, db, principal):
        self.db = db
        self.principal = principal
        self.executed = []
        self.instances.append(self)

    def execute(self, name, arguments):
        self.executed.append((name, arguments))
        return {
            "sample": {"sample_number": "SMP-001", "status": "FAILED"},
            "measurements": [
                {"code": "PH", "result": "FAIL", "numeric_value": "5.2"}
            ],
            "evidence_gaps": ["No approved quality-document evidence is available."],
        }


@pytest.fixture(autouse=True)
def reset_registry_instances():
    FakeRegistry.instances.clear()


def test_runtime_executes_server_selected_tool_and_uses_one_model_call(monkeypatch):
    monkeypatch.setattr(runtime, "QualityAssistantToolRegistry", FakeRegistry)
    gateway = FakeGateway(
        [
            (
                '{"summary":"The sample is failed based on the recorded pH result.",'
                '"key_findings":["The pH measurement is recorded as FAIL."]}'
            )
        ]
    )
    transaction_events = []

    result = asyncio.run(
        runtime.run_quality_team_agent_investigation(
            object(),
            principal=object(),
            sample_number="smp-001",
            question="Why did this sample fail?",
            ai_gateway=gateway,
            before_response=lambda: transaction_events.append("released"),
        )
    )

    assert result.tool_name == "get_quality_sample_investigation"
    assert result.summary.startswith("The sample is failed")
    assert result.key_findings == ("The pH measurement is recorded as FAIL.",)
    assert result.evidence_gaps == (
        "No approved quality-document evidence is available.",
    )
    assert result.investigation["sample"]["status"] == "FAILED"
    assert result.provider == "test-provider"
    assert result.model == "test-model"
    assert FakeRegistry.instances[0].executed == [
        (
            "get_quality_sample_investigation",
            {"sample_number": "SMP-001"},
        )
    ]
    assert transaction_events == ["released"]
    assert len(gateway.requests) == 1
    assert "authorized_investigation_evidence" in gateway.requests[0].prompt
    assert "selected_context" in gateway.requests[0].prompt
    assert "available_tools" not in gateway.requests[0].prompt


def test_runtime_releases_read_transaction_before_calling_model(monkeypatch):
    events = []

    class OrderedRegistry(FakeRegistry):
        def execute(self, name, arguments):
            events.append("tool-executed")
            return super().execute(name, arguments)

    class OrderedGateway(FakeGateway):
        async def generate(self, request):
            events.append("model-called")
            return await super().generate(request)

    monkeypatch.setattr(runtime, "QualityAssistantToolRegistry", OrderedRegistry)
    gateway = OrderedGateway(
        ['{"summary":"Evidence reviewed.","key_findings":[]}']
    )

    asyncio.run(
        runtime.run_quality_team_agent_investigation(
            object(),
            principal=object(),
            sample_number="SMP-001",
            question="Summarize this sample.",
            ai_gateway=gateway,
            before_response=lambda: events.append("transaction-released"),
        )
    )

    assert events == [
        "tool-executed",
        "transaction-released",
        "model-called",
    ]


@pytest.mark.parametrize(
    ("sample_number", "question"),
    [
        (" ", "Investigate this sample."),
        ("SMP-001", " "),
        ("S" * 256, "Investigate this sample."),
        ("SMP-001", "Q" * 2001),
    ],
)
def test_runtime_rejects_invalid_input_before_tool_or_model(
    monkeypatch,
    sample_number,
    question,
):
    monkeypatch.setattr(runtime, "QualityAssistantToolRegistry", FakeRegistry)
    gateway = FakeGateway([])

    with pytest.raises(runtime.QualityAgentRuntimeError):
        asyncio.run(
            runtime.run_quality_team_agent_investigation(
                object(),
                principal=object(),
                sample_number=sample_number,
                question=question,
                ai_gateway=gateway,
            )
        )

    assert FakeRegistry.instances == []
    assert gateway.requests == []


def test_runtime_rejects_invalid_final_summary(monkeypatch):
    monkeypatch.setattr(runtime, "QualityAssistantToolRegistry", FakeRegistry)
    gateway = FakeGateway(['{"summary":"   ","key_findings":[]}'])

    with pytest.raises(
        runtime.QualityAgentRuntimeError,
        match="invalid investigation summary",
    ):
        asyncio.run(
            runtime.run_quality_team_agent_investigation(
                object(),
                principal=object(),
                sample_number="SMP-001",
                question="Investigate this sample.",
                ai_gateway=gateway,
            )
        )

    assert FakeRegistry.instances[0].executed == [
        (
            "get_quality_sample_investigation",
            {"sample_number": "SMP-001"},
        )
    ]
    assert len(gateway.requests) == 1


def test_runtime_uses_exact_server_selected_sample_and_never_accepts_model_scope(
    monkeypatch,
):
    monkeypatch.setattr(runtime, "QualityAssistantToolRegistry", FakeRegistry)
    gateway = FakeGateway(
        ['{"summary":"Reviewed.","key_findings":[]}']
    )

    asyncio.run(
        runtime.run_quality_team_agent_investigation(
            object(),
            principal=object(),
            sample_number=" smp-001 ",
            question="Investigate this sample.",
            ai_gateway=gateway,
        )
    )

    assert FakeRegistry.instances[0].executed == [
        (
            "get_quality_sample_investigation",
            {"sample_number": "SMP-001"},
        )
    ]
    prompt = gateway.requests[0].prompt
    assert "organization_id" not in prompt
    assert "facility_id" not in prompt
