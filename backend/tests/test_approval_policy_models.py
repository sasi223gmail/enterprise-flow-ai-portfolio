"""Tests for approval policy ORM models."""

from sqlalchemy import CheckConstraint, ForeignKeyConstraint, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB

from enterprise_flow_ai_api.models.workflow import (
    ApprovalPolicy,
    ApprovalPolicyVersion,
)


def _unique_column_sets(model):
    return {
        tuple(column.name for column in constraint.columns)
        for constraint in model.__table__.constraints
        if isinstance(constraint, UniqueConstraint)
    }


def _check_names(model):
    return {
        constraint.name
        for constraint in model.__table__.constraints
        if isinstance(constraint, CheckConstraint)
    }


def test_approval_policy_metadata_and_schema():
    table = ApprovalPolicy.__table__

    assert table.schema == "workflow"
    assert table.name == "approval_policies"

    assert {
        "id",
        "organization_id",
        "code",
        "name",
        "description",
        "status",
        "created_at",
        "updated_at",
    }.issubset(table.columns.keys())

    assert ("organization_id", "id") in _unique_column_sets(ApprovalPolicy)
    assert ("organization_id", "code") in _unique_column_sets(ApprovalPolicy)
    assert any(name.endswith("_status") for name in _check_names(ApprovalPolicy))


def test_approval_policy_version_metadata_and_schema():
    table = ApprovalPolicyVersion.__table__

    assert table.schema == "workflow"
    assert table.name == "approval_policy_versions"
    assert isinstance(table.c.policy_data.type, JSONB)

    assert table.c.organization_id.nullable is False
    assert table.c.approval_policy_id.nullable is False
    assert table.c.created_by_membership_id.nullable is False
    assert table.c.published_at.nullable is True


def test_approval_policy_version_has_tenant_aware_foreign_keys():
    constraints = {
        constraint.name: constraint
        for constraint in ApprovalPolicyVersion.__table__.constraints
        if isinstance(constraint, ForeignKeyConstraint)
    }

    expected = {
        "fk_approval_policy_versions_org_policy",
        "fk_approval_policy_versions_creator_membership",
    }

    assert expected.issubset(constraints.keys())

    for name in expected:
        assert len(constraints[name].elements) == 2


def test_approval_policy_version_has_version_scoped_uniqueness():
    unique_sets = _unique_column_sets(ApprovalPolicyVersion)

    assert (
        "organization_id",
        "approval_policy_id",
        "version_number",
    ) in unique_sets

    assert (
        "organization_id",
        "approval_policy_id",
        "id",
    ) in unique_sets


def test_approval_policy_version_has_lifecycle_constraints():
    names = _check_names(ApprovalPolicyVersion)

    assert any(name.endswith("_version_number_positive") for name in names)
    assert any(name.endswith("_status") for name in names)
    assert any(name.endswith("_publication_timestamp_consistent") for name in names)
