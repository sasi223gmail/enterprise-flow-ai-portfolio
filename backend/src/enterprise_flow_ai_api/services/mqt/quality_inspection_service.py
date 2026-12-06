"""Quality inspection application service.

The caller owns the SQLAlchemy transaction and must commit or roll back.
All business writes are flushed together; no operation commits internally.
"""

from __future__ import annotations

import copy
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any
from uuid import UUID

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from enterprise_flow_ai_api.models.documents import (
    Document,
    DocumentChunkSet,
    DocumentExtraction,
    DocumentProductionBatch,
    DocumentRetrievalDecision,
    DocumentVersion,
)
from enterprise_flow_ai_api.models.identity.organization_membership import (
    OrganizationMembership,
)
from enterprise_flow_ai_api.models.mqt import (
    InspectionMeasurement,
    InspectionPlanReference,
    Nonconformance,
    ProductionBatchReference,
    ProductReference,
    QualityDisposition,
    QualityHold,
    QualityInspection,
)
from enterprise_flow_ai_api.models.platform.business_object_reference import (
    BusinessObjectReference,
)
from enterprise_flow_ai_api.models.platform.facility import Facility
from enterprise_flow_ai_api.models.workflow.approval_assignment import (
    ApprovalAssignment,
)
from enterprise_flow_ai_api.models.workflow.approval_request import ApprovalRequest


class QualityInspectionError(ValueError):
    """Base error for quality inspection operations."""


class QualityInspectionNotFoundError(QualityInspectionError):
    """A tenant-scoped quality resource does not exist."""


class QualityInspectionConflictError(QualityInspectionError):
    """A quality inspection business rule prevents the operation."""


@dataclass(frozen=True, slots=True)
class StartedQualityInspection:
    inspection_id: uuid.UUID
    sample_number: str
    sample_sequence: int
    status: str


@dataclass(frozen=True, slots=True)
class RecordedInspectionMeasurement:
    measurement_id: uuid.UUID
    measurement_sequence: int
    result_code: str
    inspection_status: str
    nonconformance_number: str | None = None
    hold_number: str | None = None


@dataclass(frozen=True, slots=True)
class QualityInspectionDetail:
    inspection: QualityInspection
    measurements: tuple[InspectionMeasurement, ...]


@dataclass(frozen=True, slots=True)
class QualitySampleInvestigation:
    sample_number: str
    inspection: QualityInspection
    batch: ProductionBatchReference
    product: ProductReference
    facility: Facility
    inspection_plan: InspectionPlanReference
    inspection_plan_snapshot: dict[str, Any]
    customer_requirement_snapshot: dict[str, Any] | None
    measurements: tuple[InspectionMeasurement, ...]
    nonconformance: Nonconformance | None
    quality_hold: QualityHold | None
    dispositions: tuple[QualityDisposition, ...]
    approval_requests: tuple[ApprovalRequest, ...]
    approval_assignments: tuple[ApprovalAssignment, ...]
    evidence_gaps: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class MeasurementInput:
    measurement_code: str
    measured_by_membership_id: uuid.UUID
    measured_at: datetime
    numeric_value: Decimal | None = None
    text_value: str | None = None
    tester_passed: bool | None = None
    unit_of_measure_code: str | None = None
    source_snapshot: dict[str, Any] | None = None


NONCONFORMANCE_REASON_CODES = frozenset(
    {
        "SPECIFICATION_FAILURE",
        "PROCESS_DEVIATION",
        "MATERIAL_DEFECT",
        "PRODUCT_MISMATCH",
        "CONTAMINATION",
        "DOCUMENTATION_ERROR",
        "OTHER",
    }
)

MAX_NUMERIC_VALUE = Decimal(1000000000000)
NUMERIC_QUANTUM = Decimal("0.000001")


def _uuid7() -> uuid.UUID:
    """Generate a UUIDv7 using the Python standard library."""
    timestamp_ms = int(datetime.now(UTC).timestamp() * 1000)
    random_a = secrets.randbits(12)
    random_b = secrets.randbits(62)

    value = (
        ((timestamp_ms & ((1 << 48) - 1)) << 80)
        | (0x7 << 76)
        | (random_a << 64)
        | (0b10 << 62)
        | random_b
    )
    return uuid.UUID(int=value)


def _require_aware(value: datetime, field_name: str) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise QualityInspectionConflictError(f"{field_name} must be timezone-aware.")


def _active_membership(
    db: Session,
    *,
    organization_id: uuid.UUID,
    membership_id: uuid.UUID,
) -> OrganizationMembership:
    membership = db.scalar(
        select(OrganizationMembership).where(
            OrganizationMembership.id == membership_id,
            OrganizationMembership.organization_id == organization_id,
            OrganizationMembership.status == "ACTIVE",
        )
    )

    if membership is None:
        raise QualityInspectionConflictError(
            "An active organization membership is required."
        )

    return membership


