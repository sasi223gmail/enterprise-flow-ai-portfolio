"""Reusable dependencies for authenticated API routes."""

import secrets
import uuid
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import and_, or_, select, text
from sqlalchemy.orm import Session

from enterprise_flow_ai_api.core.permission_catalog import (
    get_permission_definition,
)
from enterprise_flow_ai_api.db.session import get_db
from enterprise_flow_ai_api.models.identity.organization_membership import (
    OrganizationMembership,
)
from enterprise_flow_ai_api.models.identity.permission import Permission
from enterprise_flow_ai_api.models.identity.role import Role
from enterprise_flow_ai_api.models.identity.role_permission import RolePermission
from enterprise_flow_ai_api.models.identity.user import User
from enterprise_flow_ai_api.models.identity.user_role_assignment import (
    UserRoleAssignment,
)
from enterprise_flow_ai_api.models.mqt import (
    Nonconformance,
    ProductionBatchReference,
    QualityInspection,
)
from enterprise_flow_ai_api.models.platform.business_object_reference import (
    BusinessObjectReference,
)
from enterprise_flow_ai_api.models.platform.organization import Organization
from enterprise_flow_ai_api.services.identity.application_session_service import (
    ApplicationSessionError,
    ValidatedApplicationSession,
    validate_application_session,
    verify_application_csrf_token,
)

SESSION_COOKIE_NAME = "ef_session"
CSRF_COOKIE_NAME = "ef_csrf"
CSRF_HEADER_NAME = "X-CSRF-Token"

SAFE_HTTP_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


@dataclass(frozen=True, slots=True)
class AuthenticatedPrincipal:
    """The authenticated user and their current, unambiguous tenant context."""

    session: ValidatedApplicationSession
    user: User
    membership: OrganizationMembership
    organization: Organization


def require_permission(
    db: Session,
    *,
    principal: AuthenticatedPrincipal,
    permission_code: str,
    facility_id: uuid.UUID | None,
) -> None:
    """Require an active permission at organization or facility scope.

    An organization-wide assignment grants access to every facility in the
    organization. A facility-scoped assignment grants access only to its
    matching facility.

    The caller must resolve the resource and its facility from the database
    before calling this function. Never pass a client-supplied facility ID.
    """
    if get_permission_definition(permission_code) is None:
        raise ValueError(
            f"Permission is not registered in the application catalogue: "
            f"{permission_code}"
        )

    scope_condition = (
        UserRoleAssignment.facility_id.is_(None)
        if facility_id is None
        else or_(
            UserRoleAssignment.facility_id.is_(None),
            UserRoleAssignment.facility_id == facility_id,
        )
    )

    statement = (
        select(UserRoleAssignment.id)
        .join(
            Role,
            and_(
                Role.organization_id == UserRoleAssignment.organization_id,
                Role.id == UserRoleAssignment.role_id,
            ),
        )
        .join(
            RolePermission,
            and_(
                RolePermission.organization_id == Role.organization_id,
                RolePermission.role_id == Role.id,
            ),
        )
        .join(
            Permission,
            Permission.id == RolePermission.permission_id,
        )
        .where(
            UserRoleAssignment.organization_id == principal.organization.id,
            UserRoleAssignment.membership_id == principal.membership.id,
            UserRoleAssignment.status == "ACTIVE",
            scope_condition,
            Role.status == "ACTIVE",
            Permission.code == permission_code,
            Permission.status == "ACTIVE",
        )
        .limit(1)
    )

    if db.scalar(statement) is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="The required permission is not assigned for this resource.",
        )


def authorize_production_batch(
    db: Session,
    *,
    principal: AuthenticatedPrincipal,
    batch_id: uuid.UUID,
    permission_code: str,
    lock: bool = True,
) -> ProductionBatchReference:
    """Resolve and authorize a production batch at its facility scope."""

    statement = select(ProductionBatchReference).where(
        ProductionBatchReference.id == batch_id,
        ProductionBatchReference.organization_id == principal.organization.id,
    )

    if lock:
        statement = statement.with_for_update()

    batch = db.scalar(statement)

    if batch is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Production batch was not found.",
        )

    require_permission(
        db,
        principal=principal,
        permission_code=permission_code,
        facility_id=batch.facility_id,
    )

    return batch


def authorize_nonconformance(
    db: Session,
    *,
    principal: AuthenticatedPrincipal,
    nonconformance_id: uuid.UUID,
    permission_code: str,
) -> Nonconformance:
    """Resolve a nonconformance and authorize access at its batch facility."""
    statement = select(Nonconformance).where(
        Nonconformance.id == nonconformance_id,
        Nonconformance.organization_id == principal.organization.id,
    )

    nonconformance = db.scalar(statement)

    if nonconformance is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Nonconformance was not found.",
        )

    batch = db.scalar(
        select(ProductionBatchReference).where(
            ProductionBatchReference.id == nonconformance.production_batch_reference_id,
            ProductionBatchReference.organization_id == principal.organization.id,
        )
    )

    if batch is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Nonconformance was not found.",
        )

    require_permission(
        db,
        principal=principal,
        permission_code=permission_code,
        facility_id=batch.facility_id,
    )

    return nonconformance


