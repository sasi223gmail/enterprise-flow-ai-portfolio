
"""Idempotent provisioning of the AutoUser identity for an organization."""

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from enterprise_flow_ai_api.core.permission_catalog import (
    QUALITY_DISPOSITIONS_PROPOSE,
    QUALITY_DISPOSITIONS_READ,
)
from enterprise_flow_ai_api.models.identity.organization_membership import (
    OrganizationMembership,
)
from enterprise_flow_ai_api.models.identity.permission import Permission
from enterprise_flow_ai_api.models.identity.role import Role
from enterprise_flow_ai_api.models.identity.role_permission import RolePermission
from enterprise_flow_ai_api.models.identity.service_principal import ServicePrincipal
from enterprise_flow_ai_api.models.identity.user_role_assignment import (
    UserRoleAssignment,
)
from enterprise_flow_ai_api.models.platform.organization import Organization

AUTOUSER_CODE = "AUTOUSER"
AUTOUSER_NAME = "AutoUser"
AUTOUSER_ROLE_CODE = "AUTOUSER_PROPOSER"
AUTOUSER_ROLE_NAME = "AutoUser Disposition Proposer"

AUTOUSER_PERMISSIONS = (
    QUALITY_DISPOSITIONS_PROPOSE,
    QUALITY_DISPOSITIONS_READ,
)


class AutoUserProvisioningError(ValueError):
    """Raised when AutoUser cannot be safely provisioned."""


@dataclass(frozen=True, slots=True)
class AutoUserProvisioningResult:
    """Identifiers for the provisioned AutoUser organization access."""

    service_principal_id: UUID
    organization_id: UUID
    membership_id: UUID
    role_id: UUID
    role_assignment_id: UUID


def _acquire_provisioning_locks(db: Session, organization_id: UUID) -> None:
    """Serialize AutoUser provisioning across concurrent transactions."""
    for lock_key in (
        "enterprise-flow-ai:autouser:global",
        f"enterprise-flow-ai:autouser:organization:{organization_id}",
    ):
        db.execute(
            text(
                "SELECT pg_advisory_xact_lock(hashtextextended(:lock_key, 0))"
            ),
            {"lock_key": lock_key},
        )



def _ensure_exact_role_permissions(
    db: Session,
    *,
    organization_id: UUID,
    role_id: UUID,
    permissions: dict[str, Permission],
) -> None:
    """Ensure the dedicated AutoUser role has exactly its allowed grants."""
    expected_permission_ids = {
        permission.id for permission in permissions.values()
    }

    existing_links = db.scalars(
        select(RolePermission)
        .where(
            RolePermission.organization_id == organization_id,
            RolePermission.role_id == role_id,
        )
        .with_for_update()
    ).all()

    existing_permission_ids = set()

    for link in existing_links:
        existing_permission_ids.add(link.permission_id)

        if link.permission_id not in expected_permission_ids:
            db.delete(link)

    for permission_id in expected_permission_ids - existing_permission_ids:
        db.add(
            RolePermission(
                organization_id=organization_id,
                role_id=role_id,
                permission_id=permission_id,
            )
        )

    db.flush()

def _ensure_exclusive_autouser_assignment(
    db: Session,
    *,
    organization_id: UUID,
    membership_id: UUID,
    role_id: UUID,
) -> UserRoleAssignment:
    """Ensure AutoUser has only its organization-level proposer assignment."""
    assignments = db.scalars(
        select(UserRoleAssignment)
        .where(
            UserRoleAssignment.organization_id == organization_id,
            UserRoleAssignment.membership_id == membership_id,
        )
        .with_for_update()
    ).all()

    proposer_assignment = None

    for assignment in assignments:
        is_expected_assignment = (
            assignment.role_id == role_id
            and assignment.facility_id is None
        )

        if is_expected_assignment:
            proposer_assignment = assignment
        elif assignment.status == "ACTIVE":
            assignment.status = "REVOKED"

    if proposer_assignment is None:
        proposer_assignment = UserRoleAssignment(
            organization_id=organization_id,
            membership_id=membership_id,
            role_id=role_id,
            facility_id=None,
            status="ACTIVE",
        )
        db.add(proposer_assignment)
    elif proposer_assignment.status != "ACTIVE":
        proposer_assignment.status = "ACTIVE"

    db.flush()
    return proposer_assignment


