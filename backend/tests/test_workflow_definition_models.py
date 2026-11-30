"""Tests for workflow definition ORM models."""

from sqlalchemy import CheckConstraint, ForeignKeyConstraint, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB

from enterprise_flow_ai_api.models.workflow import (
    WorkflowDefinition,
    WorkflowDefinitionVersion,
)


def test_workflow_definition_table_metadata():
    table = WorkflowDefinition.__table__

    assert table.schema == "workflow"
    assert table.name == "workflow_definitions"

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

    unique_constraints = [
        constraint
        for constraint in table.constraints
        if isinstance(constraint, UniqueConstraint)
    ]

    unique_column_sets = {
        tuple(column.name for column in constraint.columns)
        for constraint in unique_constraints
    }

    assert ("organization_id", "id") in unique_column_sets
    assert ("organization_id", "code") in unique_column_sets


def test_workflow_definition_version_table_metadata():
    table = WorkflowDefinitionVersion.__table__

    assert table.schema == "workflow"
    assert table.name == "workflow_definition_versions"

    assert isinstance(table.c.definition_data.type, JSONB)

    assert table.c.organization_id.nullable is False
    assert table.c.workflow_definition_id.nullable is False
    assert table.c.created_by_membership_id.nullable is False


def test_workflow_definition_version_has_tenant_aware_foreign_keys():
    table = WorkflowDefinitionVersion.__table__

    composite_foreign_keys = [
        constraint
        for constraint in table.constraints
        if isinstance(constraint, ForeignKeyConstraint)
        and len(constraint.elements) == 2
    ]

    assert len(composite_foreign_keys) == 2

    referred_tables = {
        element.target_fullname
        for constraint in composite_foreign_keys
        for element in constraint.elements
    }

    assert "workflow.workflow_definitions.organization_id" in referred_tables
    assert "identity.organization_memberships.organization_id" in referred_tables


def test_workflow_definition_version_has_version_uniqueness():
    table = WorkflowDefinitionVersion.__table__

    unique_constraints = [
        constraint
        for constraint in table.constraints
        if isinstance(constraint, UniqueConstraint)
    ]

    unique_column_sets = {
        tuple(column.name for column in constraint.columns)
        for constraint in unique_constraints
    }

    assert (
        "organization_id",
        "workflow_definition_id",
        "version_number",
    ) in unique_column_sets


def test_workflow_definition_version_has_lifecycle_constraints():
    table = WorkflowDefinitionVersion.__table__

    check_constraints = [
        constraint
        for constraint in table.constraints
        if isinstance(constraint, CheckConstraint)
    ]

    assert len(check_constraints) == 3
