""""Tests for the constrained Quality Team Agent runtime."""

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

    def public_schemas(self):
        return [
            {
                "name": "get_quality_sample_investigation",
                "read_only": True,
                "input_schema": {
                    "type": "object",
                    "properties": {"sample_number": {"type": "string"}},
                    "required": ["sample_number"],
                    "additionalProperties": False,
                },
            }
        ]

    def execute(self, name, arguments):
        self.executed.append((name, arguments))
        return {
            "sample": {"sample_number": "SMP-001", "status": "FAILED"},
            "measurements": [
                {"code": "PH", "result": "FAIL", "numeric_value": "5.2"}
n            ],
            "evidence_gaps": ["No approved quality-document evidence is available."],
        }


@pytest.fixture(autouse=True)
def reset_registry_instances():
    FakeRegistry.instances.clear()


def test_runtime_executes_only_allowlisted_tool_and_returns_structured_evidence(
    monkeypatch,
):
    monkeypatch.setattr(runtime, "QualityAssistantToolRegistry", FakeRegistry)
    gateway = FakeGateway(
        [
            (
                '{"tool_name":"get_quality_sample_investigation",'
                '"arguments":{"sample_number":"SMP-001"}}'
            ),
            (
                '{"summary":"The sample is failed based on the recorded pH result.",'
                '"key_findings":["The pH measurement is recorded as FAIL."]}'
            ),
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
    assert len(gateway.requests) == 2
    assert "available_tools" in gateway.requests[0].prompt
    assert "authorized_investigation_evidence" in gateway.requests[1].prompt


def test_runtime_rejects_unknown_model_requested_tool(monkeypatch):
    monkeypatch.setattr(runtime, "QualityAssistantToolRegistry", FakeRegistry)
    gateway = FakeGateway(
        [
            (
                '{"tool_name":"release_quality_hold",'
                '"arguments":{"sample_number":"SMP-001"}}'
            )
        ]
    )

    with pytest.raises(
        runtime.QualityAgentRuntimeError,
        match="invalid tool request",
    ):
        asyncio.run(
            runtime.run_quality_team_agent_investigation(
                object(),
                principal=object(),
                sample_number="SMP-001",
                question="Release the hold.",
                ai_gateway=gateway,
            )
        )

    assert FakeRegistry.instances[0].executed == []


def test_runtime_rejects_model_attempt_to_change_server_selected_sample(
    monkeypatch,
):
    monkeypatch.setattr(runtime, "QualityAssistantToolRegistry", FakeRegistry)
    gateway = FakeGateway(
        [
            (
                '{"tool_name":"get_quality_sample_investigation",'
                '"arguments":{"sample_number":"SMP-OTHER"}}'
            )
        ]
    )

    with pytest.raises(
        runtime.QualityAgentRuntimeError,
        match="outside the server-selected",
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

    assert FakeRegistry.instances[0].executed == []


def test_runtime_rejects_extra_model_supplied_scope_fields(monkeypatch):
    monkeypatch.setattr(runtime, "QualityAssistantToolRegistry", FakeRegistry)
    gateway = FakeGateway(
        [
            (
                '{"tool_name":"get_quality_sample_investigation",'
                '"arguments":{"sample_number":"SMP-001","organization_id":"other"}}'
            )
        ]
    )

    with pytest.raises(
        runtime.QualityAgentRuntimeError,
        match="invalid tool request",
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

    assert FakeRegistry.instances[0].executed == []


def test_runtime_rejects_invalid_final_summary(monkeypatch):
    monkeypatch.setattr(runtime, "QualityAssistantToolRegistry", FakeRegistry)
    gateway = FakeGateway(
        [
            (
                '{"tool_name":"get_quality_sample_investigation",'
                '"arguments":{"sample_number":"SMP-001"}}'
            ),
            '{"summary":"   ","key_findings":[]}',
        ]
    )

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
