"""Tests for O2C, S2P, and MQT exception extension models."""

import pytest
from sqlalchemy import CheckConstraint, ForeignKeyConstraint

from enterprise_flow_ai_api.models.mqt import MQTException
from enterprise_flow_ai_api.models.mqt.mqt_exception import (
    _prevent_mqt_exception_delete,
)
from enterprise_flow_ai_api.models.o2c import O2CException
from enterprise_flow_ai_api.models.o2c.o2c_exception import (
    _prevent_o2c_exception_delete,
)
from enterprise_flow_ai_api.models.platform import BusinessException
from enterprise_flow_ai_api.models.s2p import S2PException
from enterprise_flow_ai_api.models.s2p.s2p_exception import (
    _prevent_s2p_exception_delete,
)


def test_parent_has_composite_domain_candidate_key():
    unique_sets = {
        tuple(column.name for column in constraint.columns)
        for constraint in BusinessException.__table__.constraints
        if hasattr(constraint, "columns")
        and constraint.__class__.__name__ == "UniqueConstraint"
    }

    assert ("organization_id", "id", "domain_code") in unique_sets


def test_domain_extensions_have_expected_schemas_and_tables():
    expected = [
        (O2CException, "o2c", "o2c_exceptions", "O2C"),
        (S2PException, "s2p", "s2p_exceptions", "S2P"),
        (MQTException, "mqt", "mqt_exceptions", "MQT"),
    ]

    for model, schema, table_name, domain_code in expected:
        table = model.__table__

        assert table.schema == schema
        assert table.name == table_name
        assert set(table.columns.keys()) == {
            "organization_id",
            "id",
            "domain_code",
        }
        assert table.c.organization_id.type.__class__.__name__ == "Uuid"
        assert table.c.id.type.__class__.__name__ == "Uuid"
        assert table.c.organization_id.primary_key
        assert table.c.id.primary_key
        assert table.c.domain_code.nullable is False
        assert table.c.domain_code.default.arg == domain_code
        assert table.c.domain_code.server_default.arg.text == f"'{domain_code}'"


def test_each_extension_has_domain_check_constraint():
    expected = [
        (O2CException, "O2C"),
        (S2PException, "S2P"),
        (MQTException, "MQT"),
    ]

    for model, domain_code in expected:
        checks = [
            constraint
            for constraint in model.__table__.constraints
            if isinstance(constraint, CheckConstraint)
        ]

        assert any(
            f"domain_code = '{domain_code}'" in str(constraint.sqltext)
            for constraint in checks
        )


def test_each_extension_has_tenant_and_domain_aware_parent_fk():
    models = [O2CException, S2PException, MQTException]

    for model in models:
        foreign_keys = [
            constraint
            for constraint in model.__table__.constraints
            if isinstance(constraint, ForeignKeyConstraint)
        ]

        assert len(foreign_keys) == 1

        foreign_key = foreign_keys[0]

        assert [element.parent.name for element in foreign_key.elements] == [
            "organization_id",
            "id",
            "domain_code",
        ]

        assert [element.target_fullname for element in foreign_key.elements] == [
            "platform.business_exceptions.organization_id",
            "platform.business_exceptions.id",
            "platform.business_exceptions.domain_code",
        ]

        assert foreign_key.ondelete == "RESTRICT"


def test_domain_extensions_have_composite_primary_keys():
    for model in [O2CException, S2PException, MQTException]:
        primary_key_columns = tuple(
            column.name for column in model.__table__.primary_key.columns
        )

        assert primary_key_columns == ("organization_id", "id")


def test_domain_extension_physical_deletes_are_rejected():
    cases = [
        (_prevent_o2c_exception_delete, O2CException),
        (_prevent_s2p_exception_delete, S2PException),
        (_prevent_mqt_exception_delete, MQTException),
    ]

    for listener, model in cases:
        with pytest.raises(
            ValueError,
            match="cannot be physically deleted",
        ):
            listener(None, None, model())
