"""Tests for the audit event ORM model."""

from sqlalchemy import CheckConstraint, ForeignKeyConstraint
from sqlalchemy.orm import configure_mappers

from enterprise_flow_ai_api.models import Base, audit


def test_audit_event_table_is_registered():
    assert "audit.audit_events" in Base.metadata.tables


def test_audit_event_has_expected_columns():
    table = Base.metadata.tables["audit.audit_events"]

    expected_columns = {
        "id",
        "organization_id",
        "facility_id",
        "actor_type",
        "actor_user_id",
        "actor_identifier",
        "event_type",
        "action",
        "target_type",
        "target_id",
        "occurred_at",
        "correlation_id",
        "causation_id",
        "outcome",
        "before_state_ref",
        "after_state_ref",
        "event_metadata",
        "created_at",
    }

    assert expected_columns.issubset(table.columns.keys())


def test_audit_event_has_actor_and_outcome_constraints():
    table = Base.metadata.tables["audit.audit_events"]

    constraint_names = {
        constraint.name
        for constraint in table.constraints
        if isinstance(constraint, CheckConstraint)
    }

    assert "ck_audit_events_actor_type" in constraint_names
    assert "ck_audit_events_actor_identity" in constraint_names
    assert "ck_audit_events_outcome" in constraint_names
    assert "ck_audit_events_facility_requires_organization" in constraint_names


def test_audit_event_has_organization_and_facility_scoped_foreign_key():
    table = Base.metadata.tables["audit.audit_events"]

    composite_targets = {
        tuple(element.target_fullname for element in constraint.elements)
        for constraint in table.constraints
        if isinstance(constraint, ForeignKeyConstraint)
    }

    assert (
        "platform.facilities.organization_id",
        "platform.facilities.id",
    ) in composite_targets


def test_audit_event_has_actor_and_causation_foreign_keys():
    table = Base.metadata.tables["audit.audit_events"]

    foreign_key_targets = {
        element.target_fullname
        for constraint in table.constraints
        if isinstance(constraint, ForeignKeyConstraint)
        for element in constraint.elements
    }

    assert "identity.users.id" in foreign_key_targets
    assert "audit.audit_events.id" in foreign_key_targets


def test_audit_event_has_query_indexes():
    table = Base.metadata.tables["audit.audit_events"]

    index_names = {index.name for index in table.indexes}

    expected_indexes = {
        "ix_audit_events_org_occurred_at",
        "ix_audit_events_facility_occurred_at",
        "ix_audit_events_actor_user_occurred_at",
        "ix_audit_events_target",
        "ix_audit_events_correlation_id",
        "ix_audit_events_causation_id",
        "ix_audit_events_org_facility",
    }

    assert expected_indexes.issubset(index_names)


def test_audit_event_metadata_uses_postgresql_jsonb():
    table = Base.metadata.tables["audit.audit_events"]

    assert table.c.event_metadata.type.__class__.__name__ == "JSONB"
    assert table.c.event_metadata.nullable is False


def test_audit_event_relationships_resolve():
    configure_mappers()

    assert audit.AuditEvent.actor_user.property
    assert audit.AuditEvent.caused_by.property
    assert audit.AuditEvent.caused_events.property


def test_audit_event_requires_metadata_json_object():
    table = Base.metadata.tables["audit.audit_events"]

    constraint_names = {
        constraint.name
        for constraint in table.constraints
        if isinstance(constraint, CheckConstraint)
    }

    assert "ck_audit_events_event_metadata_object" in constraint_names


def test_audit_event_has_database_uuid_defaults():
    table = Base.metadata.tables["audit.audit_events"]

    assert table.c.id.server_default is not None
    assert table.c.correlation_id.server_default is not None
