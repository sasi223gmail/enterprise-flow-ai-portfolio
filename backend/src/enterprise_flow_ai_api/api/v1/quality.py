"""Quality inspection API routes."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from enterprise_flow_ai_api.api.dependencies import (
    AuthenticatedPrincipal,
    authorize_nonconformance,
    authorize_production_batch,
    authorize_quality_inspection,
    get_current_principal,
)
from enterprise_flow_ai_api.api.schemas.quality import (
    InspectionMeasurementRecordedResponse,
    InspectionMeasurementRequest,
    QualityDispositionDecisionRequest,
    QualityDispositionDecisionResponse,
    QualityDispositionProposalRequest,
    QualityDispositionProposedResponse,
    QualityInspectionDetailResponse,
    QualityInspectionMeasurementDetailResponse,
    QualityInspectionStartedResponse,
    QualityInspectionStartRequest,
)
from enterprise_flow_ai_api.db.session import get_db
from enterprise_flow_ai_api.services.mqt.quality_disposition_service import (
    QualityDispositionAuthorizationError,
    QualityDispositionConflictError,
    QualityDispositionError,
    QualityDispositionNotFoundError,
    decide_quality_disposition,
    propose_quality_disposition,
)
from enterprise_flow_ai_api.services.mqt.quality_inspection_service import (
    MeasurementInput,
    QualityInspectionError,
    QualityInspectionNotFoundError,
    get_quality_inspection,
    record_inspection_measurement,
    start_quality_inspection,
)

router = APIRouter(prefix="/quality", tags=["Quality"])

DatabaseSession = Annotated[Session, Depends(get_db)]
CurrentPrincipal = Annotated[
    AuthenticatedPrincipal,
    Depends(get_current_principal),
]


def _raise_service_error(
    db: Session,
    exc: QualityInspectionError,
) -> None:
    """Roll back and translate application-service errors into HTTP errors."""
    db.rollback()

    if isinstance(exc, QualityInspectionNotFoundError):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail=str(exc),
    ) from exc


def _raise_disposition_service_error(
    db: Session,
    exc: QualityDispositionError,
) -> None:
    """Roll back and translate disposition service errors into HTTP errors."""
    db.rollback()

    if isinstance(exc, QualityDispositionNotFoundError):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

    if isinstance(exc, QualityDispositionAuthorizationError):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc

    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail=str(exc),
    ) from exc


@router.post(
    "/production-batches/{batch_id}/inspections",
    response_model=QualityInspectionStartedResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_quality_inspection(
    batch_id: UUID,
    request: QualityInspectionStartRequest,
    db: DatabaseSession,
    principal: CurrentPrincipal,
) -> QualityInspectionStartedResponse:
    """Start an inspection for an authorized production batch."""
    try:
        batch = authorize_production_batch(
            db,
            principal=principal,
            batch_id=batch_id,
            permission_code="quality.inspections.create",
        )

        result = start_quality_inspection(
            db,
            organization_id=principal.organization.id,
            production_batch_reference_id=batch.id,
            inspection_plan_reference_id=request.inspection_plan_reference_id,
            sampled_by_membership_id=principal.membership.id,
            sampled_at=request.sampled_at,
            sample_identifier=request.sample_identifier,
            customer_requirement_snapshot=request.customer_requirement_snapshot,
            source_snapshot=request.source_snapshot,
        )

        db.commit()

        return QualityInspectionStartedResponse(
            inspection_id=result.inspection_id,
            sample_number=result.sample_number,
            sample_sequence=result.sample_sequence,
            status=result.status,
        )

    except QualityInspectionError as exc:
        _raise_service_error(db, exc)
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise


@router.post(
    "/inspections/{inspection_id}/measurements",
    response_model=InspectionMeasurementRecordedResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_inspection_measurement(
    inspection_id: UUID,
    request: InspectionMeasurementRequest,
    db: DatabaseSession,
    principal: CurrentPrincipal,
) -> InspectionMeasurementRecordedResponse:
    """Record a measurement for an authorized in-progress inspection."""
    try:
        authorize_quality_inspection(
            db,
            principal=principal,
            inspection_id=inspection_id,
            permission_code="quality.inspections.measurements.record",
        )

        measurement = MeasurementInput(
            measurement_code=request.measurement_code,
            measured_by_membership_id=principal.membership.id,
            measured_at=request.measured_at,
            numeric_value=request.numeric_value,
            text_value=request.text_value,
            tester_passed=request.tester_passed,
            unit_of_measure_code=request.unit_of_measure_code,
            source_snapshot=request.source_snapshot,
        )

        result = record_inspection_measurement(
            db,
            organization_id=principal.organization.id,
            quality_inspection_id=inspection_id,
            measurement=measurement,
            failure_reason_code=request.failure_reason_code,
            failure_description=request.failure_description,
        )

        db.commit()

        return InspectionMeasurementRecordedResponse(
            measurement_id=result.measurement_id,
            measurement_sequence=result.measurement_sequence,
            result_code=result.result_code,
            inspection_status=result.inspection_status,
            nonconformance_number=result.nonconformance_number,
            hold_number=result.hold_number,
        )

    except QualityInspectionError as exc:
        _raise_service_error(db, exc)
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise


@router.get(
    "/inspections/{inspection_id}",
    response_model=QualityInspectionDetailResponse,
    status_code=status.HTTP_200_OK,
)
def read_quality_inspection(
    inspection_id: UUID,
    db: DatabaseSession,
    principal: CurrentPrincipal,
) -> QualityInspectionDetailResponse:
    """Read an inspection and its measurements within the authorized tenant."""
    try:
        authorize_quality_inspection(
            db,
            principal=principal,
            inspection_id=inspection_id,
            permission_code="quality.inspections.read",
            lock=False,
        )

        detail = get_quality_inspection(
            db,
            organization_id=principal.organization.id,
            quality_inspection_id=inspection_id,
        )

        inspection = detail.inspection

        return QualityInspectionDetailResponse(
            inspection_id=inspection.id,
            production_batch_reference_id=(inspection.production_batch_reference_id),
            inspection_plan_reference_id=(inspection.inspection_plan_reference_id),
            sample_sequence=inspection.sample_sequence,
            sample_identifier=inspection.sample_identifier,
            status=inspection.status,
            sampled_at=inspection.sampled_at,
            sampled_by_membership_id=inspection.sampled_by_membership_id,
            completed_at=inspection.completed_at,
            measurements=[
                QualityInspectionMeasurementDetailResponse(
                    measurement_id=item.id,
                    measurement_sequence=item.measurement_sequence,
                    measurement_code=item.measurement_code,
                    measurement_name=item.measurement_name,
                    requirement_scope_code=item.requirement_scope_code,
                    test_method_code=item.test_method_code,
                    numeric_value=item.result_value_numeric,
                    text_value=item.result_value_text,
                    unit_of_measure_code=item.unit_of_measure_code,
                    result_code=item.result_code,
                    measured_at=item.measured_at,
                    measured_by_membership_id=(item.measured_by_membership_id),
                )
                for item in detail.measurements
            ],
        )

    except QualityInspectionError as exc:
        _raise_service_error(db, exc)
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise


@router.post(
    "/nonconformances/{nonconformance_id}/dispositions",
    response_model=QualityDispositionProposedResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_quality_disposition(
    nonconformance_id: UUID,
    request: QualityDispositionProposalRequest,
    db: DatabaseSession,
    principal: CurrentPrincipal,
) -> QualityDispositionProposedResponse:
    """Propose a disposition for an authorized nonconformance."""
    try:
        nonconformance = authorize_nonconformance(
            db,
            principal=principal,
            nonconformance_id=nonconformance_id,
            permission_code="quality.dispositions.propose",
        )

        result = propose_quality_disposition(
            db,
            organization_id=principal.organization.id,
            nonconformance_id=nonconformance.id,
            proposer_membership_id=principal.membership.id,
            disposition_code=request.disposition_code,
            rationale=request.rationale,
        )

        db.commit()

        return QualityDispositionProposedResponse(
            disposition_id=result.disposition_id,
            approval_request_id=result.approval_request_id,
            approval_assignment_id=result.approval_assignment_id,
            reviewer_membership_id=result.reviewer_membership_id,
            status="PENDING_APPROVAL",
        )

    except QualityDispositionError as exc:
        _raise_disposition_service_error(db, exc)
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise


@router.post(
    "/dispositions/{disposition_id}/decision",
    response_model=QualityDispositionDecisionResponse,
)
def decide_quality_disposition_route(
    disposition_id: UUID,
    payload: QualityDispositionDecisionRequest,
    db: Session = Depends(get_db),  # noqa: B008
    principal: AuthenticatedPrincipal = Depends(get_current_principal),  # noqa: B008
) -> QualityDispositionDecisionResponse:
    try:
        result = decide_quality_disposition(
            db,
            organization_id=principal.organization.id,
            disposition_id=disposition_id,
            reviewer_membership_id=principal.membership.id,
            decision=payload.decision,
            comments=payload.comments,
        )
        db.commit()
    except QualityDispositionNotFoundError as exc:
        db.rollback()
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except QualityDispositionAuthorizationError as exc:
        db.rollback()
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except QualityDispositionConflictError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except QualityDispositionError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise

    return QualityDispositionDecisionResponse(
        disposition_id=result.disposition_id,
        approval_request_id=result.approval_request_id,
        approval_assignment_id=result.approval_assignment_id,
        decision=result.decision,
        disposition_status=result.disposition_status,
        nonconformance_status=result.nonconformance_status,
        quality_hold_released=result.quality_hold_released,
    )