def _lock_released_batch(
    db: Session,
    *,
    organization_id: uuid.UUID,
    batch_id: uuid.UUID,
) -> ProductionBatchReference:
    """Lock the batch before any inspection row to standardize lock order."""
    batch = db.scalar(
        select(ProductionBatchReference)
        .where(
            ProductionBatchReference.id == batch_id,
            ProductionBatchReference.organization_id == organization_id,
        )
        .with_for_update()
    )

    if batch is None:
        raise QualityInspectionNotFoundError("Production batch was not found.")

    if batch.status != "PRODUCTION_RELEASED":
        raise QualityInspectionConflictError(
            "Quality sampling requires a production-released batch."
        )

    active_hold = db.scalar(
        select(QualityHold.id)
        .where(
            QualityHold.organization_id == organization_id,
            QualityHold.production_batch_reference_id == batch_id,
            QualityHold.status == "ACTIVE",
        )
        .limit(1)
    )

    if active_hold is not None:
        raise QualityInspectionConflictError(
            "Quality sampling is blocked while an active quality hold exists."
        )

    return batch


def _new_business_object_reference(
    db: Session,
    *,
    organization_id: uuid.UUID,
    object_type_code: str,
    external_record_id: str,
) -> BusinessObjectReference:
    reference = BusinessObjectReference(
        id=uuid.uuid4(),
        organization_id=organization_id,
        source_system_code="ENTERPRISE_FLOW_AI",
        object_type_code=object_type_code,
        external_record_id=external_record_id,
    )

    db.add(reference)
    db.flush()

    return reference


def _normalize_requirements(
    snapshot: dict[str, Any],
    *,
    require_internal: bool,
) -> list[dict[str, Any]]:
    """Validate and independently copy a requirement snapshot."""
    if not isinstance(snapshot, dict):
        raise QualityInspectionConflictError("Requirement snapshot must be an object.")

    requirements = snapshot.get("requirements")

    if not isinstance(requirements, list) or not requirements:
        raise QualityInspectionConflictError(
            "Requirement snapshot must contain a non-empty requirements list."
        )

    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()

    for raw in requirements:
        if not isinstance(raw, dict):
            raise QualityInspectionConflictError(
                "Each inspection requirement must be an object."
            )

        item = copy.deepcopy(raw)

        code = item.get("measurement_code")
        name = item.get("measurement_name")
        scope = item.get("requirement_scope_code")
        criteria = item.get("acceptance_criteria")

        if not isinstance(code, str) or not code.strip() or len(code) > 100:
            raise QualityInspectionConflictError(
                "Invalid requirement measurement_code."
            )

        if code in seen:
            raise QualityInspectionConflictError(f"Duplicate measurement code: {code}.")

        if not isinstance(name, str) or not name.strip() or len(name) > 255:
            raise QualityInspectionConflictError(
                f"Invalid measurement name for {code}."
            )

        if scope not in {"INTERNAL", "CUSTOMER"}:
            raise QualityInspectionConflictError(
                f"Invalid requirement scope for {code}."
            )

        expected_scope = "INTERNAL" if require_internal else "CUSTOMER"

        if scope != expected_scope:
            raise QualityInspectionConflictError(
                f"Requirement {code} must have {expected_scope} scope "
                "in its source snapshot."
            )

        if not isinstance(criteria, dict):
            raise QualityInspectionConflictError(
                f"Missing acceptance criteria for {code}."
            )

        criteria_type = criteria.get("type")

        if criteria_type == "NUMERIC_RANGE":
            try:
                minimum = Decimal(str(criteria["minimum"]))
                maximum = Decimal(str(criteria["maximum"]))
            except (KeyError, InvalidOperation, ValueError) as exc:
                raise QualityInspectionConflictError(
                    f"Invalid numeric limits for {code}."
                ) from exc

            if not minimum.is_finite() or not maximum.is_finite():
                raise QualityInspectionConflictError(
                    f"Numeric limits for {code} must be finite."
                )

            if minimum > maximum:
                raise QualityInspectionConflictError(
                    f"Minimum exceeds maximum for {code}."
                )

            if not isinstance(criteria.get("inclusive", True), bool):
                raise QualityInspectionConflictError(
                    f"Invalid inclusive flag for {code}."
                )

        elif criteria_type == "ALLOWED_TEXT_VALUES":
            values = criteria.get("allowed_values")

            if (
                not isinstance(values, list)
                or not values
                or not all(
                    isinstance(value, str) and bool(value) and len(value) <= 500
                    for value in values
                )
            ):
                raise QualityInspectionConflictError(
                    f"Invalid allowed text values for {code}."
                )

            if len(values) != len(set(values)):
                raise QualityInspectionConflictError(
                    f"Duplicate allowed text values for {code}."
                )

        elif criteria_type != "PASS_FAIL":
            raise QualityInspectionConflictError(
                f"Unsupported acceptance criteria type for {code}."
            )

        required = item.get("required", True)

        if not isinstance(required, bool):
            raise QualityInspectionConflictError(
                f"Requirement required flag for {code} must be Boolean."
            )

        item["required"] = required
        seen.add(code)
        normalized.append(item)

    if require_internal and not any(
        item["requirement_scope_code"] == "INTERNAL" and item["required"]
        for item in normalized
    ):
        raise QualityInspectionConflictError(
            "An inspection plan needs at least one required internal test."
        )

    return normalized


