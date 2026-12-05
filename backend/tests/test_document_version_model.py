from sqlalchemy import CheckConstraint, ForeignKeyConstraint, Index, UniqueConstraint

from enterprise_flow_ai_api.models import Base
from enterprise_flow_ai_api.models.documents import DocumentVersion


def test_document_version_table_is_registered():
    assert "documents.document_versions" in Base.metadata.tables
    assert DocumentVersion.__tablename__ == "document_versions"
    assert DocumentVersion.__table__.schema == "documents"


def test_document_version_has_required_and_optional_fields():
    table = Base.metadata.tables["documents.document_versions"]

    required_columns = {
        "id",
        "organization_id",
        "document_id",
        "version_number",
        "storage_provider",
        "storage_key",
        "size_bytes",
        "sha256",
        "status",
        "created_at",
        "status_changed_at",
    }

    optional_columns = {
        "original_filename",
        "media_type",
        "uploaded_by_membership_id",
    }

    assert required_columns.issubset(table.c.keys())

    for column_name in required_columns:
        assert table.c[column_name].nullable is False

    for column_name in optional_columns:
        assert table.c[column_name].nullable is True


def test_document_version_has_tenant_scoped_foreign_keys():
    table = Base.metadata.tables["documents.document_versions"]

    composite_targets = {
        tuple(element.target_fullname for element in constraint.elements)
        for constraint in table.constraints
        if isinstance(constraint, ForeignKeyConstraint)
    }

    assert (
        "documents.documents.organization_id",
        "documents.documents.id",
    ) in composite_targets

    assert (
        "identity.organization_memberships.organization_id",
        "identity.organization_memberships.id",
    ) in composite_targets

    assert "platform.organizations.id" in {
        element.target_fullname
        for constraint in table.constraints
        if isinstance(constraint, ForeignKeyConstraint)
        for element in constraint.elements
    }


def test_document_version_foreign_keys_restrict_parent_deletion():
    table = Base.metadata.tables["documents.document_versions"]

    expected_names = {
        "fk_document_versions_org_document",
        "fk_document_versions_uploader_membership",
    }

    constraints = {
        constraint.name: constraint
        for constraint in table.constraints
        if isinstance(constraint, ForeignKeyConstraint)
    }

    assert expected_names.issubset(constraints.keys())

    for name in expected_names:
        assert constraints[name].ondelete == "RESTRICT"


def test_document_version_has_required_unique_constraints():
    table = Base.metadata.tables["documents.document_versions"]

    unique_column_sets = {
        tuple(column.name for column in constraint.columns)
        for constraint in table.constraints
        if isinstance(constraint, UniqueConstraint)
    }

    assert ("organization_id", "id") in unique_column_sets
    assert ("organization_id", "document_id", "id") in unique_column_sets
    assert (
        "organization_id",
        "document_id",
        "version_number",
    ) in unique_column_sets
    assert ("storage_provider", "storage_key") in unique_column_sets


def test_document_version_has_integrity_check_constraints():
    table = Base.metadata.tables["documents.document_versions"]

    check_constraints = {
        constraint.name: str(constraint.sqltext)
        for constraint in table.constraints
        if isinstance(constraint, CheckConstraint)
    }

    assert "ck_document_versions_version_number_positive" in check_constraints
    assert "ck_document_versions_size_bytes_nonnegative" in check_constraints
    assert "ck_document_versions_sha256_length" in check_constraints
    assert "ck_document_versions_status" in check_constraints

    assert (
        "version_number > 0"
        in check_constraints["ck_document_versions_version_number_positive"]
    )
    assert (
        "size_bytes >= 0"
        in check_constraints["ck_document_versions_size_bytes_nonnegative"]
    )
    assert (
        "length(sha256) = 64" in check_constraints["ck_document_versions_sha256_length"]
    )


def test_document_version_has_expected_status_default():
    table = Base.metadata.tables["documents.document_versions"]
    status = table.c.status

    assert status.default.arg == "PENDING_SCAN"
    assert str(status.server_default.arg) == "'PENDING_SCAN'"


def test_document_version_has_expected_indexes():
    table = Base.metadata.tables["documents.document_versions"]

    indexes = {index.name: index for index in table.indexes if isinstance(index, Index)}

    expected_indexes = {
        "ix_document_versions_org_document_status": (
            "organization_id",
            "document_id",
            "status",
        ),
        "ix_document_versions_org_created_at": (
            "organization_id",
            "created_at",
        ),
    }

    for index_name, expected_columns in expected_indexes.items():
        assert index_name in indexes
        assert (
            tuple(column.name for column in indexes[index_name].columns)
            == expected_columns
        )


def test_document_version_uses_expected_storage_metadata_types():
    table = Base.metadata.tables["documents.document_versions"]

    assert table.c.size_bytes.type.__class__.__name__ == "BigInteger"
    assert table.c.sha256.type.length == 64
    assert table.c.storage_provider.type.length == 100
    assert table.c.storage_key.type.length == 512
    assert table.c.status.type.length == 24
