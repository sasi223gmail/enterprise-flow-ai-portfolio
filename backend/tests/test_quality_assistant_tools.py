"""Unit tests for the Quality Team Assistant tool contracts."""

import pytest
from pydantic import ValidationError

from enterprise_flow_ai_api.services.mqt.quality_assistant_tools import (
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
