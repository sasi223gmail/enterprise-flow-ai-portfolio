
"""Tests for AutoUser provisioning safeguards."""

import uuid
from unittest.mock import Mock

from enterprise_flow_ai_api.models.identity.permission import Permission
from enterprise_flow_ai_api.models.identity.role_permission import RolePermission
from enterprise_flow_ai_api.services.identity.autouser_provisioning_service import (
    _ensure_exact_role_permissions,
)


def permission(code: str) -> Permission:
    return Permission(
        id=uuid.uuid4(),
        code=code,
        name=code,
        description=f"Test permission: {code}",
        status="ACTIVE",
    )


def role_permission(
    organization_id: uuid.UUID,
    role_id: uuid.UUID,
    permission_id: uuid.UUID,
) -> RolePermission:
    return RolePermission(
        organization_id=organization_id,
        role_id=role_id,
        permission_id=permission_id,
    )


def test_autouser_role_removes_unauthorized_approval_permission():
    organization_id = uuid.uuid4()
    role_id = uuid.uuid4()

    propose = permission("quality.dispositions.propose")
    read = permission("quality.dispositions.read")
    approve = permission("quality.dispositions.approve")

    propose_link = role_permission(
        organization_id,
        role_id,
        propose.id,
    )
    read_link = role_permission(
        organization_id,
        role_id,
        read.id,
    )
    approve_link = role_permission(
        organization_id,
        role_id,
        approve.id,
    )

    db = Mock()
    db.scalars.return_value.all.return_value = [
        propose_link,
        read_link,
        approve_link,
    ]

    _ensure_exact_role_permissions(
        db,
        organization_id=organization_id,
        role_id=role_id,
        permissions={
            propose.code: propose,
            read.code: read,
        },
    )

    db.delete.assert_called_once_with(approve_link)
    db.add.assert_not_called()
    db.flush.assert_called_once()


def test_autouser_role_adds_missing_allowed_permissions():
    organization_id = uuid.uuid4()
    role_id = uuid.uuid4()

    propose = permission("quality.dispositions.propose")
    read = permission("quality.dispositions.read")

    propose_link = role_permission(
        organization_id,
        role_id,
        propose.id,
    )

    db = Mock()
    db.scalars.return_value.all.return_value = [propose_link]

    _ensure_exact_role_permissions(
        db,
        organization_id=organization_id,
        role_id=role_id,
        permissions={
            propose.code: propose,
            read.code: read,
        },
    )

    db.delete.assert_not_called()
    db.add.assert_called_once()

    added_link = db.add.call_args.args[0]
    assert added_link.organization_id == organization_id
    assert added_link.role_id == role_id
    assert added_link.permission_id == read.id


def test_autouser_role_permission_enforcement_is_idempotent():
    organization_id = uuid.uuid4()
    role_id = uuid.uuid4()

    propose = permission("quality.dispositions.propose")
    read = permission("quality.dispositions.read")

    existing_links = [
        role_permission(organization_id, role_id, propose.id),
        role_permission(organization_id, role_id, read.id),
    ]

    db = Mock()
    db.scalars.return_value.all.return_value = existing_links

    _ensure_exact_role_permissions(
        db,
        organization_id=organization_id,
        role_id=role_id,
        permissions={
            propose.code: propose,
            read.code: read,
        },
    )

    db.delete.assert_not_called()
    db.add.assert_not_called()
    db.flush.assert_called_once()

