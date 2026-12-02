"""HTTP-level tests for the Quality inspection API."""

from datetime import UTC, date, datetime
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from enterprise_flow_ai_api.ai.exceptions import (
    AIConfigurationError,
    AIProviderError,
    AITimeoutError,
)
from enterprise_flow_ai_api.ai.models import AIResponse
from enterprise_flow_ai_api.api import dependencies
from enterprise_flow_ai_api.api.dependencies import get_current_principal
from enterprise_flow_ai_api.api.v1 import quality as quality_api
from enterprise_flow_ai_api.db.session import get_db
from enterprise_flow_ai_api.main import app
from enterprise_flow_ai_api.services.mqt.quality_disposition_service import (
    QualityDispositionAuthorizationError,
    QualityDispositionConflictError,
    QualityDispositionNotFoundError,
)
from enterprise_flow_ai_api.services.mqt.quality_inspection_service import (
    QualityInspectionConflictError,
    QualityInspectionNotFoundError,
)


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


@pytest.fixture
def unauthenticated_client(db):
    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides.pop(get_current_principal, None)

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()


def start_payload(**overrides):
    payload = {
        "inspection_plan_reference_id": str(uuid4()),
        "sampled_at": datetime.now(UTC).isoformat(),
        "sample_identifier": "SAMPLE-001",
    }
    payload.update(overrides)
    return payload


def measurement_payload(**overrides):
    payload = {
        "measurement_code": "PH",
        "measured_at": datetime.now(UTC).isoformat(),
        "numeric_value": "7.25",
        "unit_of_measure_code": "PH",
    }
    payload.update(overrides)
    return payload


def test_start_inspection_returns_created_and_uses_principal_context(
    client,
    db,
    principal,
    monkeypatch,
):
    batch_id = uuid4()
    inspection_id = uuid4()
    batch = SimpleNamespace(id=batch_id)
    service_result = SimpleNamespace(
        inspection_id=inspection_id,
        sample_number="SMP-BAT-2026-000125-001",
        sample_sequence=1,
        status="IN_PROGRESS",
    )

    authorize = Mock(return_value=batch)
    start = Mock(return_value=service_result)

    monkeypatch.setattr(quality_api, "authorize_production_batch", authorize)
    monkeypatch.setattr(quality_api, "start_quality_inspection", start)

    response = client.post(
        f"/api/v1/quality/production-batches/{batch_id}/inspections",
        json=start_payload(),
    )

    assert response.status_code == 201
    assert response.json() == {
        "inspection_id": str(inspection_id),
        "sample_number": "SMP-BAT-2026-000125-001",
        "sample_sequence": 1,
        "status": "IN_PROGRESS",
    }

    authorize.assert_called_once_with(
        db,
        principal=principal,
        batch_id=batch_id,
        permission_code="quality.inspections.create",
    )

    service_kwargs = start.call_args.kwargs
    assert service_kwargs["organization_id"] == principal.organization.id
    assert service_kwargs["production_batch_reference_id"] == batch_id
    assert service_kwargs["sampled_by_membership_id"] == principal.membership.id

    db.commit.assert_called_once()
    db.rollback.assert_not_called()


def test_start_inspection_returns_404_for_missing_or_foreign_batch(
    client,
    db,
    monkeypatch,
):
    monkeypatch.setattr(
        quality_api,
        "authorize_production_batch",
        Mock(
            side_effect=HTTPException(
                status_code=404,
                detail="Production batch was not found.",
            )
        ),
    )
    start = Mock()
    monkeypatch.setattr(quality_api, "start_quality_inspection", start)

    response = client.post(
        f"/api/v1/quality/production-batches/{uuid4()}/inspections",
        json=start_payload(),
    )

    assert response.status_code == 404
    start.assert_not_called()
    db.commit.assert_not_called()
    db.rollback.assert_called_once()