def _merge_numeric_criteria(
    internal: dict[str, Any],
    customer: dict[str, Any],
    code: str,
) -> dict[str, Any]:
    """Return the intersection of internal and customer numeric ranges."""
    internal_min = Decimal(str(internal["minimum"]))
    customer_min = Decimal(str(customer["minimum"]))
    internal_max = Decimal(str(internal["maximum"]))
    customer_max = Decimal(str(customer["maximum"]))

    minimum = max(internal_min, customer_min)
    maximum = min(internal_max, customer_max)

    if minimum > maximum:
        raise QualityInspectionConflictError(
            f"Internal and customer numeric limits do not overlap for {code}."
        )

    internal_inclusive = internal.get("inclusive", True)
    customer_inclusive = customer.get("inclusive", True)

    minimum_inclusive = (internal_inclusive if internal_min == minimum else True) and (
        customer_inclusive if customer_min == minimum else True
    )

    maximum_inclusive = (internal_inclusive if internal_max == maximum else True) and (
        customer_inclusive if customer_max == maximum else True
    )

    if minimum == maximum and not (minimum_inclusive and maximum_inclusive):
        raise QualityInspectionConflictError(
            f"Internal and customer limits have no valid overlap for {code}."
        )

    return {
        "type": "NUMERIC_RANGE",
        "minimum": str(minimum),
        "maximum": str(maximum),
        "minimum_inclusive": minimum_inclusive,
        "maximum_inclusive": maximum_inclusive,
    }


def _effective_requirements(
    plan_snapshot: dict[str, Any],
    customer_snapshot: dict[str, Any] | None,
) -> list[dict[str, Any]]:
    """Combine internal and customer requirements without weakening either."""
    internal_items = _normalize_requirements(
        plan_snapshot,
        require_internal=True,
    )

    customer_items = (
        _normalize_requirements(
            customer_snapshot,
            require_internal=False,
        )
        if customer_snapshot is not None
        else []
    )

    internal_by_code = {item["measurement_code"]: item for item in internal_items}
    customer_by_code = {item["measurement_code"]: item for item in customer_items}

    ordered_codes = list(
        dict.fromkeys(
            [item["measurement_code"] for item in internal_items]
            + [item["measurement_code"] for item in customer_items]
        )
    )

    effective: list[dict[str, Any]] = []

    for code in ordered_codes:
        internal = internal_by_code.get(code)
        customer = customer_by_code.get(code)

        if internal is None:
            item = copy.deepcopy(customer)
            item["effective_requirement_sources"] = ["CUSTOMER"]
            effective.append(item)
            continue

        if customer is None:
            item = copy.deepcopy(internal)
            item["effective_requirement_sources"] = ["INTERNAL"]
            effective.append(item)
            continue

        internal_criteria = internal["acceptance_criteria"]
        customer_criteria = customer["acceptance_criteria"]

        if internal_criteria["type"] != customer_criteria["type"]:
            raise QualityInspectionConflictError(
                f"Internal and customer criteria types conflict for {code}."
            )

        merged = copy.deepcopy(internal)
        criteria_type = internal_criteria["type"]

        if criteria_type == "NUMERIC_RANGE":
            merged["acceptance_criteria"] = _merge_numeric_criteria(
                internal_criteria,
                customer_criteria,
                code,
            )

        elif criteria_type == "ALLOWED_TEXT_VALUES":
            allowed = sorted(
                set(internal_criteria["allowed_values"])
                & set(customer_criteria["allowed_values"])
            )

            if not allowed:
                raise QualityInspectionConflictError(
                    f"Internal and customer text criteria have no overlap for {code}."
                )

            merged["acceptance_criteria"] = {
                "type": "ALLOWED_TEXT_VALUES",
                "allowed_values": allowed,
            }

        # PASS_FAIL requires an explicit tester result for the same test.
        # A customer PASS_FAIL requirement cannot weaken that requirement.

        merged["required"] = internal["required"] or customer["required"]
        merged["effective_requirement_sources"] = [
            "INTERNAL",
            "CUSTOMER",
        ]
        merged["source_acceptance_criteria"] = {
            "internal": copy.deepcopy(internal_criteria),
            "customer": copy.deepcopy(customer_criteria),
        }

        internal_uom = internal.get("unit_of_measure_code")
        customer_uom = customer.get("unit_of_measure_code")

        if internal_uom and customer_uom and internal_uom != customer_uom:
            raise QualityInspectionConflictError(
                f"Internal and customer units conflict for {code}."
            )

        merged["unit_of_measure_code"] = internal_uom or customer_uom

        effective.append(merged)

    return effective


