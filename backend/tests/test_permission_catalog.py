"""Tests for the central application permission catalogue."""

from dataclasses import FrozenInstanceError

import pytest

from enterprise_flow_ai_api.core.permission_catalog import (
    ORGANIZATIONS_READ,
    PERMISSION_CATALOGUE,
    PERMISSIONS_BY_CODE,
    PermissionDefinition,
    build_permission_index,
    get_permission_definition,
)


def test_catalogue_contains_standard_permissions():
    assert len(PERMISSION_CATALOGUE) == 11
    assert {
        "documents.rag.approve",
        "documents.rag.revoke",
        "documents.rag.retrieve",
    }.issubset(PERMISSIONS_BY_CODE)
    assert PERMISSION_CATALOGUE[0] == ORGANIZATIONS_READ

    expected_codes = {
        "organizations.read",
        "quality.dispositions.propose",
        "quality.dispositions.approve",
        "quality.dispositions.read",
        "quality.inspections.create",
        "quality.inspections.measurements.record",
        "quality.inspections.read",
        "quality.customers.read",
        "documents.rag.approve",
        "documents.rag.revoke",
        "documents.rag.retrieve",
    }

    assert set(PERMISSIONS_BY_CODE) == expected_codes


def test_permission_lookup_returns_definition():
    assert get_permission_definition("organizations.read") is ORGANIZATIONS_READ


def test_permission_lookup_returns_none_for_unknown_code():
    assert get_permission_definition("unknown.permission") is None


def test_permission_definition_is_immutable():
    with pytest.raises(FrozenInstanceError):
        ORGANIZATIONS_READ.code = "organizations.write"


def test_permission_index_is_immutable():
    with pytest.raises(TypeError):
        PERMISSIONS_BY_CODE["organizations.write"] = ORGANIZATIONS_READ


def test_permission_index_rejects_duplicate_codes():
    duplicate = PermissionDefinition(
        code="organizations.read",
        name="Duplicate organization read",
        description="Duplicate definition for testing.",
    )

    with pytest.raises(ValueError, match="Duplicate permission code"):
        build_permission_index((ORGANIZATIONS_READ, duplicate))


@pytest.mark.parametrize(
    ("field_values", "error"),
    [
        (
            {"code": " ", "name": "Valid name", "description": "Valid description"},
            "Permission code must not be blank",
        ),
        (
            {"code": "valid.read", "name": "", "description": "Valid description"},
            "Permission name must not be blank",
        ),
        (
            {"code": "valid.read", "name": "Valid name", "description": " "},
            "Permission description must not be blank",
        ),
        (
            {
                "code": "x" * 151,
                "name": "Valid name",
                "description": "Valid description",
            },
            "Permission code must not exceed 150 characters",
        ),
    ],
)
def test_permission_definition_rejects_invalid_metadata(field_values, error):
    with pytest.raises(ValueError, match=error):
        PermissionDefinition(**field_values)