def test_start_inspection_maps_service_not_found_to_404(
    client,
    db,
    monkeypatch,
):
    batch = SimpleNamespace(id=uuid4())
    monkeypatch.setattr(
        quality_api,
        "authorize_production_batch",
        Mock(return_value=batch),
    )
    monkeypatch.setattr(
        quality_api,
        "start_quality_inspection",
        Mock(
            side_effect=QualityInspectionNotFoundError("Inspection plan was not found.")
        ),
    )

    response = client.post(
        f"/api/v1/quality/production-batches/{batch.id}/inspections",
        json=start_payload(),
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Inspection plan was not found."
    db.commit.assert_not_called()
    db.rollback.assert_called_once()


def test_measurement_returns_created_and_records_failure_details(
    client,
    db,
    principal,
    monkeypatch,
):
    inspection_id = uuid4()
    measurement_id = uuid4()

    authorize = Mock(return_value=SimpleNamespace(id=uuid4()))
    record = Mock(
        return_value=SimpleNamespace(
            measurement_id=measurement_id,
            measurement_sequence=1,
            result_code="FAIL",
            inspection_status="FAILED",
            nonconformance_number="NC-001",
            hold_number="QH-001",
        )
    )

    monkeypatch.setattr(quality_api, "authorize_quality_inspection", authorize)
    monkeypatch.setattr(
        quality_api,
        "record_inspection_measurement",
        record,
    )

    response = client.post(
        f"/api/v1/quality/inspections/{inspection_id}/measurements",
        json=measurement_payload(
            failure_reason_code="PRODUCT_MISMATCH",
            failure_description="Incorrect product specification.",
        ),
    )

    assert response.status_code == 201
    assert response.json() == {
        "measurement_id": str(measurement_id),
        "measurement_sequence": 1,
        "result_code": "FAIL",
        "inspection_status": "FAILED",
        "nonconformance_number": "NC-001",
        "hold_number": "QH-001",
    }

    authorize.assert_called_once_with(
        db,
        principal=principal,
        inspection_id=inspection_id,
        permission_code="quality.inspections.measurements.record",
    )

    service_kwargs = record.call_args.kwargs
    assert service_kwargs["organization_id"] == principal.organization.id
    assert service_kwargs["quality_inspection_id"] == inspection_id
    assert (
        service_kwargs["measurement"].measured_by_membership_id
        == principal.membership.id
    )
    assert service_kwargs["failure_reason_code"] == "PRODUCT_MISMATCH"
    assert service_kwargs["failure_description"] == "Incorrect product specification."
    assert service_kwargs["measurement"].numeric_value == Decimal("7.25")

    db.commit.assert_called_once()
    db.rollback.assert_not_called()


def test_measurement_returns_403_when_permission_is_denied(
    client,
    db,
    monkeypatch,
):
    inspection_id = uuid4()
    monkeypatch.setattr(
        quality_api,
        "authorize_quality_inspection",
        Mock(
            side_effect=HTTPException(
                status_code=403,
                detail="The required permission is not assigned.",
            )
        ),
    )
    record = Mock()
    monkeypatch.setattr(
        quality_api,
        "record_inspection_measurement",
        record,
    )

    response = client.post(
        f"/api/v1/quality/inspections/{inspection_id}/measurements",
        json=measurement_payload(),
    )

    assert response.status_code == 403
    record.assert_not_called()
    db.commit.assert_not_called()
    db.rollback.assert_called_once()


def test_measurement_maps_service_conflict_to_409(
    client,
    db,
    monkeypatch,
):
    monkeypatch.setattr(
        quality_api,
        "authorize_quality_inspection",
        Mock(return_value=SimpleNamespace(id=uuid4())),
    )
    monkeypatch.setattr(
        quality_api,
        "record_inspection_measurement",
        Mock(
            side_effect=QualityInspectionConflictError(
                "The inspection is not in progress."
            )
        ),
    )

    response = client.post(
        f"/api/v1/quality/inspections/{uuid4()}/measurements",
        json=measurement_payload(),
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "The inspection is not in progress."
    db.commit.assert_not_called()
    db.rollback.assert_called_once()


def test_measurement_rejects_client_supplied_result_code(
    client,
    db,
    monkeypatch,
):
    record = Mock()
    monkeypatch.setattr(
        quality_api,
        "record_inspection_measurement",
        record,
    )

    response = client.post(
        f"/api/v1/quality/inspections/{uuid4()}/measurements",
        json=measurement_payload(result_code="PASS"),
    )

    assert response.status_code == 422
    record.assert_not_called()
    db.commit.assert_not_called()


def test_read_inspection_returns_detail_and_uses_no_locks(
    client,
    db,
    principal,
    monkeypatch,
):
    inspection_id = uuid4()
    batch_id = uuid4()
    plan_id = uuid4()
    sampled_at = datetime.now(UTC)
    measured_at = datetime.now(UTC)
    measurement_id = uuid4()

    inspection = SimpleNamespace(
        id=inspection_id,
        production_batch_reference_id=batch_id,
        inspection_plan_reference_id=plan_id,
        sample_sequence=2,
        sample_identifier="SAMPLE-002",
        status="IN_PROGRESS",
        sampled_at=sampled_at,
        sampled_by_membership_id=principal.membership.id,
        completed_at=None,
    )
    measurement = SimpleNamespace(
        id=measurement_id,
        measurement_sequence=1,
        measurement_code="PH",
        measurement_name="pH",
        requirement_scope_code="INTERNAL",
        test_method_code="PH-METER",
        result_value_numeric=Decimal("7.25"),
        result_value_text=None,
        unit_of_measure_code="PH",
        result_code="PASS",
        measured_at=measured_at,
        measured_by_membership_id=principal.membership.id,
    )

    authorize = Mock(return_value=SimpleNamespace(id=batch_id))
    get_detail = Mock(
        return_value=SimpleNamespace(
            inspection=inspection,
            measurements=(measurement,),
        )
    )

    monkeypatch.setattr(quality_api, "authorize_quality_inspection", authorize)
    monkeypatch.setattr(quality_api, "get_quality_inspection", get_detail)

    response = client.get(f"/api/v1/quality/inspections/{inspection_id}")

    assert response.status_code == 200
    body = response.json()
    assert body["inspection_id"] == str(inspection_id)
    assert body["production_batch_reference_id"] == str(batch_id)
    assert body["inspection_plan_reference_id"] == str(plan_id)
    assert body["sample_sequence"] == 2
    assert body["measurements"][0]["measurement_id"] == str(measurement_id)
    assert body["measurements"][0]["measurement_code"] == "PH"
    assert body["measurements"][0]["result_code"] == "PASS"

    authorize.assert_called_once_with(
        db,
        principal=principal,
        inspection_id=inspection_id,
        permission_code="quality.inspections.read",
        lock=False,
    )
    get_detail.assert_called_once_with(
        db,
        organization_id=principal.organization.id,
        quality_inspection_id=inspection_id,
    )


def test_read_inspection_maps_service_not_found_to_404(
    client,
    db,
    monkeypatch,
):
    monkeypatch.setattr(
        quality_api,
        "authorize_quality_inspection",
        Mock(return_value=SimpleNamespace(id=uuid4())),
    )
    monkeypatch.setattr(
        quality_api,
        "get_quality_inspection",
        Mock(
            side_effect=QualityInspectionNotFoundError(
                "Quality inspection was not found."
            )
        ),
    )

    response = client.get(f"/api/v1/quality/inspections/{uuid4()}")

    assert response.status_code == 404
    db.rollback.assert_called_once()


def test_unauthenticated_request_returns_401(unauthenticated_client):
    response = unauthenticated_client.get(f"/api/v1/quality/inspections/{uuid4()}")

    assert response.status_code == 401


def test_unsafe_request_rejects_invalid_csrf_token(
    db,
    monkeypatch,
):
    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides.pop(get_current_principal, None)

    monkeypatch.setattr(
        dependencies,
        "validate_application_session",
        Mock(return_value=SimpleNamespace()),
    )
    monkeypatch.setattr(
        dependencies,
        "verify_application_csrf_token",
        Mock(return_value=False),
    )

    with TestClient(app) as test_client:
        test_client.cookies.set("ef_session", "test-session")
        test_client.cookies.set("ef_csrf", "invalid-csrf")

        response = test_client.post(
            f"/api/v1/quality/production-batches/{uuid4()}/inspections",
            headers={"X-CSRF-Token": "invalid-csrf"},
            json=start_payload(),
        )

    app.dependency_overrides.clear()

    assert response.status_code == 403
    assert response.json()["detail"] == "CSRF validation failed."


def test_propose_disposition_returns_created_and_uses_principal_context(
    client,
    db,
    principal,
    monkeypatch,
):
    nonconformance_id = uuid4()
    result = SimpleNamespace(
        disposition_id=uuid4(),
        approval_request_id=uuid4(),
        approval_assignment_id=uuid4(),
        reviewer_membership_id=uuid4(),
    )

    authorize = Mock(return_value=SimpleNamespace(id=nonconformance_id))
    propose = Mock(return_value=result)

    monkeypatch.setattr(quality_api, "authorize_nonconformance", authorize)
    monkeypatch.setattr(quality_api, "propose_quality_disposition", propose)

    response = client.post(
        f"/api/v1/quality/nonconformances/{nonconformance_id}/dispositions",
        json={
            "disposition_code": "RELEASE",
            "rationale": "All required quality checks have passed.",
        },
    )

    assert response.status_code == 201
    assert response.json() == {
        "disposition_id": str(result.disposition_id),
        "approval_request_id": str(result.approval_request_id),
        "approval_assignment_id": str(result.approval_assignment_id),
        "reviewer_membership_id": str(result.reviewer_membership_id),
        "status": "PENDING_APPROVAL",
    }

    authorize.assert_called_once_with(
        db,
        principal=principal,
        nonconformance_id=nonconformance_id,
        permission_code="quality.dispositions.propose",
    )

    kwargs = propose.call_args.kwargs
    assert kwargs["organization_id"] == principal.organization.id
    assert kwargs["nonconformance_id"] == nonconformance_id
    assert kwargs["proposer_membership_id"] == principal.membership.id
    assert kwargs["disposition_code"] == "RELEASE"
    assert kwargs["rationale"] == "All required quality checks have passed."

    db.commit.assert_called_once()
    db.rollback.assert_not_called()


def test_propose_disposition_rolls_back_when_authorization_fails(
    client,
    db,
    monkeypatch,
):
    monkeypatch.setattr(
        quality_api,
        "authorize_nonconformance",
        Mock(
            side_effect=HTTPException(
                status_code=403,
                detail="The required permission is not assigned.",
            )
        ),
    )
    propose = Mock()
    monkeypatch.setattr(quality_api, "propose_quality_disposition", propose)

    response = client.post(
        f"/api/v1/quality/nonconformances/{uuid4()}/dispositions",
        json={
            "disposition_code": "RELEASE",
            "rationale": "Quality checks passed.",
        },
    )

    assert response.status_code == 403
    propose.assert_not_called()
    db.commit.assert_not_called()
    db.rollback.assert_called_once()


def test_propose_disposition_maps_service_conflict_to_409(
    client,
    db,
    monkeypatch,
):
    monkeypatch.setattr(
        quality_api,
        "authorize_nonconformance",
        Mock(return_value=SimpleNamespace(id=uuid4())),
    )
    monkeypatch.setattr(
        quality_api,
        "propose_quality_disposition",
        Mock(
            side_effect=QualityDispositionConflictError(
                "A disposition has already been proposed."
            )
        ),
    )

    response = client.post(
        f"/api/v1/quality/nonconformances/{uuid4()}/dispositions",
        json={
            "disposition_code": "RELEASE",
            "rationale": "Quality checks passed.",
        },
    )

    assert response.status_code == 409
    assert response.json()["detail"] == ("A disposition has already been proposed.")
    db.commit.assert_not_called()
    db.rollback.assert_called_once()


def test_propose_disposition_rejects_client_supplied_identity(
    client,
    db,
    monkeypatch,
):
    propose = Mock()
    monkeypatch.setattr(quality_api, "propose_quality_disposition", propose)

    response = client.post(
        f"/api/v1/quality/nonconformances/{uuid4()}/dispositions",
        json={
            "disposition_code": "RELEASE",
            "rationale": "Quality checks passed.",
            "proposer_membership_id": str(uuid4()),
        },
    )

    assert response.status_code == 422
    propose.assert_not_called()
    db.commit.assert_not_called()


def test_decide_disposition_returns_decision_and_uses_principal_context(
    client,
    db,
    principal,
    monkeypatch,
):
    disposition_id = uuid4()
    result = SimpleNamespace(
        disposition_id=disposition_id,
        approval_request_id=uuid4(),
        approval_assignment_id=uuid4(),
        decision="APPROVED",
        disposition_status="APPROVED",
        nonconformance_status="DISPOSITIONED",
        quality_hold_released=True,
    )

    decide = Mock(return_value=result)
    monkeypatch.setattr(
        quality_api,
        "decide_quality_disposition",
        decide,
    )

    response = client.post(
        f"/api/v1/quality/dispositions/{disposition_id}/decision",
        json={
            "decision": "APPROVED",
            "comments": "Release approved after review.",
        },
    )

    assert response.status_code == 200
    assert response.json() == {
        "disposition_id": str(disposition_id),
        "approval_request_id": str(result.approval_request_id),
        "approval_assignment_id": str(result.approval_assignment_id),
        "decision": "APPROVED",
        "disposition_status": "APPROVED",
        "nonconformance_status": "DISPOSITIONED",
        "quality_hold_released": True,
    }

    kwargs = decide.call_args.kwargs
    assert kwargs["organization_id"] == principal.organization.id
    assert kwargs["disposition_id"] == disposition_id
    assert kwargs["reviewer_membership_id"] == principal.membership.id
    assert kwargs["decision"] == "APPROVED"
    assert kwargs["comments"] == "Release approved after review."

    db.commit.assert_called_once()
    db.rollback.assert_not_called()


def test_decide_disposition_maps_not_found_to_404(
    client,
    db,
    monkeypatch,
):
    monkeypatch.setattr(
        quality_api,
        "decide_quality_disposition",
        Mock(
            side_effect=QualityDispositionNotFoundError(
                "Quality disposition was not found."
            )
        ),
    )

    response = client.post(
        f"/api/v1/quality/dispositions/{uuid4()}/decision",
        json={"decision": "REJECTED"},
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Quality disposition was not found."
    db.commit.assert_not_called()
    db.rollback.assert_called_once()


def test_decide_disposition_maps_authorization_failure_to_403(
    client,
    db,
    monkeypatch,
):
    monkeypatch.setattr(
        quality_api,
        "decide_quality_disposition",
        Mock(
            side_effect=QualityDispositionAuthorizationError(
                "The disposition is not assigned to this reviewer."
            )
        ),
    )

    response = client.post(
        f"/api/v1/quality/dispositions/{uuid4()}/decision",
        json={"decision": "APPROVED"},
    )

    assert response.status_code == 403
    assert response.json()["detail"] == (
        "The disposition is not assigned to this reviewer."
    )
    db.commit.assert_not_called()
    db.rollback.assert_called_once()


def test_decide_disposition_rejects_client_supplied_reviewer_identity(
    client,
    db,
    monkeypatch,
):
    decide = Mock()
    monkeypatch.setattr(quality_api, "decide_quality_disposition", decide)

    response = client.post(
        f"/api/v1/quality/dispositions/{uuid4()}/decision",
        json={
            "decision": "APPROVED",
            "reviewer_membership_id": str(uuid4()),
        },
    )

    assert response.status_code == 422
    decide.assert_not_called()
    db.commit.assert_not_called()


def test_read_sample_investigation_returns_evidence_and_uses_principal_context(
    client,
    db,
    principal,
    monkeypatch,
):
    sample_number = "SMP-BAT-2026-000125-001"
    now = datetime.now(UTC)

    result = SimpleNamespace(
        sample_number=sample_number,
        inspection=SimpleNamespace(
            sample_identifier="LIMS-001",
            sample_sequence=1,
            status="FAILED",
            sampled_at=now,
            completed_at=now,
        ),
        batch=SimpleNamespace(
            batch_number="BAT-2026-000125",
            status="RELEASED",
            production_started_at=now,
            production_completed_at=now,
            formula_version_code="FORMULA-01",
            formula_snapshot={"version": "1"},
            packaging_configuration_code="PACK-01",
            packaging_configuration_snapshot={"type": "DRUM"},
            produced_quantity=Decimal(100),
            unit_of_measure_code="LB",
        ),
        product=SimpleNamespace(
            product_code="PROD-001",
            product_name="Test Product",
            product_type_code="FINISHED_GOOD",
        ),
        facility=SimpleNamespace(code="CHI-01", name="Chicago Plant"),
        inspection_plan=SimpleNamespace(
            plan_code="IP-001",
            plan_version_code="1",
            status="ACTIVE",
            effective_from=date(2026, 1, 1),
            effective_to=None,
        ),
        inspection_plan_snapshot={"plan": "snapshot"},
        customer_requirement_snapshot={"requirement": "snapshot"},
        measurements=(
            SimpleNamespace(
                measurement_sequence=1,
                measurement_code="PH",
                measurement_name="pH",
                requirement_scope_code="INTERNAL",
                test_method_code="PH-METER",
                result_value_numeric=Decimal("7.25"),
                result_value_text=None,
                unit_of_measure_code="PH",
                result_code="FAIL",
                measured_at=now,
                requirement_snapshot={"minimum": 7.5, "maximum": 8.5},
            ),
        ),
        nonconformance=SimpleNamespace(
            nonconformance_number="NC-001",
            status="OPEN",
            reason_code="OUT_OF_SPEC",
            severity_code="MAJOR",
            description="pH below specification",
            detected_at=now,
            failure_evidence_snapshot={"actual": "7.25"},
        ),
        quality_hold=SimpleNamespace(
            hold_number="QH-001",
            status="ACTIVE",
            hold_reason_code="NONCONFORMANCE",
            hold_description="Batch held for review",
            placed_at=now,
            released_at=None,
            release_reason=None,
        ),
        dispositions=(
            SimpleNamespace(
                disposition_code="REWORK",
                status="PENDING_APPROVAL",
                rationale="Investigate rework option",
                evidence_snapshot={"source": "quality"},
                proposed_at=now,
                decided_at=None,
            ),
        ),
        approval_requests=(
            SimpleNamespace(
                request_code="APR-001",
                status="PENDING",
                request_reason="Disposition review",
                submitted_at=now,
                completed_at=None,
            ),
        ),
        approval_assignments=(
            SimpleNamespace(
                status="PENDING",
                assignment_order=1,
                assigned_at=now,
                completed_at=None,
            ),
        ),
        evidence_gaps=("Certificate of Analysis is unavailable.",),
    )

    authorize = Mock(return_value=SimpleNamespace(id=uuid4()))
    investigate = Mock(return_value=result)

    monkeypatch.setattr(quality_api, "authorize_quality_sample", authorize)
    monkeypatch.setattr(
        quality_api,
        "get_quality_sample_investigation",
        investigate,
    )

    response = client.get(f"/api/v1/quality/samples/{sample_number}/investigation")

    assert response.status_code == 200
    body = response.json()

    assert body["sample"]["sample_number"] == sample_number
    assert body["sample"]["status"] == "FAILED"
    assert body["batch"]["batch_number"] == "BAT-2026-000125"
    assert body["product"]["product_code"] == "PROD-001"
    assert body["facility"]["facility_code"] == "CHI-01"
    assert body["measurements"][0]["result_code"] == "FAIL"
    assert body["measurements"][0]["numeric_value"] == "7.25"
    assert body["nonconformance"]["nonconformance_number"] == "NC-001"
    assert body["quality_hold"]["hold_number"] == "QH-001"
    assert body["dispositions"][0]["disposition_code"] == "REWORK"
    assert body["approval_requests"][0]["request_code"] == "APR-001"
    assert body["approval_assignments"][0]["assignment_order"] == 1
    assert body["evidence_gaps"] == ["Certificate of Analysis is unavailable."]

    authorize.assert_called_once_with(
        db,
        principal=principal,
        sample_number=sample_number,
        permission_code="quality.inspections.read",
    )
    investigate.assert_called_once_with(
        db,
        organization_id=principal.organization.id,
        sample_number=sample_number,
    )

    db.commit.assert_not_called()
    db.rollback.assert_not_called()


@pytest.mark.parametrize(
    ("status_code", "detail"),
    [
        (404, "Quality sample was not found."),
        (403, "The required permission is not assigned."),
    ],
)
def test_read_sample_investigation_handles_authorization_failure(
    client,
    db,
    monkeypatch,
    status_code,
    detail,
):
    investigate = Mock()

    monkeypatch.setattr(
        quality_api,
        "authorize_quality_sample",
        Mock(
            side_effect=HTTPException(
                status_code=status_code,
                detail=detail,
            )
        ),
    )
    monkeypatch.setattr(
        quality_api,
        "get_quality_sample_investigation",
        investigate,
    )

    response = client.get("/api/v1/quality/samples/SMP-UNKNOWN/investigation")

    assert response.status_code == status_code
    assert response.json()["detail"] == detail
    investigate.assert_not_called()
    db.commit.assert_not_called()
    db.rollback.assert_called_once()


def test_read_sample_investigation_maps_service_not_found_to_404(
    client,
    db,
    monkeypatch,
):
    monkeypatch.setattr(
        quality_api,
        "authorize_quality_sample",
        Mock(return_value=SimpleNamespace(id=uuid4())),
    )
    monkeypatch.setattr(
        quality_api,
        "get_quality_sample_investigation",
        Mock(
            side_effect=QualityInspectionNotFoundError("Quality sample was not found.")
        ),
    )

    response = client.get("/api/v1/quality/samples/SMP-UNKNOWN/investigation")

    assert response.status_code == 404
    assert response.json()["detail"] == "Quality sample was not found."
    db.commit.assert_not_called()
    db.rollback.assert_called_once()


def test_ai_summary_returns_generated_report(
    client,
    db,
    principal,
    monkeypatch,
):
    sample_number = "SMP-BAT-2026-000125-001"
    investigation = SimpleNamespace(sample_number=sample_number)
    generated = AIResponse(
        text="The sample has a failed measurement and an active quality hold.",
        provider="gemini",
        model="gemini-3.5-flash-lite",
    )

    authorize = Mock()
    retrieve = Mock(return_value=investigation)
    generate = AsyncMock(return_value=generated)

    monkeypatch.setattr(quality_api, "authorize_quality_sample", authorize)
    monkeypatch.setattr(quality_api, "get_quality_sample_investigation", retrieve)
    monkeypatch.setattr(quality_api, "create_ai_gateway", Mock(return_value=Mock()))
    monkeypatch.setattr(quality_api, "generate_quality_sample_summary", generate)

    response = client.post(f"/api/v1/quality/samples/{sample_number}/ai-summary")

    assert response.status_code == 200
    assert response.json() == {
        "sample_number": sample_number,
        "summary": generated.text,
        "provider": "gemini",
        "model": "gemini-3.5-flash-lite",
    }

    authorize.assert_called_once_with(
        db,
        principal=principal,
        sample_number=sample_number,
        permission_code="quality.inspections.read",
    )
    retrieve.assert_called_once_with(
        db,
        organization_id=principal.organization.id,
        sample_number=sample_number,
    )
    generate.assert_awaited_once()
    db.commit.assert_not_called()
    db.rollback.assert_not_called()


def test_ai_summary_does_not_generate_when_authorization_fails(
    client,
    db,
    monkeypatch,
):
    monkeypatch.setattr(
        quality_api,
        "authorize_quality_sample",
        Mock(side_effect=HTTPException(status_code=403, detail="Forbidden")),
    )
    generate = AsyncMock()
    monkeypatch.setattr(quality_api, "generate_quality_sample_summary", generate)

    response = client.post("/api/v1/quality/samples/SMP-BAT-2026-000125-001/ai-summary")

    assert response.status_code == 403
    generate.assert_not_awaited()
    db.rollback.assert_called_once()


def test_ai_summary_maps_timeout_to_504(
    client,
    db,
    monkeypatch,
):
    monkeypatch.setattr(
        quality_api,
        "authorize_quality_sample",
        Mock(),
    )
    monkeypatch.setattr(
        quality_api,
        "get_quality_sample_investigation",
        Mock(return_value=SimpleNamespace()),
    )
    monkeypatch.setattr(
        quality_api,
        "create_ai_gateway",
        Mock(return_value=Mock()),
    )
    monkeypatch.setattr(
        quality_api,
        "generate_quality_sample_summary",
        AsyncMock(side_effect=AITimeoutError()),
    )

    response = client.post("/api/v1/quality/samples/SMP-BAT-2026-000125-001/ai-summary")

    assert response.status_code == 504
    db.rollback.assert_called_once()


def test_ai_summary_maps_provider_failure_to_502(
    client,
    db,
    monkeypatch,
):
    monkeypatch.setattr(quality_api, "authorize_quality_sample", Mock())
    monkeypatch.setattr(
        quality_api,
        "get_quality_sample_investigation",
        Mock(return_value=SimpleNamespace()),
    )
    monkeypatch.setattr(
        quality_api,
        "create_ai_gateway",
        Mock(return_value=Mock()),
    )
    monkeypatch.setattr(
        quality_api,
        "generate_quality_sample_summary",
        AsyncMock(side_effect=AIProviderError()),
    )

    response = client.post("/api/v1/quality/samples/SMP-BAT-2026-000125-001/ai-summary")

    assert response.status_code == 502
    db.rollback.assert_called_once()


def test_ai_summary_maps_configuration_failure_to_503(
    client,
    db,
    monkeypatch,
):
    monkeypatch.setattr(quality_api, "authorize_quality_sample", Mock())
    monkeypatch.setattr(
        quality_api,
        "get_quality_sample_investigation",
        Mock(return_value=SimpleNamespace()),
    )
    monkeypatch.setattr(
        quality_api,
        "create_ai_gateway",
        Mock(side_effect=AIConfigurationError()),
    )

    response = client.post("/api/v1/quality/samples/SMP-BAT-2026-000125-001/ai-summary")

    assert response.status_code == 503
    db.rollback.assert_called_once()
