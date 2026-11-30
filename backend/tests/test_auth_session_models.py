"""Tests for OIDC transaction and application session models."""

from sqlalchemy import CheckConstraint, ForeignKeyConstraint, Index

from enterprise_flow_ai_api.models import Base, identity


def test_auth_tables_are_registered():
    expected = {
        "identity.oidc_login_transactions",
        "identity.application_sessions",
    }

    assert expected.issubset(Base.metadata.tables.keys())


def test_oidc_transaction_has_one_pending_per_browser_index():
    table = Base.metadata.tables["identity.oidc_login_transactions"]

    index = next(
        item
        for item in table.indexes
        if item.name == "uq_oidc_login_transactions_browser_pending"
    )

    assert isinstance(index, Index)
    assert index.unique is True
    assert tuple(column.name for column in index.columns) == ("browser_binding_hash",)
    assert str(index.dialect_options["postgresql"]["where"]) == ("status = 'PENDING'")


def test_oidc_transaction_state_hash_is_unique():
    table = Base.metadata.tables["identity.oidc_login_transactions"]

    index = next(
        item
        for item in table.indexes
        if item.name == "uq_oidc_login_transactions_state_hash"
    )

    assert index.unique is True
    assert tuple(column.name for column in index.columns) == ("state_hash",)


def test_oidc_transaction_persists_only_protected_protocol_values():
    table = Base.metadata.tables["identity.oidc_login_transactions"]

    assert table.c.browser_binding_hash.type.length == 64
    assert table.c.state_hash.type.length == 64
    assert table.c.nonce_hash.type.length == 64
    assert table.c.pkce_verifier_encrypted.nullable is False
    assert table.c.expires_at.nullable is False
    assert table.c.completed_at.nullable is True


def test_oidc_transaction_has_valid_status_constraint():
    table = Base.metadata.tables["identity.oidc_login_transactions"]

    assert any(
        isinstance(constraint, CheckConstraint)
        and "PENDING" in str(constraint.sqltext)
        and "CONSUMED" in str(constraint.sqltext)
        and "SUPERSEDED" in str(constraint.sqltext)
        for constraint in table.constraints
    )


def test_application_session_has_unique_session_hash():
    table = Base.metadata.tables["identity.application_sessions"]

    index = next(
        item
        for item in table.indexes
        if item.name == "uq_application_sessions_session_id_hash"
    )

    assert index.unique is True
    assert tuple(column.name for column in index.columns) == ("session_id_hash",)


def test_application_session_references_enterpriseflow_user():
    table = Base.metadata.tables["identity.application_sessions"]

    foreign_keys = {
        element.target_fullname
        for constraint in table.constraints
        if isinstance(constraint, ForeignKeyConstraint)
        for element in constraint.elements
    }

    assert "identity.users.id" in foreign_keys
    assert table.c.user_id.nullable is False


def test_application_session_stores_hashes_not_raw_tokens():
    table = Base.metadata.tables["identity.application_sessions"]

    assert table.c.session_id_hash.type.length == 64
    assert table.c.csrf_token_hash.type.length == 64
    assert table.c.revoked_at.nullable is True
    assert table.c.revocation_reason.nullable is True


def test_application_session_revocation_constraint():
    table = Base.metadata.tables["identity.application_sessions"]

    assert any(
        isinstance(constraint, CheckConstraint)
        and "revocation_reason" in str(constraint.sqltext)
        and "revoked_at" in str(constraint.sqltext)
        for constraint in table.constraints
    )


def test_identity_package_exports_auth_models():
    assert identity.ApplicationSession.__tablename__ == "application_sessions"
    assert identity.OIDCLoginTransaction.__tablename__ == "oidc_login_transactions"