def provision_autouser_for_organization(
    db: Session,
    *,
    organization_id: UUID,
) -> AutoUserProvisioningResult:
    """Ensure AutoUser has only disposition proposal/read access.

    The caller owns transaction commit and rollback. This function never
    commits. PostgreSQL transaction-level advisory locks serialize concurrent
    provisioning attempts for the global identity and target organization.
    """
    _acquire_provisioning_locks(db, organization_id)

    organization = db.scalar(
        select(Organization)
        .where(Organization.id == organization_id)
        .with_for_update()
    )
    if organization is None or organization.status != "ACTIVE":
        raise AutoUserProvisioningError(
            "AutoUser requires an existing active organization."
        )

    service_principal = db.scalar(
        select(ServicePrincipal)
        .where(ServicePrincipal.code == AUTOUSER_CODE)
        .with_for_update()
    )
    if service_principal is None:
        service_principal = ServicePrincipal(
            code=AUTOUSER_CODE,
            name=AUTOUSER_NAME,
            status="ACTIVE",
        )
        db.add(service_principal)
        db.flush()
    elif service_principal.status != "ACTIVE":
        raise AutoUserProvisioningError(
            "The global AutoUser service principal is inactive."
        )

    permissions: dict[str, Permission] = {}
    for definition in AUTOUSER_PERMISSIONS:
        permission = db.scalar(
            select(Permission)
            .where(Permission.code == definition.code)
            .with_for_update()
        )
        if permission is None:
            permission = Permission(
                code=definition.code,
                name=definition.name,
                description=definition.description,
                status="ACTIVE",
            )
            db.add(permission)
            db.flush()
        elif permission.status != "ACTIVE":
            raise AutoUserProvisioningError(
                f"Required permission is inactive: {definition.code}"
            )

        permissions[definition.code] = permission

    membership = db.scalar(
        select(OrganizationMembership)
        .where(
            OrganizationMembership.organization_id == organization_id,
            OrganizationMembership.service_principal_id == service_principal.id,
        )
        .with_for_update()
    )
    if membership is None:
        membership = OrganizationMembership(
            organization_id=organization_id,
            service_principal_id=service_principal.id,
            user_id=None,
            status="ACTIVE",
        )
        db.add(membership)
        db.flush()
    elif membership.status != "ACTIVE":
        membership.status = "ACTIVE"
        db.flush()

    role = db.scalar(
        select(Role)
        .where(
            Role.organization_id == organization_id,
            Role.code == AUTOUSER_ROLE_CODE,
        )
        .with_for_update()
    )
    if role is None:
        role = Role(
            organization_id=organization_id,
            code=AUTOUSER_ROLE_CODE,
            name=AUTOUSER_ROLE_NAME,
            description=(
                "Allows AutoUser to propose and read quality dispositions. "
                "This role never grants approval authority."
            ),
            status="ACTIVE",
        )
        db.add(role)
        db.flush()
    elif role.status != "ACTIVE":
        role.status = "ACTIVE"
        db.flush()

    """for permission in permissions.values():
        role_permission = db.get(
            RolePermission,
            (role.id, permission.id),
        )
        if role_permission is None:
            db.add(
                RolePermission(
                    organization_id=organization_id,
                    role_id=role.id,
                    permission_id=permission.id,
                )
            )"""
    _ensure_exact_role_permissions(
        db,
        organization_id=organization_id,
        role_id=role.id,
        permissions=permissions,
    )                
    db.flush()

    assignment = _ensure_exclusive_autouser_assignment(
        db,
        organization_id=organization_id,
        membership_id=membership.id,
        role_id=role.id,
    )

    if assignment is None:
        assignment = UserRoleAssignment(
            organization_id=organization_id,
            membership_id=membership.id,
            role_id=role.id,
            facility_id=None,
            status="ACTIVE",
        )
        db.add(assignment)
        db.flush()
    elif assignment.status != "ACTIVE":
        assignment.status = "ACTIVE"
        db.flush()

    return AutoUserProvisioningResult(
        service_principal_id=service_principal.id,
        organization_id=organization_id,
        membership_id=membership.id,
        role_id=role.id,
        role_assignment_id=assignment.id,
    )