def start_quality_inspection(
    db: Session,
    *,
    organization_id: uuid.UUID,
    production_batch_reference_id: uuid.UUID,
    inspection_plan_reference_id: uuid.UUID,
    sampled_by_membership_id: uuid.UUID,
    sampled_at: datetime | None = None,
    sample_identifier: str | None = None,
    customer_requirement_snapshot: dict[str, Any] | None = None,
    source_snapshot: dict[str, Any] | None = None,
) -> StartedQualityInspection:
    """Start one physical sample against an effective inspection plan."""
    now = sampled_at or datetime.now(UTC)
    _require_aware(now, "sampled_at")

    if sample_identifier is not None and len(sample_identifier) > 100:
        raise QualityInspectionConflictError(
            "sample_identifier exceeds 100 characters."
        )

    _active_membership(
        db,
        organization_id=organization_id,
        membership_id=sampled_by_membership_id,
    )

    # Always lock the batch before inspection rows.
    batch = _lock_released_batch(
        db,
        organization_id=organization_id,
        batch_id=production_batch_reference_id,
    )

    plan = db.scalar(
        select(InspectionPlanReference).where(
            InspectionPlanReference.id == inspection_plan_reference_id,
            InspectionPlanReference.organization_id == organization_id,
        )
    )

    if plan is None:
        raise QualityInspectionNotFoundError("Inspection plan was not found.")

    if plan.product_reference_id != batch.product_reference_id:
        raise QualityInspectionConflictError(
            "The inspection plan does not apply to this batch's product."
        )

    # Only an explicitly active inspection plan is eligible for sampling.
    if plan.status != "ACTIVE":
        raise QualityInspectionConflictError("The inspection plan is not active.")

    if plan.effective_from is not None and now.date() < plan.effective_from:
        raise QualityInspectionConflictError(
            "The inspection plan is not yet effective."
        )

    if plan.effective_to is not None and now.date() > plan.effective_to:
        raise QualityInspectionConflictError("The inspection plan has expired.")

    _effective_requirements(
        plan.plan_snapshot,
        customer_requirement_snapshot,
    )

    in_progress = db.scalar(
        select(QualityInspection.id)
        .where(
            QualityInspection.organization_id == organization_id,
            QualityInspection.production_batch_reference_id == batch.id,
            QualityInspection.status == "IN_PROGRESS",
        )
        .limit(1)
    )

    if in_progress is not None:
        raise QualityInspectionConflictError(
            "Complete or cancel the current sample before starting another."
        )

    last_sequence = db.scalar(
        select(func.max(QualityInspection.sample_sequence)).where(
            QualityInspection.organization_id == organization_id,
            QualityInspection.production_batch_reference_id == batch.id,
        )
    )

    sequence = (last_sequence or 0) + 1
    inspection_id = uuid.uuid4()
    sample_number = f"SMP-{batch.batch_number}-{sequence:03d}"

    object_reference = _new_business_object_reference(
        db,
        organization_id=organization_id,
        object_type_code="QUALITY_INSPECTION",
        external_record_id=sample_number,
    )

    inspection = QualityInspection(
        id=inspection_id,
        organization_id=organization_id,
        business_object_reference_id=object_reference.id,
        production_batch_reference_id=batch.id,
        inspection_plan_reference_id=plan.id,
        sample_sequence=sequence,
        sample_identifier=sample_identifier,
        status="IN_PROGRESS",
        sampled_at=now,
        sampled_by_membership_id=sampled_by_membership_id,
        completed_at=None,
        inspection_plan_snapshot=copy.deepcopy(plan.plan_snapshot),
        customer_requirement_snapshot=copy.deepcopy(customer_requirement_snapshot),
        source_snapshot=copy.deepcopy(source_snapshot),
    )

    db.add(inspection)
    db.flush()

    return StartedQualityInspection(
        inspection_id=inspection.id,
        sample_number=sample_number,
        sample_sequence=sequence,
        status=inspection.status,
    )


def _evaluate_measurement(
    requirement: dict[str, Any],
    measurement: MeasurementInput,
) -> tuple[str, Decimal | None, str | None, str | None]:
    """Evaluate a measurement using server-side acceptance criteria."""
    criteria = requirement["acceptance_criteria"]
    criteria_type = criteria["type"]

    if measurement.numeric_value is not None and measurement.text_value is not None:
        raise QualityInspectionConflictError(
            "Supply either a numeric or text result, not both."
        )

    if criteria_type == "NUMERIC_RANGE":
        if measurement.numeric_value is None or measurement.text_value is not None:
            raise QualityInspectionConflictError("This test requires a numeric result.")

        expected_uom = requirement.get("unit_of_measure_code")

        if expected_uom and measurement.unit_of_measure_code != expected_uom:
            raise QualityInspectionConflictError(
                f"This test requires unit of measure {expected_uom}."
            )

        if (
            measurement.unit_of_measure_code is not None
            and len(measurement.unit_of_measure_code) > 20
        ):
            raise QualityInspectionConflictError(
                "Unit of measure exceeds 20 characters."
            )

        try:
            value = Decimal(str(measurement.numeric_value))
        except (InvalidOperation, ValueError) as exc:
            raise QualityInspectionConflictError(
                "Invalid numeric measurement."
            ) from exc

        if not value.is_finite():
            raise QualityInspectionConflictError("Numeric measurement must be finite.")

        if value.copy_abs() >= MAX_NUMERIC_VALUE:
            raise QualityInspectionConflictError(
                "Numeric measurement exceeds NUMERIC(18,6) precision."
            )

        try:
            if value.quantize(NUMERIC_QUANTUM) != value:
                raise QualityInspectionConflictError(
                    "Numeric measurement supports at most six decimal places."
                )
        except InvalidOperation as exc:
            raise QualityInspectionConflictError(
                "Numeric measurement exceeds supported precision."
            ) from exc

        minimum = Decimal(str(criteria["minimum"]))
        maximum = Decimal(str(criteria["maximum"]))

        minimum_inclusive = criteria.get(
            "minimum_inclusive",
            criteria.get("inclusive", True),
        )
        maximum_inclusive = criteria.get(
            "maximum_inclusive",
            criteria.get("inclusive", True),
        )

        passed = (value >= minimum if minimum_inclusive else value > minimum) and (
            value <= maximum if maximum_inclusive else value < maximum
        )

        return (
            "PASS" if passed else "FAIL",
            value,
            None,
            measurement.unit_of_measure_code,
        )

    if criteria_type == "ALLOWED_TEXT_VALUES":
        if measurement.text_value is None or measurement.numeric_value is not None:
            raise QualityInspectionConflictError("This test requires a text result.")

        if len(measurement.text_value) > 500:
            raise QualityInspectionConflictError(
                "Text measurement exceeds 500 characters."
            )

        allowed = criteria["allowed_values"]
        passed = measurement.text_value in allowed

        return (
            "PASS" if passed else "FAIL",
            None,
            measurement.text_value,
            None,
        )

    if criteria_type == "PASS_FAIL":
        if not isinstance(measurement.tester_passed, bool):
            raise QualityInspectionConflictError(
                "A tester must explicitly record Boolean PASS or FAIL."
            )

        if measurement.numeric_value is not None or measurement.text_value is not None:
            raise QualityInspectionConflictError(
                "A PASS_FAIL test accepts the tester's PASS/FAIL result, "
                "not a numeric or text value."
            )

        result = "PASS" if measurement.tester_passed else "FAIL"

        return result, None, result, None

    raise QualityInspectionConflictError("Unsupported acceptance criteria type.")