def authorize_quality_sample(
    db: Session,
    *,
    principal: AuthenticatedPrincipal,
    sample_number: str,
    permission_code: str,
) -> ProductionBatchReference:
    """Resolve a sample number and authorize access at its batch facility."""

    business_object_reference = db.scalar(
        select(BusinessObjectReference).where(
            BusinessObjectReference.organization_id == principal.organization.id,
            BusinessObjectReference.source_system_code == "ENTERPRISE_FLOW_AI",
            BusinessObjectReference.object_type_code == "QUALITY_INSPECTION",
            BusinessObjectReference.external_record_id == sample_number,
        )
    )

    if business_object_reference is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Quality sample was not found.",
        )

    inspection = db.scalar(
        select(QualityInspection).where(
            QualityInspection.organization_id == principal.organization.id,
            QualityInspection.business_object_reference_id
            == business_object_reference.id,
        )
    )

    if inspection is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Quality sample was not found.",
        )

    return authorize_production_batch(
        db,
        principal=principal,
        batch_id=inspection.production_batch_reference_id,
        permission_code=permission_code,
        lock=False,
    )


def authorize_quality_inspection(
    db: Session,
    *,
    principal: AuthenticatedPrincipal,
    inspection_id: uuid.UUID,
    permission_code: str,
    lock: bool = True,
) -> ProductionBatchReference:
    """Resolve an inspection's batch and authorize its facility.

    Locks follow the same batch-then-inspection order used by the inspection
    application service. The second lookup detects a changed batch association.
    """
    batch_id = db.scalar(
        select(QualityInspection.production_batch_reference_id).where(
            QualityInspection.id == inspection_id,
            QualityInspection.organization_id == principal.organization.id,
        )
    )

    if batch_id is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Quality inspection was not found.",
        )

    batch = authorize_production_batch(
        db,
        principal=principal,
        batch_id=batch_id,
        permission_code=permission_code,
        lock=lock,
    )

    inspection_statement = select(
        QualityInspection.production_batch_reference_id
    ).where(
        QualityInspection.id == inspection_id,
        QualityInspection.organization_id == principal.organization.id,
    )

    if lock:
        inspection_statement = inspection_statement.with_for_update()

    locked_batch_id = db.scalar(inspection_statement)

    if locked_batch_id != batch.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Quality inspection was not found.",
        )

    return batch


def _enforce_csrf(
    request: Request,
    session: ValidatedApplicationSession,
) -> None:
    """Require a valid double-submit CSRF token for unsafe HTTP methods."""

    if request.method.upper() in SAFE_HTTP_METHODS:
        return

    csrf_cookie = request.cookies.get(CSRF_COOKIE_NAME)
    csrf_header = request.headers.get(CSRF_HEADER_NAME)

    if (
        not csrf_cookie
        or not csrf_header
        or not secrets.compare_digest(csrf_cookie, csrf_header)
        or not verify_application_csrf_token(
            session,
            csrf_token=csrf_header,
        )
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF validation failed.",
        )


def get_current_principal(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
) -> AuthenticatedPrincipal:
    """Authenticate a browser session and resolve its active organization."""

    session_id = request.cookies.get(SESSION_COOKIE_NAME)

    if not session_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication is required.",
        )

    try:
        validated_session = validate_application_session(
            db,
            session_id=session_id,
        )

        _enforce_csrf(request, validated_session)

        user = db.get(User, validated_session.user_id)

        if user is None or user.status != "ACTIVE":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Active EnterpriseFlow user access is required.",
            )

        statement = (
            select(User, OrganizationMembership, Organization)
            .join(
                OrganizationMembership,
                OrganizationMembership.user_id == User.id,
            )
            .join(
                Organization,
                Organization.id == OrganizationMembership.organization_id,
            )
            .where(
                User.id == validated_session.user_id,
                User.status == "ACTIVE",
                OrganizationMembership.status == "ACTIVE",
                Organization.status == "ACTIVE",
            )
        )

        matches = db.execute(statement).all()

        if len(matches) != 1:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    "Exactly one active EnterpriseFlow organization "
                    "membership is required."
                ),
            )

        resolved_user, membership, organization = matches[0]

        # Establish transaction-local RLS context only after the active tenant
        # membership has been resolved from the authenticated server session.
        # SET LOCAL semantics prevent tenant context leaking through pooled connections.
        db.execute(
            text("SELECT set_config('app.organization_id', :organization_id, true)"),
            {"organization_id": str(organization.id)},
        )

        # Persist the idle-timeout refresh only after all access checks succeed.
        db.commit()

        return AuthenticatedPrincipal(
            session=validated_session,
            user=resolved_user,
            membership=membership,
            organization=organization,
        )

    except ApplicationSessionError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication is required.",
        ) from exc
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise
