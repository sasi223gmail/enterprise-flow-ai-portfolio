"""Tests for role- and permission-based authorization dependencies."""

from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi import HTTPException

from enterprise_flow_ai_api.api.authorization import require_permission


@pytest.fixture
def authorization_context():
    user_id = uuid4()
    organization_id = uuid4()
    membership_id = uuid4()

    principal = SimpleNamespace(
        user=SimpleNamespace(id=user_id, status="ACTIVE"),
        membership=SimpleNamespace(
            id=membership_id,
            user_id=user_id,
            organization_id=organization_id,
            status="ACTIVE",
        ),
        organization=SimpleNamespace(
            id=organization_id,
            status="ACTIVE",
        ),
    )

    request = SimpleNamespace(path_params={})
    db = MagicMock()

    return SimpleNamespace(
        principal=principal,
        request=request,
        db=db,
        organization_id=organization_id,
        membership_id=membership_id,
    )


def _scalar_result(value):
    result = MagicMock()
    result.scalar_one_or_none.return_value = value
    return result


def test_require_permission_allows_organization_wide_assignment(
    authorization_context,
):
    context = authorization_context
    context.db.execute.return_value = _scalar_result(uuid4())

    dependency = require_permission("tickets.read")
    result = dependency(context.request, context.principal, context.db)

    assert result is context.principal
    context.db.execute.assert_called_once()

    statement = context.db.execute.call_args.args[0]
    sql = str(statement)

    assert "user_role_assignments.facility_id IS NULL" in sql
    assert "user_role_assignments.membership_id" in sql
    assert "user_role_assignments.organization_id" in sql
    assert "identity.permissions.code" in sql


def test_require_permission_allows_matching_facility_assignment(
    authorization_context,
):
    context = authorization_context
    facility_id = uuid4()
    context.request.path_params = {"facility_id": str(facility_id)}

    context.db.execute.side_effect = [
        _scalar_result(facility_id),
        _scalar_result(uuid4()),
    ]

    dependency = require_permission("tickets.update")
    result = dependency(context.request, context.principal, context.db)

    assert result is context.principal
    assert context.db.execute.call_count == 2

    facility_statement = context.db.execute.call_args_list[0].args[0]
    assert "platform.facilities.status" in str(facility_statement)

    permission_statement = context.db.execute.call_args_list[1].args[0]
    sql = str(permission_statement)

    assert "user_role_assignments.facility_id IS NULL" in sql
    assert "user_role_assignments.facility_id =" in sql


def test_require_permission_rejects_missing_permission(
    authorization_context,
):
    context = authorization_context
    context.db.execute.return_value = _scalar_result(None)

    dependency = require_permission("tickets.delete")

    with pytest.raises(HTTPException) as exc_info:
        dependency(context.request, context.principal, context.db)

    assert exc_info.value.status_code == 403
    assert exc_info.value.detail == "Permission denied."


def test_require_permission_rejects_inactive_or_foreign_facility(
    authorization_context,
):
    context = authorization_context
    context.request.path_params = {"facility_id": str(uuid4())}
    context.db.execute.return_value = _scalar_result(None)

    dependency = require_permission("tickets.read")

    with pytest.raises(HTTPException) as exc_info:
        dependency(context.request, context.principal, context.db)

    assert exc_info.value.status_code == 404
    assert exc_info.value.detail == "Facility not found."
    context.db.execute.assert_called_once()


def test_require_permission_rejects_invalid_facility_id(
    authorization_context,
):
    context = authorization_context
    context.request.path_params = {"facility_id": "not-a-uuid"}

    dependency = require_permission("tickets.read")

    with pytest.raises(HTTPException) as exc_info:
        dependency(context.request, context.principal, context.db)

    assert exc_info.value.status_code == 404
    context.db.execute.assert_not_called()


def test_require_permission_rejects_blank_permission_code():
    with pytest.raises(ValueError, match="permission_code"):
        require_permission("  ")