def record_inspection_measurement(
    db: Session,
    *,
    organization_id: uuid.UUID,
    quality_inspection_id: uuid.UUID,
    measurement: MeasurementInput,
    failure_reason_code: str = "SPECIFICATION_FAILURE",
    failure_description: str | None = None,
) -> RecordedInspectionMeasurement:
    """Record one result and atomically create NC plus hold on first failure."""
    _require_aware(measurement.measured_at, "measured_at")

    if (
        not isinstance(measurement.measurement_code, str)
        or not measurement.measurement_code.strip()
        or len(measurement.measurement_code) > 100
    ):
        raise QualityInspectionConflictError("Invalid measurement_code.")

    if measurement.source_snapshot is not None and not isinstance(
        measurement.source_snapshot, dict
    ):
        raise QualityInspectionConflictError(
            "Measurement source_snapshot must be an object."
        )

    if failure_description is not None and (
        not isinstance(failure_description, str)
        or not failure_description.strip()
        or len(failure_description) > 2000
    ):
        raise QualityInspectionConflictError(
            "Failure description must contain 1–2000 characters."
        )

    _active_membership(
        db,
        organization_id=organization_id,
        membership_id=measurement.measured_by_membership_id,
    )

    # Read the batch identifier without locking the inspection.
    # This permits a consistent batch-first, inspection-second lock order.
    inspection_batch_id = db.scalar(
        select(QualityInspection.production_batch_reference_id).where(
            QualityInspection.id == quality_inspection_id,
            QualityInspection.organization_id == organization_id,
        )
    )

    if inspection_batch_id is None:
        raise QualityInspectionNotFoundError("Quality inspection was not found.")

    batch = _lock_released_batch(
        db,
        organization_id=organization_id,
        batch_id=inspection_batch_id,
    )

    inspection = db.scalar(
        select(QualityInspection)
        .where(
            QualityInspection.id == quality_inspection_id,
            QualityInspection.organization_id == organization_id,
            QualityInspection.production_batch_reference_id == batch.id,
        )
        .with_for_update()
    )

    if inspection is None:
        raise QualityInspectionNotFoundError("Quality inspection was not found.")

    if inspection.status != "IN_PROGRESS":
        raise QualityInspectionConflictError(
            "Measurements can only be recorded for an in-progress inspection."
        )

    requirements = _effective_requirements(
        inspection.inspection_plan_snapshot,
        inspection.customer_requirement_snapshot,
    )

    requirement = next(
        (
            item
            for item in requirements
            if item["measurement_code"] == measurement.measurement_code
        ),
        None,
    )

    if requirement is None:
        raise QualityInspectionConflictError(
            f"Measurement {measurement.measurement_code} "
            "is not in the frozen requirements."
        )

    duplicate = db.scalar(
        select(InspectionMeasurement.id)
        .where(
            InspectionMeasurement.organization_id == organization_id,
            InspectionMeasurement.quality_inspection_id == inspection.id,
            InspectionMeasurement.measurement_code == measurement.measurement_code,
        )
        .limit(1)
    )

    if duplicate is not None:
        raise QualityInspectionConflictError(
            f"Measurement {measurement.measurement_code} has already been recorded."
        )

    result_code, numeric_value, text_value, uom = _evaluate_measurement(
        requirement, measurement
    )

    # Validate all failure inputs before the first measurement write.
    if result_code == "FAIL" and failure_reason_code not in NONCONFORMANCE_REASON_CODES:
        raise QualityInspectionConflictError("Invalid nonconformance reason code.")

    last_sequence = db.scalar(
        select(func.max(InspectionMeasurement.measurement_sequence)).where(
            InspectionMeasurement.organization_id == organization_id,
            InspectionMeasurement.quality_inspection_id == inspection.id,
        )
    )

    sequence = (last_sequence or 0) + 1

    result = InspectionMeasurement(
        id=uuid.uuid4(),
        organization_id=organization_id,
        quality_inspection_id=inspection.id,
        measurement_sequence=sequence,
        measurement_code=requirement["measurement_code"],
        measurement_name=requirement["measurement_name"],
        requirement_scope_code=requirement["requirement_scope_code"],
        test_method_code=requirement.get("test_method_code"),
        result_value_numeric=numeric_value,
        result_value_text=text_value,
        unit_of_measure_code=uom,
        result_code=result_code,
        measured_at=measurement.measured_at,
        measured_by_membership_id=measurement.measured_by_membership_id,
        requirement_snapshot=copy.deepcopy(requirement),
        source_snapshot=copy.deepcopy(measurement.source_snapshot),
    )

    db.add(result)
    db.flush()

    if result_code == "FAIL":
        inspection.status = "FAILED"
        inspection.completed_at = measurement.measured_at

        evidence = {
            "inspection_id": str(inspection.id),
            "batch_id": str(batch.id),
            "plan_snapshot": copy.deepcopy(inspection.inspection_plan_snapshot),
            "customer_requirement_snapshot": copy.deepcopy(
                inspection.customer_requirement_snapshot
            ),
            "failed_measurement": {
                "measurement_code": result.measurement_code,
                "measurement_name": result.measurement_name,
                "result_code": result.result_code,
                "numeric_value": (
                    str(result.result_value_numeric)
                    if result.result_value_numeric is not None
                    else None
                ),
                "text_value": result.result_value_text,
                "unit_of_measure_code": result.unit_of_measure_code,
                "requirement_snapshot": copy.deepcopy(result.requirement_snapshot),
                "measured_at": result.measured_at.isoformat(),
                "measured_by_membership_id": str(result.measured_by_membership_id),
            },
        }

        nonconformance_id = _uuid7()
        nonconformance_number = f"NC-{nonconformance_id}"

        nc_reference = _new_business_object_reference(
            db,
            organization_id=organization_id,
            object_type_code="QUALITY_NONCONFORMANCE",
            external_record_id=nonconformance_number,
        )

        description = failure_description or (
            f"Inspection failed requirement {result.measurement_code}."
        )

        nonconformance = Nonconformance(
            id=nonconformance_id,
            organization_id=organization_id,
            business_object_reference_id=nc_reference.id,
            production_batch_reference_id=batch.id,
            quality_inspection_id=inspection.id,
            nonconformance_number=nonconformance_number,
            status="OPEN",
            reason_code=failure_reason_code,
            # Existing schema requires severity. It has no business effect.
            severity_code="LOW",
            description=description,
            detected_at=measurement.measured_at,
            detected_by_membership_id=measurement.measured_by_membership_id,
            failure_evidence_snapshot=evidence,
        )

        db.add(nonconformance)
        db.flush()

        hold_id = _uuid7()
        hold_number = f"QH-{hold_id}"

        hold_reference = _new_business_object_reference(
            db,
            organization_id=organization_id,
            object_type_code="QUALITY_HOLD",
            external_record_id=hold_number,
        )

        hold = QualityHold(
            id=hold_id,
            organization_id=organization_id,
            business_object_reference_id=hold_reference.id,
            production_batch_reference_id=batch.id,
            nonconformance_id=nonconformance.id,
            hold_number=hold_number,
            status="ACTIVE",
            hold_reason_code="FAILED_INSPECTION",
            hold_description=(
                "Batch held after failed inspection requirement "
                f"{result.measurement_code}."
            ),
            placed_at=measurement.measured_at,
            placed_by_membership_id=measurement.measured_by_membership_id,
        )

        db.add(hold)
        db.flush()

        return RecordedInspectionMeasurement(
            measurement_id=result.id,
            measurement_sequence=sequence,
            result_code=result_code,
            inspection_status=inspection.status,
            nonconformance_number=nonconformance_number,
            hold_number=hold_number,
        )

    recorded_codes = set(
        db.scalars(
            select(InspectionMeasurement.measurement_code).where(
                InspectionMeasurement.organization_id == organization_id,
                InspectionMeasurement.quality_inspection_id == inspection.id,
                InspectionMeasurement.result_code == "PASS",
            )
        ).all()
    )

    required_codes = {
        item["measurement_code"] for item in requirements if item["required"]
    }

    if required_codes.issubset(recorded_codes):
        inspection.status = "PASSED"
        inspection.completed_at = measurement.measured_at
        db.flush()

    return RecordedInspectionMeasurement(
        measurement_id=result.id,
        measurement_sequence=sequence,
        result_code=result_code,
        inspection_status=inspection.status,
    )


