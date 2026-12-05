from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest
from pydantic import ValidationError

from enterprise_flow_ai_api.api.schemas.quality import (
    InspectionMeasurementRecordedResponse,
    InspectionMeasurementRequest,
    QualityInspectionStartedResponse,
    QualityInspectionStartRequest,
)


def test_start_request_accepts_valid_payload() -> None:
    request = QualityInspectionStartRequest(
        inspection_plan_reference_id=uuid4(),
        sampled_at=datetime.now(UTC),
        sample_identifier="SAMPLE-001",
        customer_requirement_snapshot={"requirements": []},
        source_snapshot={"source": "test"},
    )

    assert request.sample_identifier == "SAMPLE-001"


def test_start_request_allows_optional_fields() -> None:
    request = QualityInspectionStartRequest(
        inspection_plan_reference_id=uuid4(),
    )

    assert request.sampled_at is None
    assert request.sample_identifier is None


def test_start_request_rejects_naive_timestamp() -> None:
    with pytest.raises(ValidationError, match="timezone-aware"):
        QualityInspectionStartRequest(
            inspection_plan_reference_id=uuid4(),
            sampled_at=datetime(2026, 11, 30, 12, 0, 0),
        )


@pytest.mark.parametrize(
    "protected_field",
    [
        "organization_id",
        "sampled_by_membership_id",
        "facility_id",
    ],
)
def test_start_request_rejects_client_controlled_identity(
    protected_field: str,
) -> None:
    payload = {
        "inspection_plan_reference_id": str(uuid4()),
        protected_field: str(uuid4()),
    }

    with pytest.raises(ValidationError):
        QualityInspectionStartRequest.model_validate(payload)


def test_measurement_request_accepts_numeric_result() -> None:
    request = InspectionMeasurementRequest(
        measurement_code="VISCOSITY",
        measured_at=datetime.now(UTC),
        numeric_value=Decimal("125.50"),
        unit_of_measure_code="CP",
    )

    assert request.numeric_value == Decimal("125.50")


def test_measurement_request_accepts_text_result() -> None:
    request = InspectionMeasurementRequest(
        measurement_code="COLOR",
        measured_at=datetime.now(UTC),
        text_value="AMBER",
    )

    assert request.text_value == "AMBER"


def test_measurement_request_accepts_tester_boolean() -> None:
    request = InspectionMeasurementRequest(
        measurement_code="VISUAL_CHECK",
        measured_at=datetime.now(UTC),
        tester_passed=True,
    )

    assert request.tester_passed is True


def test_measurement_request_rejects_no_result_input() -> None:
    with pytest.raises(ValidationError, match="exactly one"):
        InspectionMeasurementRequest(
            measurement_code="VISCOSITY",
            measured_at=datetime.now(UTC),
        )


def test_measurement_request_rejects_multiple_result_inputs() -> None:
    with pytest.raises(ValidationError, match="exactly one"):
        InspectionMeasurementRequest(
            measurement_code="VISCOSITY",
            measured_at=datetime.now(UTC),
            numeric_value=Decimal(125),
            text_value="125",
        )


def test_measurement_request_rejects_naive_timestamp() -> None:
    with pytest.raises(ValidationError, match="timezone-aware"):
        InspectionMeasurementRequest(
            measurement_code="VISCOSITY",
            measured_at=datetime(2026, 11, 30, 12, 0, 0),
            numeric_value=Decimal(125),
        )


def test_measurement_request_rejects_client_result_code() -> None:
    with pytest.raises(ValidationError, match="result_code"):
        InspectionMeasurementRequest(
            measurement_code="VISCOSITY",
            measured_at=datetime.now(UTC),
            numeric_value=Decimal(125),
            result_code="PASS",
        )


@pytest.mark.parametrize(
    "protected_field",
    [
        "organization_id",
        "measured_by_membership_id",
        "facility_id",
    ],
)
def test_measurement_request_rejects_client_controlled_identity(
    protected_field: str,
) -> None:
    payload = {
        "measurement_code": "VISCOSITY",
        "measured_at": datetime.now(UTC).isoformat(),
        "numeric_value": "125",
        protected_field: str(uuid4()),
    }

    with pytest.raises(ValidationError):
        InspectionMeasurementRequest.model_validate(payload)


def test_measurement_request_rejects_invalid_failure_reason() -> None:
    with pytest.raises(ValidationError, match="failure_reason_code"):
        InspectionMeasurementRequest(
            measurement_code="VISCOSITY",
            measured_at=datetime.now(UTC),
            numeric_value=Decimal(125),
            failure_reason_code="UNAPPROVED_REASON",
        )


def test_start_response_validates_service_result() -> None:
    response = QualityInspectionStartedResponse(
        inspection_id=uuid4(),
        sample_number="SMP-BAT-2026-000125-001",
        sample_sequence=1,
        status="IN_PROGRESS",
    )

    assert response.sample_sequence == 1


def test_measurement_response_supports_failure_details() -> None:
    response = InspectionMeasurementRecordedResponse(
        measurement_id=uuid4(),
        measurement_sequence=1,
        result_code="FAIL",
        inspection_status="FAILED",
        nonconformance_number="NC-001",
        hold_number="QH-001",
    )

    assert response.result_code == "FAIL"
    assert response.hold_number == "QH-001"
