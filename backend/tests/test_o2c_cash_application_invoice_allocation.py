"""Tests for cash application to invoice allocation ORM model."""

from sqlalchemy import CheckConstraint, ForeignKeyConstraint, UniqueConstraint

from enterprise_flow_ai_api.models.o2c import CashApplicationInvoiceAllocation


def test_cash_application_invoice_allocation_table_identity():
    table = CashApplicationInvoiceAllocation.__table__

    assert table.name == "cash_application_invoice_allocations"
    assert table.schema == "o2c"
    assert {"id", "organization_id"} <= set(table.columns.keys())
    assert ("organization_id", "id") in {
        tuple(column.name for column in constraint.columns)
        for constraint in table.constraints
        if isinstance(constraint, UniqueConstraint)
    }


def test_allocation_has_tenant_aware_cash_application_and_invoice_fks():
    foreign_keys = [
        constraint
        for constraint in CashApplicationInvoiceAllocation.__table__.constraints
        if isinstance(constraint, ForeignKeyConstraint)
    ]

    assert {fk.name for fk in foreign_keys} == {
        "fk_cash_application_invoice_allocations_cash_application",
        "fk_cash_application_invoice_allocations_invoice",
    }

    expected_targets = {
        "fk_cash_application_invoice_allocations_cash_application": [
            "o2c.cash_application_references.organization_id",
            "o2c.cash_application_references.id",
        ],
        "fk_cash_application_invoice_allocations_invoice": [
            "o2c.invoice_references.organization_id",
            "o2c.invoice_references.id",
        ],
    }

    for fk in foreign_keys:
        assert [element.parent.name for element in fk.elements] == [
            "organization_id",
            (
                "cash_application_reference_id"
                if fk.name.endswith("_cash_application")
                else "invoice_reference_id"
            ),
        ]
        assert [element.target_fullname for element in fk.elements] == (
            expected_targets[fk.name]
        )
        assert fk.ondelete == "RESTRICT"


def test_allocation_pair_is_unique_within_organization():
    unique_sets = {
        tuple(column.name for column in constraint.columns)
        for constraint in CashApplicationInvoiceAllocation.__table__.constraints
        if isinstance(constraint, UniqueConstraint)
    }

    assert (
        "organization_id",
        "cash_application_reference_id",
        "invoice_reference_id",
    ) in unique_sets


def test_allocation_amount_and_currency_are_required():
    columns = CashApplicationInvoiceAllocation.__table__.columns

    assert columns.allocated_amount.nullable is False
    assert columns.allocated_amount.type.precision == 18
    assert columns.allocated_amount.type.scale == 4
    assert columns.currency_code.nullable is False
    assert columns.currency_code.type.length == 3


def test_allocation_amount_must_be_positive():
    checks = [
        str(constraint.sqltext)
        for constraint in CashApplicationInvoiceAllocation.__table__.constraints
        if isinstance(constraint, CheckConstraint)
    ]

    assert any("allocated_amount > 0" in check for check in checks)


def test_allocation_has_optional_source_snapshot():
    columns = CashApplicationInvoiceAllocation.__table__.columns

    assert columns.source_snapshot.nullable is True
    assert columns.created_at.nullable is False
    assert columns.updated_at.nullable is False