def get_quality_inspection(
    db: Session,
    *,
    organization_id: uuid.UUID,
    quality_inspection_id: uuid.UUID,
) -> QualityInspectionDetail:
    """Return one tenant-scoped inspection and its ordered measurements."""
    inspection = db.scalar(
        select(QualityInspection).where(
            QualityInspection.id == quality_inspection_id,
            QualityInspection.organization_id == organization_id,
        )
    )

    if inspection is None:
        raise QualityInspectionNotFoundError("Quality inspection was not found.")

    measurements = tuple(
        db.scalars(
            select(InspectionMeasurement)
            .where(
                InspectionMeasurement.organization_id == organization_id,
                InspectionMeasurement.quality_inspection_id == inspection.id,
            )
            .order_by(InspectionMeasurement.measurement_sequence)
        ).all()
    )

    return QualityInspectionDetail(
        inspection=inspection,
        measurements=measurements,
    )


def _approved_coa_chunk_sets(
    db: Session,
    *,
    organization_id: UUID,
    batch: ProductionBatchReference,
) -> tuple[UUID, ...]:
    """Return only current, approved, embedded COA chunk sets for this batch."""
    latest_decision_sequence = (
        select(func.max(DocumentRetrievalDecision.decision_sequence))
        .where(
            DocumentRetrievalDecision.organization_id
            == DocumentChunkSet.organization_id,
            DocumentRetrievalDecision.chunk_set_id == DocumentChunkSet.id,
        )
        .correlate(DocumentChunkSet)
        .scalar_subquery()
    )
    latest_available_version = (
        select(func.max(DocumentVersion.version_number))
        .where(
            DocumentVersion.organization_id == DocumentChunkSet.organization_id,
            DocumentVersion.document_id == DocumentChunkSet.document_id,
            DocumentVersion.status == "AVAILABLE",
        )
        .correlate(DocumentChunkSet)
        .scalar_subquery()
    )
    statement = (
        select(DocumentChunkSet.id)
        .join(
            DocumentProductionBatch,
            and_(
                DocumentProductionBatch.organization_id
                == DocumentChunkSet.organization_id,
                DocumentProductionBatch.document_id == DocumentChunkSet.document_id,
                or_(
                    DocumentProductionBatch.document_version_id.is_(None),
                    DocumentProductionBatch.document_version_id
                    == DocumentChunkSet.document_version_id,
                ),
            ),
        )
        .join(
            Document,
            and_(
                Document.organization_id == DocumentChunkSet.organization_id,
                Document.id == DocumentChunkSet.document_id,
            ),
        )
        .join(
            DocumentVersion,
            and_(
                DocumentVersion.organization_id == DocumentChunkSet.organization_id,
                DocumentVersion.document_id == DocumentChunkSet.document_id,
                DocumentVersion.id == DocumentChunkSet.document_version_id,
            ),
        )
        .join(
            DocumentExtraction,
            and_(
                DocumentExtraction.organization_id == DocumentChunkSet.organization_id,
                DocumentExtraction.document_id == DocumentChunkSet.document_id,
                DocumentExtraction.document_version_id
                == DocumentChunkSet.document_version_id,
                DocumentExtraction.id == DocumentChunkSet.extraction_id,
            ),
        )
        .join(
            DocumentRetrievalDecision,
            and_(
                DocumentRetrievalDecision.organization_id
                == DocumentChunkSet.organization_id,
                DocumentRetrievalDecision.chunk_set_id == DocumentChunkSet.id,
                DocumentRetrievalDecision.decision_sequence
                == latest_decision_sequence,
                DocumentRetrievalDecision.decision_type == "APPROVED",
            ),
        )
        .where(
            DocumentProductionBatch.organization_id == organization_id,
            DocumentProductionBatch.production_batch_reference_id == batch.id,
            DocumentProductionBatch.purpose == "COA",
            DocumentProductionBatch.status == "ACTIVE",
            Document.document_type.in_(("COA", "CERTIFICATE_OF_ANALYSIS")),
            Document.status == "ACTIVE",
            or_(Document.facility_id.is_(None), Document.facility_id == batch.facility_id),
            DocumentVersion.status == "AVAILABLE",
            DocumentVersion.version_number == latest_available_version,
            DocumentExtraction.status == "SUCCEEDED",
            DocumentChunkSet.scope_code == "MQT_QUALITY",
            DocumentChunkSet.status == "CHUNKED",
            DocumentChunkSet.embedding_status == "EMBEDDED",
            or_(
                DocumentChunkSet.facility_id.is_(None),
                DocumentChunkSet.facility_id == batch.facility_id,
            ),
        )
        .order_by(DocumentChunkSet.id)
    )
    return tuple(db.scalars(statement).all())



