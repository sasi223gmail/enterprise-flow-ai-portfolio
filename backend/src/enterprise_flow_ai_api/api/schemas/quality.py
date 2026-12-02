"""Pydantic schemas for Quality API requests and responses."""

from datetime import datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    field_validator,
    model_validator,
)


class QualityInspectionStartRequest(BaseModel):
    """Request to start a physical quality inspection sample."""

    model_config = ConfigDict(extra="forbid")

    inspection_plan_reference_id: UUID
    sampled_at: datetime | None = None
    sample_identifier: str | None = Field(default=None, max_length=100)
    customer_requirement_snapshot: dict[str, Any] | None = None
    source_snapshot: dict[str, Any] | None = None

    @field_validator("sampled_at")
    @classmethod
    def validate_sampled_at(cls, value: datetime | None) -> datetime | None:
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise ValueError("sampled_at must be timezone-aware.")
        return value


class InspectionMeasurementRequest(BaseModel):
    """Request to record one inspection measurement."""

    model_config = ConfigDict(extra="forbid")

    measurement_code: str = Field(min_length=1, max_length=100)
    measured_at: datetime

    numeric_value: Decimal | None = None
    text_value: str | None = Field(default=None, max_length=500)
    tester_passed: StrictBool | None = None

    unit_of_measure_code: str | None = Field(default=None, max_length=20)
    source_snapshot: dict[str, Any] | None = None

    failure_reason_code: Literal[
        "SPECIFICATION_FAILURE",
        "PROCESS_DEVIATION",
        "MATERIAL_DEFECT",
        "PRODUCT_MISMATCH",
        "CONTAMINATION",
        "DOCUMENTATION_ERROR",
        "OTHER",
    ] = "SPECIFICATION_FAILURE"

    failure_description: str | None = Field(
        default=None,
        min_length=1,
        max_length=2000,
    )

    @field_validator("measured_at")
    @classmethod
    def validate_measured_at(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("measured_at must be timezone-aware.")
        return value

    @field_validator("measurement_code")
    @classmethod
    def validate_measurement_code(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("measurement_code cannot be blank.")
        return value

    @field_validator("failure_description")
    @classmethod
    def validate_failure_description(
        cls,
        value: str | None,
    ) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("failure_description cannot be blank.")
        return value

    @model_validator(mode="after")
    def validate_result_input(self) -> "InspectionMeasurementRequest":
        supplied = sum(
            value is not None
            for value in (
                self.numeric_value,
                self.text_value,
                self.tester_passed,
            )
        )

        if supplied != 1:
            raise ValueError(
                "Supply exactly one of numeric_value, text_value, or tester_passed."
            )

        if self.numeric_value is not None and not self.numeric_value.is_finite():
            raise ValueError("numeric_value must be finite.")

        return self


class QualityInspectionStartedResponse(BaseModel):
    """Response after starting a quality inspection."""

    model_config = ConfigDict(extra="forbid")

    inspection_id: UUID
    sample_number: str = Field(min_length=1, max_length=255)
    sample_sequence: int = Field(gt=0)
    status: Literal["IN_PROGRESS"]


class InspectionMeasurementRecordedResponse(BaseModel):
    """Response after recording an inspection measurement."""

    model_config = ConfigDict(extra="forbid")

    measurement_id: UUID
    measurement_sequence: int = Field(gt=0)
    result_code: Literal["PASS", "FAIL"]
    inspection_status: Literal["IN_PROGRESS", "PASSED", "FAILED"]
    nonconformance_number: str | None = None
    hold_number: str | None = None


class QualityInspectionMeasurementDetailResponse(BaseModel):
    """One recorded measurement in an inspection detail response."""

    model_config = ConfigDict(extra="forbid")

    measurement_id: UUID
    measurement_sequence: int = Field(gt=0)
    measurement_code: str
    measurement_name: str
    requirement_scope_code: Literal["INTERNAL", "CUSTOMER"]
    test_method_code: str | None = None
    numeric_value: Decimal | None = None
    text_value: str | None = None
    unit_of_measure_code: str | None = None
    result_code: Literal["PASS", "FAIL"]
    measured_at: datetime
    measured_by_membership_id: UUID


class QualityInspectionDetailResponse(BaseModel):
    """Inspection and its recorded measurements."""

    model_config = ConfigDict(extra="forbid")

    inspection_id: UUID
    production_batch_reference_id: UUID
    inspection_plan_reference_id: UUID
    sample_sequence: int = Field(gt=0)
    sample_identifier: str | None = None
    status: Literal["IN_PROGRESS", "PASSED", "FAILED", "CANCELLED"]
    sampled_at: datetime
    sampled_by_membership_id: UUID
    completed_at: datetime | None = None
    measurements: list[QualityInspectionMeasurementDetailResponse]


class QualityDispositionProposalRequest(BaseModel):
    """Request to propose a formal nonconformance disposition."""

    model_config = ConfigDict(extra="forbid")

    disposition_code: Literal[
        "RELEASE",
        "REWORK",
        "SCRAP",
        "RETURN_TO_SUPPLIER",
        "HOLD",
    ]
    rationale: str = Field(min_length=1, max_length=2000)

    @field_validator("rationale")
    @classmethod
    def validate_rationale(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("rationale cannot be blank.")
        return value


class QualityDispositionDecisionRequest(BaseModel):
    """Request for an assigned reviewer to approve or reject a disposition."""

    model_config = ConfigDict(extra="forbid")

    decision: Literal["APPROVED", "REJECTED"]
    comments: str | None = Field(default=None, max_length=2000)

    @field_validator("comments")
    @classmethod
    def validate_comments(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("comments cannot be blank.")
        return value


class QualityDispositionProposedResponse(BaseModel):
    """Identifiers returned after a successful disposition proposal."""

    model_config = ConfigDict(extra="forbid")

    disposition_id: UUID
    approval_request_id: UUID
    approval_assignment_id: UUID
    reviewer_membership_id: UUID
    status: Literal["PENDING_APPROVAL"]


class QualityDispositionDecisionResponse(BaseModel):
    """Outcome returned after a human disposition decision."""

    model_config = ConfigDict(extra="forbid")

    disposition_id: UUID
    approval_request_id: UUID
    approval_assignment_id: UUID
    decision: Literal["APPROVED", "REJECTED"]
    disposition_status: Literal["APPROVED", "REJECTED"]
    nonconformance_status: Literal[
        "UNDER_REVIEW",
        "DISPOSITIONED",
    ]
    quality_hold_released: bool
