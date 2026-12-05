from sqlalchemy import (
    CheckConstraint,
    ForeignKeyConstraint,
    Index,
    UniqueConstraint,
)

from enterprise_flow_ai_api.models import Base
from enterprise_flow_ai_api.models.documents import DocumentExtraction


def test_document_extraction_table_is_registered():
    assert "documents.document_extractions" in Base.metadata.tables
    assert DocumentExtraction.__tablename__ == "document_extractions"
    assert DocumentExtraction.__table__.schema == "documents"


def test_document_extraction_has_required_and_optional_fields():
    table = Base.metadata.tables["documents.document_extractions"]

    required_columns = {
        "id",
        "organization_id",
        "document_id",
        "document_version_id",
        "extraction_profile",
        "attempt_number",
        "status",
        "created_at",
        "status_changed_at",
        "idempotency_key",
        "request_fingerprint",
        "claim_generation",
    }

    optional_columns = {
        "requested_by_membership_id",
        "provider",
        "model_name",
        "prompt_version",
        "schema_version",
        "result_data",
        "validation_data",
        "extracted_text_storage_key",
        "error_code",
        "error_message",
        "started_at",
        "completed_at",
        "worker_id",
        "heartbeat_at",
        "lease_expires_at",
    }

    assert required_columns.issubset(table.c.keys())

    for column_name in required_columns:
        assert table.c[column_name].nullable is False

    for column_name in optional_columns:
        assert table.c[column_name].nullable is True


def test_document_extraction_has_tenant_scoped_foreign_keys():
    table = Base.metadata.tables["documents.document_extractions"]

    composite_targets = {
        tuple(element.target_fullname for element in constraint.elements)
        for constraint in table.constraints
        if isinstance(constraint, ForeignKeyConstraint)
    }

    assert (
        "documents.document_versions.organization_id",
        "documents.document_versions.document_id",
        "documents.document_versions.id",
    ) in composite_targets

    assert (
        "identity.organization_memberships.organization_id",
        "identity.organization_memberships.id",
    ) in composite_targets

    direct_targets = {
        element.target_fullname
        for constraint in table.constraints
        if isinstance(constraint, ForeignKeyConstraint)
        for element in constraint.elements
    }
    assert "platform.organizations.id" in direct_targets


def test_document_extraction_foreign_keys_restrict_parent_deletion():
    table = Base.metadata.tables["documents.document_extractions"]

    constraints = {
        constraint.name: constraint
        for constraint in table.constraints
        if isinstance(constraint, ForeignKeyConstraint)
    }

    expected_names = {
        "fk_document_extractions_org_document_version",
        "fk_document_extractions_requester_membership",
    }

    assert expected_names.issubset(constraints.keys())

    for name in expected_names:
        assert constraints[name].ondelete == "RESTRICT"


def test_document_extraction_has_required_unique_constraints():
    table = Base.metadata.tables["documents.document_extractions"]

    unique_column_sets = {
        tuple(column.name for column in constraint.columns)
        for constraint in table.constraints
        if isinstance(constraint, UniqueConstraint)
    }

    assert ("organization_id", "id") in unique_column_sets
    assert ("organization_id", "idempotency_key") in unique_column_sets
    assert (
        "organization_id",
        "document_version_id",
        "extraction_profile",
        "attempt_number",
    ) in unique_column_sets


def test_document_extraction_has_integrity_checks():
    table = Base.metadata.tables["documents.document_extractions"]

    checks = {
        constraint.name: str(constraint.sqltext)
        for constraint in table.constraints
        if isinstance(constraint, CheckConstraint)
    }

    assert "ck_document_extractions_attempt_number_positive" in checks
    assert "ck_document_extractions_status" in checks
    assert (
        "attempt_number > 0"
        in checks["ck_document_extractions_attempt_number_positive"]
    )
    assert "'SUCCEEDED'" in checks["ck_document_extractions_status"]
    assert "'PARTIAL'" in checks["ck_document_extractions_status"]
    assert "'CANCELLED'" in checks["ck_document_extractions_status"]


def test_document_extraction_has_expected_status_default():
    table = Base.metadata.tables["documents.document_extractions"]
    status = table.c.status

    assert status.default.arg == "PENDING"
    assert str(status.server_default.arg) == "'PENDING'"


def test_document_extraction_has_expected_indexes():
    table = Base.metadata.tables["documents.document_extractions"]

    indexes = {index.name: index for index in table.indexes if isinstance(index, Index)}

    expected_indexes = {
        "ix_document_extractions_org_version_profile_status": (
            "organization_id",
            "document_version_id",
            "extraction_profile",
            "status",
        ),
        "ix_document_extractions_org_created_at": (
            "organization_id",
            "created_at",
        ),
        "ix_document_extractions_status_lease_created": (
            "status",
            "lease_expires_at",
            "created_at",
        ),
    }

    for index_name, expected_columns in expected_indexes.items():
        assert index_name in indexes
        assert (
            tuple(column.name for column in indexes[index_name].columns)
            == expected_columns
        )


def test_document_extraction_uses_expected_data_types():
    table = Base.metadata.tables["documents.document_extractions"]

    assert table.c.result_data.type.__class__.__name__ == "JSONB"
    assert table.c.validation_data.type.__class__.__name__ == "JSONB"
    assert table.c.extraction_profile.type.length == 100
    assert table.c.provider.type.length == 100
    assert table.c.model_name.type.length == 150
    assert table.c.extracted_text_storage_key.type.length == 512
    assert table.c.error_code.type.length == 100
    assert table.c.status.type.length == 24
    assert table.c.idempotency_key.type.length == 255
    assert table.c.request_fingerprint.type.length == 64
    assert table.c.worker_id.type.length == 150
    assert table.c.claim_generation.type.__class__.__name__ == "Integer"
    assert table.c.heartbeat_at.type.timezone is True
    assert table.c.lease_expires_at.type.timezone is True


def test_document_extraction_has_claim_generation_default():
    table = Base.metadata.tables["documents.document_extractions"]
    claim_generation = table.c.claim_generation

    assert claim_generation.nullable is False
    assert claim_generation.default.arg == 0
    assert str(claim_generation.server_default.arg) == "0"
