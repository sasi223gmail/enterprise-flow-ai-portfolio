"""Bounded, read-only tools available to the Quality Team Assistant."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.orm import Session

from enterprise_flow_ai_api.api.dependencies import (
    AuthenticatedPrincipal,
    authorize_quality_sample,
)
from enterprise_flow_ai_api.services.mqt.quality_inspection_service import (
    get_quality_sample_investigation,
)


class QualityAssistantToolError(ValueError):
    """Base error for safe assistant-tool failures."""


class UnknownQualityAssistantToolError(QualityAssistantToolError):
    """The requested tool is not in the allow-list."""


class InvalidQualityAssistantToolInputError(QualityAssistantToolError):
    """A tool argument payload failed strict validation."""


class GetQualitySampleInvestigationInput(BaseModel):
    """Input schema for a sample investigation lookup."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    sample_number: str = Field(min_length=1, max_length=255)


@dataclass(frozen=True, slots=True)
class QualityAssistantToolDefinition:
    """Public, model-readable metadata for one server-controlled tool."""

    name: str
    description: str
    input_model: type[BaseModel]
    read_only: bool = True

    def public_schema(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.input_model.model_json_schema(),
            "read_only": self.read_only,
        }


def _investigation_payload(result: Any) -> dict[str, Any]:
    """Convert the authorized aggregate to JSON-safe evidence data."""
    inspection = result.inspection
    batch = result.batch
    nc = result.nonconformance
    hold = result.quality_hold

    return {
        "sample": {
            "sample_number": result.sample_number,
            "sample_identifier": inspection.sample_identifier,
            "sample_sequence": inspection.sample_sequence,
            "status": inspection.status,
            "sampled_at": inspection.sampled_at,
            "completed_at": inspection.completed_at,
            "inspection_plan_snapshot": result.inspection_plan_snapshot,
            "customer_requirement_snapshot": result.customer_requirement_snapshot,
        },
        "batch": {
            "batch_number": batch.batch_number,
            "status": batch.status,
            "production_started_at": batch.production_started_at,
            "production_completed_at": batch.production_completed_at,
            "formula_version_code": batch.formula_version_code,
            "formula_snapshot": batch.formula_snapshot,
            "packaging_configuration_code": batch.packaging_configuration_code,
            "packaging_configuration_snapshot": batch.packaging_configuration_snapshot,
            "produced_quantity": batch.produced_quantity,
            "unit_of_measure_code": batch.unit_of_measure_code,
        },
        "product": {
            "product_code": result.product.product_code,
            "product_name": result.product.product_name,
            "product_type_code": result.product.product_type_code,
        },
        "facility": {
            "facility_code": result.facility.code,
            "facility_name": result.facility.name,
        },
        "inspection_plan": {
            "plan_code": result.inspection_plan.plan_code,
            "plan_version_code": result.inspection_plan.plan_version_code,
            "status": result.inspection_plan.status,
            "effective_from": result.inspection_plan.effective_from,
            "effective_to": result.inspection_plan.effective_to,
        },
        "measurements": [
            {
                "sequence": item.measurement_sequence,
                "code": item.measurement_code,
                "name": item.measurement_name,
                "requirement_scope": item.requirement_scope_code,
                "test_method": item.test_method_code,
                "numeric_value": item.result_value_numeric,
                "text_value": item.result_value_text,
                "unit": item.unit_of_measure_code,
                "result": item.result_code,
                "measured_at": item.measured_at,
                "requirement_snapshot": item.requirement_snapshot,
            }
            for item in result.measurements
        ],
        "nonconformance": (
            {
                "number": nc.nonconformance_number,
                "status": nc.status,
                "reason_code": nc.reason_code,
                "severity_code": nc.severity_code,
                "description": nc.description,
                "detected_at": nc.detected_at,
                "failure_evidence_snapshot": nc.failure_evidence_snapshot,
            }
            if nc is not None
            else None
        ),
        "quality_hold": (
            {
                "number": hold.hold_number,
                "status": hold.status,
                "reason_code": hold.hold_reason_code,
                "description": hold.hold_description,
                "placed_at": hold.placed_at,
                "released_at": hold.released_at,
                "release_reason": hold.release_reason,
            }
            if hold is not None
            else None
        ),
        "dispositions": [
            {
                "code": item.disposition_code,
                "status": item.status,
                "rationale": item.rationale,
                "evidence_snapshot": item.evidence_snapshot,
                "proposed_at": item.proposed_at,
                "decided_at": item.decided_at,
            }
            for item in result.dispositions
        ],
        "approval_requests": [
            {
                "request_code": item.request_code,
                "status": item.status,
                "reason": item.request_reason,
                "submitted_at": item.submitted_at,
                "completed_at": item.completed_at,
            }
            for item in result.approval_requests
        ],
        "approval_assignments": [
            {
                "status": item.status,
                "assignment_order": item.assignment_order,
                "assigned_at": item.assigned_at,
                "completed_at": item.completed_at,
            }
            for item in result.approval_assignments
        ],
        "evidence_gaps": list(result.evidence_gaps),
    }


class QualityAssistantToolRegistry:
    """Per-request registry; identity and authorization are never model inputs."""

    def __init__(
        self,
        db: Session,
        principal: AuthenticatedPrincipal,
    ) -> None:
        self._db = db
        self._principal = principal
        self._definitions = {
            "get_quality_sample_investigation": QualityAssistantToolDefinition(
                name="get_quality_sample_investigation",
                description=(
                    "Read an authorized Sample Number investigation including "
                    "measurements, batch/product context, nonconformance, hold, "
                    "disposition and approval history, and evidence gaps."
                ),
                input_model=GetQualitySampleInvestigationInput,
            )
        }
        self._handlers: dict[str, Callable[[BaseModel], dict[str, Any]]] = {
            "get_quality_sample_investigation": self._get_investigation,
        }

    @property
    def definitions(self) -> tuple[QualityAssistantToolDefinition, ...]:
        return tuple(self._definitions.values())

    def public_schemas(self) -> list[dict[str, Any]]:
        """Return only allow-listed tool contracts."""
        return [item.public_schema() for item in self.definitions]

    def execute(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        """Validate and execute one allow-listed, read-only tool."""
        definition = self._definitions.get(name)
        handler = self._handlers.get(name)
        if definition is None or handler is None:
            raise UnknownQualityAssistantToolError(
                "The requested assistant tool is not available."
            )

        if not isinstance(arguments, dict):
            raise InvalidQualityAssistantToolInputError(
                "The assistant tool arguments must be an object."
            )

        try:
            validated = definition.input_model.model_validate(arguments)
        except ValidationError as exc:
            raise InvalidQualityAssistantToolInputError(
                "The assistant tool arguments are invalid."
            ) from exc

        return handler(validated)

    def _get_investigation(
        self,
        payload: BaseModel,
    ) -> dict[str, Any]:
        request = GetQualitySampleInvestigationInput.model_validate(payload)
        authorize_quality_sample(
            self._db,
            principal=self._principal,
            sample_number=request.sample_number,
            permission_code="quality.inspections.read",
        )
        result = get_quality_sample_investigation(
            self._db,
            organization_id=self._principal.organization.id,
            sample_number=request.sample_number,
        )
        return jsonable_encoder(_investigation_payload(result))
