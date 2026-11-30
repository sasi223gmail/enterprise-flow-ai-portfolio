"""Reusable role- and permission-based authorization dependencies."""

from collections.abc import Callable
from typing import Annotated
from uuid import UUID

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from enterprise_flow_ai_api.api.dependencies import (
    AuthenticatedPrincipal,
    get_current_principal,
)
from enterprise_flow_ai_api.db.session import get_db
from enterprise_flow_ai_api.models.identity.permission import Permission
from enterprise_flow_ai_api.models.identity.role import Role
from enterprise_flow_ai_api.models.identity.role_permission import RolePermission
from enterprise_flow_ai_api.models.identity.user_role_assignment import (
    UserRoleAssignment,
)
from enterprise_flow_ai_api.models.platform.facility import Facility


def require_permission(
    permission_code: str,
) -> Callable[..., AuthenticatedPrincipal]:
    """Return a dependency that requires a permission for the current principal.

    If the route contains a facility_id path parameter, authorization accepts
    either an organization-wide role assignment or an assignment for that
    specific active facility. Without facility_id, only organization-wide
    assignments are considered.
    """

    if not permission_code or not permission_code.strip():
        raise ValueError("permission_code must be a non-empty string.")

    def permission_dependency(
        request: Request,
        principal: Annotated[
            AuthenticatedPrincipal,
            Depends(get_current_principal),
        ],
        db: Annotated[Session, Depends(get_db)],
    ) -> AuthenticatedPrincipal:
        raw_facility_id = request.path_params.get("facility_id")
        facility_id: UUID | None = None

        if raw_facility_id is not None:
            try:
                facility_id = UUID(str(raw_facility_id))
            except (TypeError, ValueError) as exc:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Facility not found.",
                ) from exc

            active_facility_id = db.execute(
                select(Facility.id).where(
                    Facility.id == facility_id,
                    Facility.organization_id == principal.organization.id,
                    Facility.status == "ACTIVE",
                )
            ).scalar_one_or_none()

            if active_facility_id is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Facility not found.",
                )

        statement = (
            select(Permission.id)
            .join(
                RolePermission,
                RolePermission.permission_id == Permission.id,
            )
            .join(
                Role,
                and_(
                    Role.id == RolePermission.role_id,
                    Role.organization_id == RolePermission.organization_id,
                ),
            )
            .join(
                UserRoleAssignment,
                and_(
                    UserRoleAssignment.organization_id
                    == RolePermission.organization_id,
                    UserRoleAssignment.role_id == RolePermission.role_id,
                ),
            )
            .where(
                UserRoleAssignment.membership_id == principal.membership.id,
                UserRoleAssignment.organization_id == principal.organization.id,
                UserRoleAssignment.status == "ACTIVE",
                Role.status == "ACTIVE",
                Permission.code == permission_code,
                Permission.status == "ACTIVE",
            )
            .distinct()
            .limit(1)
        )

        if facility_id is None:
            statement = statement.where(UserRoleAssignment.facility_id.is_(None))
        else:
            statement = statement.where(
                or_(
                    UserRoleAssignment.facility_id.is_(None),
                    UserRoleAssignment.facility_id == facility_id,
                )
            )

        granted_permission_id = db.execute(statement).scalar_one_or_none()

        if granted_permission_id is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Permission denied.",
            )

        return principal

    return permission_dependency
