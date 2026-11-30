"""Tests for typed document association ORM models."""

import pytest
from sqlalchemy import CheckConstraint, ForeignKeyConstraint, Index

from enterprise_flow_ai_api.models.documents import (
    DocumentApprovalRequest,
    DocumentBusinessException,
    DocumentWorkflowInstance,
    DocumentWorkflowTask,
)

ASSOCIATIONS = [
    (
        DocumentBusinessException,
        "document_business_exceptions",
        "business_exception_id",
        "platform.business_exceptions",
        False,
    ),
    (
        DocumentWorkflowInstance,
        "document_workflow_instances",
        "workflow_instance_id",
        "workflow.workflow_instances",
        False,
    ),
    (
        DocumentWorkflowTask,
        "document_workflow_tasks",
        "workflow_task_id",
        "workflow.workflow_tasks",
        False,
    ),
    (
        DocumentApprovalRequest,
        "document_approval_requests",
        "approval_request_id",
        "workflow.approval_requests",
        True,
    ),
]


@pytest.mark.parametrize(
    ("model", "table_name", "target_column", "target_table", "version_required"),
    ASSOCIATIONS,
)
def test_document_association_table_contract(
    model,
    table_name,
    target_column,
    target_table,
    version_required,
):
    table = model.__table__

    assert table.name == table_name
    assert table.schema == "documents"

    columns = table.columns

    assert columns.organization_id.nullable is False
    assert columns.document_id.nullable is False
    assert columns[target_column].nullable is False
    assert columns.purpose.nullable is False
    assert columns.purpose.type.length == 100
    assert columns.document_version_id.nullable is not version_required
    assert columns.added_by_user_id.nullable is True
    assert columns.status.nullable is False
    assert columns.created_at.nullable is False

    assert ("organization_id", "id") in {
        tuple(column.name for column in constraint.columns)
        for constraint in table.constraints
        if hasattr(constraint, "columns")
        and constraint.__class__.__name__ == "UniqueConstraint"
    }

    foreign_keys = {
        fk.name: fk for fk in table.constraints if isinstance(fk, ForeignKeyConstraint)
    }

    assert foreign_keys[f"fk_{table_name}_org_document"].ondelete == "RESTRICT"
    assert foreign_keys[f"fk_{table_name}_org_target"].ondelete == "RESTRICT"
    assert foreign_keys[f"fk_{table_name}_org_document_version"].ondelete == "RESTRICT"

    target_fk = foreign_keys[f"fk_{table_name}_org_target"]
    assert [element.target_fullname for element in target_fk.elements] == [
        f"{target_table}.organization_id",
        f"{target_table}.id",
    ]


@pytest.mark.parametrize(
    ("model", "table_name", "target_column", "target_table", "version_required"),
    ASSOCIATIONS,
)
def test_document_association_active_link_is_unique(
    model,
    table_name,
    target_column,
    target_table,
    version_required,
):
    indexes = {
        index.name: index
        for index in model.__table__.indexes
        if isinstance(index, Index)
    }

    active_index = indexes[f"uq_{table_name}_active_link"]

    assert active_index.unique is True
    assert [column.name for column in active_index.columns] == [
        "organization_id",
        "document_id",
        target_column,
        "purpose",
        "document_version_id",
    ]
    assert active_index.dialect_options["postgresql"]["nulls_not_distinct"] is True
    assert str(active_index.dialect_options["postgresql"]["where"]) == (
        "status = 'ACTIVE'"
    )


@pytest.mark.parametrize(
    ("model", "table_name", "target_column", "target_table", "version_required"),
    ASSOCIATIONS,
)
def test_document_association_lifecycle_and_actor_constraints(
    model,
    table_name,
    target_column,
    target_table,
    version_required,
):
    table = model.__table__

    checks = {
        str(constraint.sqltext)
        for constraint in table.constraints
        if isinstance(constraint, CheckConstraint)
    }

    assert any("ACTIVE" in check and "ARCHIVED" in check for check in checks)
    assert any("archived_at IS NOT NULL" in check for check in checks)

    for column_name in ("added_by_user_id", "archived_by_user_id"):
        column = table.columns[column_name]
        assert column.nullable is True
        assert {fk.target_fullname for fk in column.foreign_keys} == {
            "identity.users.id"
        }


def test_approval_document_association_requires_exact_version():
    columns = DocumentApprovalRequest.__table__.columns

    assert columns.document_version_id.nullable is False
    assert columns.approval_request_id.nullable is False


def test_other_document_associations_allow_logical_document_link():
    for model in (
        DocumentBusinessException,
        DocumentWorkflowInstance,
        DocumentWorkflowTask,
    ):
        assert model.__table__.columns.document_version_id.nullable is True