def get_quality_sample_investigation(
    db: Session,
    *,
    organization_id: uuid.UUID,
    sample_number: str,
) -> QualitySampleInvestigation:
    """Return a tenant-scoped investigation for a human-readable Sample Number."""

    sample_reference = db.scalar(
        select(BusinessObjectReference).where(
            BusinessObjectReference.organization_id == organization_id,
            BusinessObjectReference.source_system_code == "ENTERPRISE_FLOW_AI",
            BusinessObjectReference.object_type_code == "QUALITY_INSPECTION",
            BusinessObjectReference.external_record_id == sample_number,
        )
    )

    if sample_reference is None:
        raise QualityInspectionNotFoundError("Quality sample was not found.")

    inspection = db.scalar(
        select(QualityInspection).where(
            QualityInspection.organization_id == organization_id,
            QualityInspection.business_object_reference_id == sample_reference.id,
        )
    )

    if inspection is None:
        raise QualityInspectionNotFoundError("Quality sample was not found.")

    batch = db.scalar(
        select(ProductionBatchReference).where(
            ProductionBatchReference.organization_id == organization_id,
            ProductionBatchReference.id == inspection.production_batch_reference_id,
        )
    )

    if batch is None:
        raise QualityInspectionNotFoundError("Quality sample was not found.")

    product = db.scalar(
        select(ProductReference).where(
            ProductReference.organization_id == organization_id,
            ProductReference.id == batch.product_reference_id,
        )
    )

    facility = db.scalar(
        select(Facility).where(
            Facility.organization_id == organization_id,
            Facility.id == batch.facility_id,
        )
    )

    inspection_plan = db.scalar(
        select(InspectionPlanReference).where(
            InspectionPlanReference.organization_id == organization_id,
            InspectionPlanReference.id == inspection.inspection_plan_reference_id,
        )
    )

    if product is None or facility is None or inspection_plan is None:
        raise QualityInspectionNotFoundError("Quality sample was not found.")

    measurements = tuple(
        db.scalars(
            select(InspectionMeasurement)
            .where(
                InspectionMeasurement.organization_id == organization_id,
                InspectionMeasurement.quality_inspection_id == inspection.id,
            )
            .order_by(InspectionMeasurement.measurement_sequence)
        ).all()
    )

    nonconformance = db.scalar(
        select(Nonconformance).where(
            Nonconformance.organization_id == organization_id,
            Nonconformance.quality_inspection_id == inspection.id,
        )
    )

    quality_hold = None
    dispositions: tuple[QualityDisposition, ...] = ()
    approval_requests: tuple[ApprovalRequest, ...] = ()
    approval_assignments: tuple[ApprovalAssignment, ...] = ()

    if nonconformance is not None:
        quality_hold = db.scalar(
            select(QualityHold).where(
                QualityHold.organization_id == organization_id,
                QualityHold.nonconformance_id == nonconformance.id,
            )
        )

        dispositions = tuple(
            db.scalars(
                select(QualityDisposition)
                .where(
                    QualityDisposition.organization_id == organization_id,
                    QualityDisposition.nonconformance_id == nonconformance.id,
                )
                .order_by(QualityDisposition.proposed_at.desc())
            ).all()
        )

        approval_request_ids = [item.approval_request_id for item in dispositions]

        if approval_request_ids:
            approval_requests = tuple(
                db.scalars(
                    select(ApprovalRequest)
                    .where(
                        ApprovalRequest.organization_id == organization_id,
                        ApprovalRequest.id.in_(approval_request_ids),
                    )
                    .order_by(ApprovalRequest.submitted_at.desc())
                ).all()
            )

            approval_assignments = tuple(
                db.scalars(
                    select(ApprovalAssignment)
                    .where(
                        ApprovalAssignment.organization_id == organization_id,
                        ApprovalAssignment.approval_request_id.in_(
                            approval_request_ids
                        ),
                    )
                    .order_by(
                        ApprovalAssignment.assigned_at,
                        ApprovalAssignment.assignment_order,
                    )
                ).all()
            )

    evidence_gaps = (
        ()
        if _approved_coa_chunk_sets(
            db,
            organization_id=organization_id,
            batch=batch,
        )
        else (
            "No approved Certificate of Analysis (COA) is linked to this production batch.",
        )
    )

    return QualitySampleInvestigation(
        sample_number=sample_number,
        inspection=inspection,
        batch=batch,
        product=product,
        facility=facility,
        inspection_plan=inspection_plan,
        inspection_plan_snapshot=inspection.inspection_plan_snapshot,
        customer_requirement_snapshot=inspection.customer_requirement_snapshot,
        measurements=measurements,
        nonconformance=nonconformance,
        quality_hold=quality_hold,
        dispositions=dispositions,
        approval_requests=approval_requests,
        approval_assignments=approval_assignments,
        evidence_gaps=evidence_gaps,
    )
