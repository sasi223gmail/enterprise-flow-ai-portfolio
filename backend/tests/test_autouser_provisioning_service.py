
"""Tests for AutoUser provisioning safeguards."""
import uuid
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from enterprise_flow_ai_api.models.identity.permission import Permission
from enterprise_flow_ai_api.models.identity.role_permission import RolePermission
from enterprise_flow_ai_api.services.identity.autouser_provisioning_service import (
    AutoUserProvisioningError,
    _ensure_exact_role_permissions,
    _ensure_exclusive_autouser_assignment,
    provision_autouser_for_organization,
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


def test_provisioning_rejects_inactive_global_service_principal():
    organization_id = uuid.uuid4()

    db = Mock()
    db.scalar.side_effect = [
        SimpleNamespace(status="ACTIVE"),
        SimpleNamespace(status="INACTIVE"),
    ]

    with pytest.raises(
        AutoUserProvisioningError,
        match="global AutoUser service principal is inactive",
    ):
        provision_autouser_for_organization(
            db,
            organization_id=organization_id,
        )

    db.add.assert_not_called()
    db.commit.assert_not_called()


def test_provisioning_rejects_inactive_required_permission():
    organization_id = uuid.uuid4()

    db = Mock()
    db.scalar.side_effect = [
        SimpleNamespace(status="ACTIVE"),
        SimpleNamespace(status="ACTIVE"),
        SimpleNamespace(status="INACTIVE"),
    ]

    with pytest.raises(
        AutoUserProvisioningError,
        match="Required permission is inactive",
    ):
        provision_autouser_for_organization(
            db,
            organization_id=organization_id,
        )

    db.add.assert_not_called()
    db.commit.assert_not_called()


def test_provisioning_rejects_inactive_organization():
    db = Mock()
    db.scalar.return_value = SimpleNamespace(status="INACTIVE")

    with pytest.raises(
        AutoUserProvisioningError,
        match="existing active organization",
    ):
        provision_autouser_for_organization(
            db,
            organization_id=uuid.uuid4(),
        )

    db.add.assert_not_called()
    db.commit.assert_not_called()


def test_provisioning_recovers_inactive_membership_role_and_assignment():
    organization_id = uuid.uuid4()
    service_principal_id = uuid.uuid4()
    membership_id = uuid.uuid4()
    role_id = uuid.uuid4()
    assignment_id = uuid.uuid4()

    propose = permission("quality.dispositions.propose")
    read = permission("quality.dispositions.read")

    organization = SimpleNamespace(status="ACTIVE")
    service_principal = SimpleNamespace(
        id=service_principal_id,
        status="ACTIVE",
    )
    membership = SimpleNamespace(
        id=membership_id,
        status="INACTIVE",
    )
    role = SimpleNamespace(
        id=role_id,
        status="INACTIVE",
    )
    assignment = SimpleNamespace(
        id=assignment_id,
        role_id=role_id,
        facility_id=None,
        status="REVOKED",
    )

    db = Mock()
    db.scalar.side_effect = [
        organization,
        service_principal,
        propose,
        read,
        membership,
        role,
    ]

    role_permissions_result = Mock()
    role_permissions_result.all.return_value = [
        role_permission(organization_id, role_id, propose.id),
        role_permission(organization_id, role_id, read.id),
    ]

    assignments_result = Mock()
    assignments_result.all.return_value = [assignment]

    db.scalars.side_effect = [
        role_permissions_result,
        assignments_result,
    ]

    result = provision_autouser_for_organization(
        db,
        organization_id=organization_id,
    )

    assert result.organization_id == organization_id
    assert result.service_principal_id == service_principal_id
    assert result.membership_id == membership_id
    assert result.role_id == role_id
    assert result.role_assignment_id == assignment_id

    assert membership.status == "ACTIVE"
    assert role.status == "ACTIVE"
    assert assignment.status == "ACTIVE"

    db.add.assert_not_called()
    db.commit.assert_not_called()
    


def test_autouser_revokes_other_active_role_assignments():
    organization_id = uuid.uuid4()
    membership_id = uuid.uuid4()
    role_id = uuid.uuid4()

    other_assignment = SimpleNamespace(
        role_id=uuid.uuid4(),
        facility_id=None,
        status="ACTIVE",
    )
    proposer_assignment = SimpleNamespace(
        id=uuid.uuid4(),
        role_id=role_id,
        facility_id=None,
        status="ACTIVE",
    )

    result_mock = Mock()
    result_mock.all.return_value = [
        other_assignment,
        proposer_assignment,
    ]

    db = Mock()
    db.scalars.return_value = result_mock

    result = _ensure_exclusive_autouser_assignment(
        db,
        organization_id=organization_id,
        membership_id=membership_id,
        role_id=role_id,
    )

    assert other_assignment.status == "REVOKED"
    assert proposer_assignment.status == "ACTIVE"
    assert result is proposer_assignment
    db.add.assert_not_called()


def test_autouser_revokes_facility_scoped_assignment():
    organization_id = uuid.uuid4()
    membership_id = uuid.uuid4()
    role_id = uuid.uuid4()

    facility_assignment = SimpleNamespace(
        role_id=role_id,
        facility_id=uuid.uuid4(),
        status="ACTIVE",
    )
    result_mock = Mock()
    result_mock.all.return_value = [facility_assignment]

    db = Mock()
    db.scalars.return_value = result_mock

    result = _ensure_exclusive_autouser_assignment(
        db,
        organization_id=organization_id,
        membership_id=membership_id,
        role_id=role_id,
    )

    assert facility_assignment.status == "REVOKED"
    db.add.assert_called_once()
    assert result.facility_id is None
    assert result.role_id == role_id
    assert result.status == "ACTIVE"


def test_autouser_preserves_active_organization_proposer_assignment():
    organization_id = uuid.uuid4()
    membership_id = uuid.uuid4()
    role_id = uuid.uuid4()

    assignment = SimpleNamespace(
        role_id=role_id,
        facility_id=None,
        status="ACTIVE",
    )
    result_mock = Mock()
    result_mock.all.return_value = [assignment]

    db = Mock()
    db.scalars.return_value = result_mock

    result = _ensure_exclusive_autouser_assignment(
        db,
        organization_id=organization_id,
        membership_id=membership_id,
        role_id=role_id,
    )

    assert result is assignment
    db.add.assert_not_called()


def test_autouser_reactivates_revoked_proposer_assignment():
    organization_id = uuid.uuid4()
    membership_id = uuid.uuid4()
    role_id = uuid.uuid4()

    assignment = SimpleNamespace(
        role_id=role_id,
        facility_id=None,
        status="REVOKED",
    )
    result_mock = Mock()
    result_mock.all.return_value = [assignment]

    db = Mock()
    db.scalars.return_value = result_mock

    result = _ensure_exclusive_autouser_assignment(
        db,
        organization_id=organization_id,
        membership_id=membership_id,
        role_id=role_id,
    )

    assert result is assignment
    assert assignment.status == "ACTIVE"
    db.add.assert_not_called()


def test_autouser_creates_proposer_assignment_when_missing():
    organization_id = uuid.uuid4()
    membership_id = uuid.uuid4()
    role_id = uuid.uuid4()

    result_mock = Mock()
    result_mock.all.return_value = []

    db = Mock()
    db.scalars.return_value = result_mock

    result = _ensure_exclusive_autouser_assignment(
        db,
        organization_id=organization_id,
        membership_id=membership_id,
        role_id=role_id,
    )

    db.add.assert_called_once_with(result)
    assert result.organization_id == organization_id
    assert result.membership_id == membership_id
    assert result.role_id == role_id
    assert result.facility_id is None
    assert result.status == "ACTIVE"

