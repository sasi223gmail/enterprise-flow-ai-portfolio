"""Tests for organization- and facility-scoped permission enforcement."""

from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy.dialects import postgresql

from enterprise_flow_ai_api.api.dependencies import (
    authorize_production_batch,
    authorize_quality_inspection,
    require_permission,
)


def test_batch_authorization_resolves_tenant_scoped_facility(monkeypatch):
    db = Mock()
    principal = _principal()
    batch = SimpleNamespace(id=uuid4(), facility_id=uuid4())
    db.scalar.return_value = batch
    permission_check = Mock()

    monkeypatch.setattr(
        "enterprise_flow_ai_api.api.dependencies.require_permission",
        permission_check,
    )

    result = authorize_production_batch(
        db,
        principal=principal,
        batch_id=batch.id,
        permission_code="quality.inspections.create",
    )

    assert result is batch
    statement = db.scalar.call_args.args[0]
    compiled = statement.compile(dialect=postgresql.dialect())
    assert "FOR UPDATE" in str(compiled)
    assert principal.organization.id in compiled.params.values()

    permission_check.assert_called_once_with(
        db,
        principal=principal,
        permission_code="quality.inspections.create",
        facility_id=batch.facility_id,
    )


def test_batch_authorization_hides_cross_tenant_or_missing_batch(monkeypatch):
    db = Mock()
    db.scalar.return_value = None
    permission_check = Mock()

    monkeypatch.setattr(
        "enterprise_flow_ai_api.api.dependencies.require_permission",
        permission_check,
    )

    with pytest.raises(HTTPException) as exc_info:
        authorize_production_batch(
            db,
            principal=_principal(),
            batch_id=uuid4(),
            permission_code="quality.inspections.create",
        )

    assert exc_info.value.status_code == 404
    permission_check.assert_not_called()


def test_inspection_authorization_resolves_batch_before_permission(monkeypatch):
    db = Mock()
    principal = _principal()
    inspection_id = uuid4()
    batch_id = uuid4()
    batch = SimpleNamespace(id=batch_id, facility_id=uuid4())
    db.scalar.side_effect = [batch_id, batch_id]
    batch_authorization = Mock(return_value=batch)

    monkeypatch.setattr(
        "enterprise_flow_ai_api.api.dependencies.authorize_production_batch",
        batch_authorization,
    )

    result = authorize_quality_inspection(
        db,
        principal=principal,
        inspection_id=inspection_id,
        permission_code="quality.inspections.read",
    )

    assert result is batch
    batch_authorization.assert_called_once_with(
        db,
        principal=principal,
        batch_id=batch_id,
        permission_code="quality.inspections.read",
        lock=True,
    )

    second_statement = db.scalar.call_args_list[1].args[0]
    compiled = second_statement.compile(dialect=postgresql.dialect())
    assert "FOR UPDATE" in str(compiled)


def test_inspection_authorization_hides_missing_inspection():
    db = Mock()
    db.scalar.return_value = None

    with pytest.raises(HTTPException) as exc_info:
        authorize_quality_inspection(
            db,
            principal=_principal(),
            inspection_id=uuid4(),
            permission_code="quality.inspections.read",
        )

    assert exc_info.value.status_code == 404
    assert db.scalar.call_count == 1


def test_inspection_authorization_rejects_changed_batch_association(monkeypatch):
    db = Mock()
    principal = _principal()
    original_batch_id = uuid4()
    changed_batch_id = uuid4()
    batch = SimpleNamespace(id=original_batch_id, facility_id=uuid4())
    db.scalar.side_effect = [original_batch_id, changed_batch_id]

    monkeypatch.setattr(
        "enterprise_flow_ai_api.api.dependencies.authorize_production_batch",
        Mock(return_value=batch),
    )

    with pytest.raises(HTTPException) as exc_info:
        authorize_quality_inspection(
            db,
            principal=principal,
            inspection_id=uuid4(),
            permission_code="quality.inspections.measurements.record",
        )

    assert exc_info.value.status_code == 404


def _principal():
    return SimpleNamespace(
        organization=SimpleNamespace(id=uuid4()),
        membership=SimpleNamespace(id=uuid4()),
    )


def test_permission_allows_matching_facility_or_organization_assignment():
    db = Mock()
    db.scalar.return_value = uuid4()
    principal = _principal()
    facility_id = uuid4()

    require_permission(
        db,
        principal=principal,
        permission_code="quality.inspections.create",
        facility_id=facility_id,
    )

    statement = db.scalar.call_args.args[0]
    compiled = statement.compile(dialect=postgresql.dialect())
    sql = str(compiled)

    assert "facility_id IS NULL" in sql
    assert "facility_id =" in sql
    assert "ACTIVE" in compiled.params.values()
    assert facility_id in compiled.params.values()
    assert principal.organization.id in compiled.params.values()
    assert principal.membership.id in compiled.params.values()


def test_permission_denies_when_no_matching_assignment_exists():
    db = Mock()
    db.scalar.return_value = None

    with pytest.raises(HTTPException) as exc_info:
        require_permission(
            db,
            principal=_principal(),
            permission_code="quality.inspections.create",
            facility_id=uuid4(),
        )

    assert exc_info.value.status_code == 403


def test_organization_scope_does_not_accept_facility_only_assignments():
    db = Mock()
    db.scalar.return_value = None

    with pytest.raises(HTTPException) as exc_info:
        require_permission(
            db,
            principal=_principal(),
            permission_code="organizations.read",
            facility_id=None,
        )

    assert exc_info.value.status_code == 403

    statement = db.scalar.call_args.args[0]
    compiled = statement.compile(dialect=postgresql.dialect())

    assert "facility_id IS NULL" in str(compiled)
    assert "facility_id =" not in str(compiled)


def test_permission_rejects_unknown_catalogue_code_before_database_query():
    db = Mock()

    with pytest.raises(ValueError, match="not registered"):
        require_permission(
            db,
            principal=_principal(),
            permission_code="quality.unknown",
            facility_id=uuid4(),
        )

    db.scalar.assert_not_called()
