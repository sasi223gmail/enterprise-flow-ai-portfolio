"""Unit tests for the Quality Team Assistant tool contracts."""

from unittest.mock import Mock

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
import enterprise_flow_ai_api

from 
enterprise_flow_ai_api.services.mqt.quality_assistant_tools import (
    GetQualitySampleInvestigationInput,
    InvalidQualityAssistantToolInputError,
    QualityAssistantToolDefinition,
    QualityAssistantToolRegistry,
    UnknownQualityAssistantToolError,
)


def test_investigation_tool_input_rejects_unknown_scope_fields() -> None:
    with pytest.raises(ValidationError):
        GetQualitySampleInvestigationInput.model_validate(
            {
                "sample_number": "SMP-BAT-2026-000125-001",
                "organization_id": "attacker-controlled",
                "facility_id": "attacker-controlled",
            }
        )


def test_investigation_tool_input_rejects_blank_and_oversized_sample_numbers() -> None:
    with pytest.raises(ValidationError):
        GetQualitySampleInvestigationInput.model_validate({"sample_number": " "})
    with pytest.raises(ValidationError):
        GetQualitySampleInvestigationInput.model_validate(
            {"sample_number": "X" * 256}
        )


def test_tool_definition_is_explicitly_read_only() -> None:
    definition = QualityAssistantToolDefinition(
        name="read_sample",
        description="Read sample data.",
        input_model=GetQualitySampleInvestigationInput,
    )

    schema = definition.public_schema()

    assert schema["read_only"] is True
    assert schema["name"] == "read_sample"
    assert "input_schema" in schema


def test_registry_rejects_unregistered_write_tool_without_database_access() -> None:
    registry = QualityAssistantToolRegistry.__new__(QualityAssistantToolRegistry)
    registry._db = None
    registry._principal = None
    registry._definitions = {}
    registry._handlers = {}

    with pytest.raises(UnknownQualityAssistantToolError):
        registry.execute("release_quality_hold", {})


def test_registry_does_not_accept_arbitrary_tool_arguments() -> None:
    registry = QualityAssistantToolRegistry.__new__(QualityAssistantToolRegistry)
    registry._db = None
    registry._principal = None
    registry._definitions = {
        "get_quality_sample_investigation": QualityAssistantToolDefinition(
            name="get_quality_sample_investigation",
            description="Read only.",
            input_model=GetQualitySampleInvestigationInput,
        )
    }
    registry._handlers = {
        "get_quality_sample_investigation": lambda payload: {}
    }

    with pytest.raises(InvalidQualityAssistantToolInputError):
        registry.execute(
            "get_quality_sample_investigation",
            {"sample_number": "SMP-1", "execute_sql": "DROP TABLE"},
        )


def test_investigation_tool_uses_server_principal_scope(monkeypatch) -> None:
    from types import SimpleNamespace
    from uuid import uuid4

    import enterprise_flow_ai_api.services.mqt.quality_assistant_tools as tools

    organization_id = uuid4()
    facility_id = uuid4()
    membership_id = uuid4()
    principal = SimpleNamespace(
        organization=SimpleNamespace(id=organization_id),
        membership=SimpleNamespace(id=membership_id),
    )
    batch = SimpleNamespace(facility_id=facility_id)
    inspection = SimpleNamespace(
        sample_identifier="LAB-001",
        sample_sequence=1,
        status="FAILED",
        sampled_at=None,
        completed_at=None,
    )
    batch_record = SimpleNamespace(
        batch_number="BAT-001",
        status="QUALITY_HOLD",
        production_started_at=None,
        production_completed_at=None,
        formula_version_code="FORMULA-1",
        formula_snapshot={},
        packaging_configuration_code="PACK-1",
        packaging_configuration_snapshot={},
        produced_quantity=100,
        unit_of_measure_code="LB",
    )
    investigation = SimpleNamespace(
        sample_number="SMP-001",
        inspection=inspection,
        batch=batch_record,
        product=SimpleNamespace(product_code="P-1", product_name="Product", product_type_code="FINISHED_GOOD"),
        facility=SimpleNamespace(code="CHI", name="Chicago"),
        inspection_plan=SimpleNamespace(plan_code="IP-1", plan_version_code="1", status="ACTIVE", effective_from=None, effective_to=None),
        inspection_plan_snapshot={},
        customer_requirement_snapshot=None,
        measurements=(),
        nonconformance=None,
        quality_hold=None,
        dispositions=(),
        approval_requests=(),
        approval_assignments=(),
        evidence_gaps=(),
    )
    authorization_calls = []

    def authorize(db, *, principal, sample_number, permission_code):
        authorization_calls.append((principal, sample_number, permission_code))
        return batch

    monkeypatch.setattr(tools, "authorize_quality_sample", authorize)
    monkeypatch.setattr(tools, "get_quality_sample_investigation", lambda *args, **kwargs: investigation)

    registry = QualityAssistantToolRegistry(object(), principal)
    result = registry.execute(
        "get_quality_sample_investigation",
        {"sample_number": "SMP-001"},
    )

    assert authorization_calls == [
        (principal, "SMP-001", "quality.inspections.read")
    ]
    assert result["sample"]["sample_number"] == "SMP-001"
    assert result["facility"]["facility_code"] == "CHI"
    assert "organization_id" not in result
    assert "facility_id" not in result
    assert "_authorization" not in result

def test_registry_rejects_non_object_tool_arguments() -> None:
    registry = QualityAssistantToolRegistry.__new__(QualityAssistantToolRegistry)
    registry._db = None
    registry._principal = None
    registry._definitions = {
        "get_quality_sample_investigation": QualityAssistantToolDefinition(
            name="get_quality_sample_investigation",
            description="Read only.",
            input_model=GetQualitySampleInvestigationInput,
        )
    }
    registry._handlers = {
        "get_quality_sample_investigation": lambda payload: {}
    }

    with pytest.raises(InvalidQualityAssistantToolInputError):
        registry.execute("get_quality_sample_investigation", ["SMP-001"])


def test_investigation_tool_does_not_load_evidence_when_authorization_fails(
    monkeypatch,
) -> None:
    from types import SimpleNamespace
    from uuid import uuid4

    import enterprise_flow_ai_api.services.mqt.quality_assistant_tools as tools

    principal = SimpleNamespace(
        organization=SimpleNamespace(id=uuid4()),
        membership=SimpleNamespace(id=uuid4()),
    )
    load_investigation = Mock()

    def deny(*args, **kwargs):
        raise HTTPException(status_code=403, detail="Permission denied.")

    monkeypatch.setattr(tools, "authorize_quality_sample", deny)
    monkeypatch.setattr(
        tools,
        "get_quality_sample_investigation",
        load_investigation,
    )

    registry = QualityAssistantToolRegistry(object(), principal)

    with pytest.raises(HTTPException) as exc_info:
        registry.execute(
            "get_quality_sample_investigation",
            {"sample_number": "SMP-001"},
        )

    assert exc_info.value.status_code == 403
    load_investigation.assert_not_called()



def test_registry_publishes_only_the_read_only_sample_investigation_tool() -> None:
    registry = QualityAssistantToolRegistry(object(), object())

    schemas = registry.public_schemas()

    assert [item["name"] for item in schemas] == [
        "get_quality_sample_investigation"
    ]
    assert schemas[0]["read_only"] is True
    assert schemas[0]["input_schema"]["additionalProperties"] is False
