"""Tests for typed O2C external reference models."""

from sqlalchemy import CheckConstraint, ForeignKeyConstraint, UniqueConstraint

from enterprise_flow_ai_api.models.o2c import (
    CashApplicationReference,
    CustomerDispute,
    CustomerReference,
    DeductionReference,
    InvoiceReference,
    SalesOrderLineReference,
    SalesOrderReference,
    ShipmentReference,
)

O2C_MODELS = (
    CustomerReference,
    SalesOrderReference,
    SalesOrderLineReference,
    ShipmentReference,
    InvoiceReference,
    CustomerDispute,
    DeductionReference,
    CashApplicationReference,
)


def _unique_sets(model):
    return {
        tuple(column.name for column in constraint.columns)
        for constraint in model.__table__.constraints
        if isinstance(constraint, UniqueConstraint)
    }


def _foreign_keys(model):
    return [
        constraint
        for constraint in model.__table__.constraints
        if isinstance(constraint, ForeignKeyConstraint)
    ]


def _check_constraints(model):
    return [
        str(constraint.sqltext)
        for constraint in model.__table__.constraints
        if isinstance(constraint, CheckConstraint)
    ]


def test_all_o2c_reference_models_are_registered():
    expected_tables = {
        "customer_references",
        "sales_order_references",
        "sales_order_line_references",
        "shipment_references",
        "invoice_references",
        "customer_disputes",
        "deduction_references",
        "cash_application_references",
    }

    assert {model.__tablename__ for model in O2C_MODELS} == expected_tables
    assert all(model.__table__.schema == "o2c" for model in O2C_MODELS)


def test_each_reference_has_tenant_identity_and_external_object_link():
    for model in O2C_MODELS:
        table = model.__table__

        assert {"id", "organization_id", "business_object_reference_id"} <= set(
            table.columns.keys()
        )
        assert ("organization_id", "id") in _unique_sets(model)
        assert (
            "organization_id",
            "business_object_reference_id",
        ) in _unique_sets(model)

        object_fk = next(
            fk for fk in _foreign_keys(model) if fk.name.endswith("_object")
        )

        assert [element.parent.name for element in object_fk.elements] == [
            "organization_id",
            "business_object_reference_id",
        ]
        assert [element.target_fullname for element in object_fk.elements] == [
            "platform.business_object_references.organization_id",
            "platform.business_object_references.id",
        ]
        assert object_fk.ondelete == "RESTRICT"


def test_sales_order_references_customer_with_tenant_aware_fk():
    foreign_keys = _foreign_keys(SalesOrderReference)
    customer_fk = next(
        fk for fk in foreign_keys if fk.name == "fk_sales_order_references_customer"
    )

    assert [element.parent.name for element in customer_fk.elements] == [
        "organization_id",
        "customer_reference_id",
    ]
    assert [element.target_fullname for element in customer_fk.elements] == [
        "o2c.customer_references.organization_id",
        "o2c.customer_references.id",
    ]
    assert customer_fk.ondelete == "RESTRICT"


def test_sales_order_line_has_tenant_aware_order_fk_and_line_uniqueness():
    foreign_keys = _foreign_keys(SalesOrderLineReference)
    order_fk = next(
        fk for fk in foreign_keys if fk.name == "fk_sales_order_line_references_order"
    )

    assert [element.parent.name for element in order_fk.elements] == [
        "organization_id",
        "sales_order_reference_id",
    ]
    assert [element.target_fullname for element in order_fk.elements] == [
        "o2c.sales_order_references.organization_id",
        "o2c.sales_order_references.id",
    ]
    assert order_fk.ondelete == "RESTRICT"

    assert (
        "organization_id",
        "sales_order_reference_id",
        "line_number",
    ) in _unique_sets(SalesOrderLineReference)


def test_invoice_has_tenant_aware_customer_and_optional_order_links():
    table = InvoiceReference.__table__
    assert table.c.sales_order_reference_id.nullable is True
    assert table.c.customer_reference_id.nullable is False

    foreign_keys = _foreign_keys(InvoiceReference)
    assert {fk.name for fk in foreign_keys} >= {
        "fk_invoice_references_object",
        "fk_invoice_references_customer",
        "fk_invoice_references_order",
    }
    assert all(fk.ondelete == "RESTRICT" for fk in foreign_keys)


def test_financial_and_quantity_fields_use_fixed_precision_numeric_types():
    assert CustomerReference.__table__.c.credit_limit.type.precision == 18
    assert CustomerReference.__table__.c.credit_limit.type.scale == 4

    assert SalesOrderReference.__table__.c.total_amount.type.precision == 18
    assert SalesOrderReference.__table__.c.total_amount.type.scale == 4

    line_columns = SalesOrderLineReference.__table__.c
    assert line_columns.ordered_quantity.type.precision == 18
    assert line_columns.ordered_quantity.type.scale == 6
    assert line_columns.unit_price.type.precision == 18
    assert line_columns.unit_price.type.scale == 4
    assert line_columns.line_amount.type.precision == 18
    assert line_columns.line_amount.type.scale == 4

    invoice_columns = InvoiceReference.__table__.c
    for name in ("invoice_amount", "balance_due"):
        assert invoice_columns[name].type.precision == 18
        assert invoice_columns[name].type.scale == 4

    for model, amount_fields in (
        (CustomerDispute, ("disputed_amount",)),
        (DeductionReference, ("deduction_amount",)),
        (CashApplicationReference, ("received_amount", "unapplied_amount")),
    ):
        for name in amount_fields:
            column_type = model.__table__.c[name].type
            assert column_type.precision == 18
            assert column_type.scale == 4


def test_source_snapshots_are_optional_jsonb_not_primary_business_fields():
    for model in O2C_MODELS:
        columns = model.__table__.columns
        assert "source_snapshot" in columns
        assert columns.source_snapshot.nullable is True

    assert CustomerReference.__table__.c.customer_code.type.length == 100
    assert SalesOrderReference.__table__.c.order_number.type.length == 100
    assert SalesOrderLineReference.__table__.c.item_code.type.length == 100
    assert ShipmentReference.__table__.c.tracking_number.type.length == 150
    assert InvoiceReference.__table__.c.invoice_number.type.length == 100
    assert CustomerDispute.__table__.c.dispute_number.type.length == 100
    assert DeductionReference.__table__.c.deduction_number.type.length == 100
    assert CashApplicationReference.__table__.c.receipt_number.type.length == 100


def test_o2c_models_define_structural_check_constraints():
    expected = {
        CustomerReference: {"credit_limit"},
        SalesOrderReference: {"total_amount"},
        SalesOrderLineReference: {
            "line_number",
            "ordered_quantity",
            "unit_price",
            "line_amount",
        },
        ShipmentReference: {"delivered_at", "shipped_at"},
        InvoiceReference: {
            "invoice_amount",
            "balance_due",
            "due_date",
            "invoice_date",
        },
        CustomerDispute: {"disputed_amount", "resolution_date", "dispute_date"},
        DeductionReference: {"deduction_amount"},
        CashApplicationReference: {"unapplied_amount", "received_amount"},
    }

    for model, fragments in expected.items():
        combined = " ".join(_check_constraints(model))
        for fragment in fragments:
            assert fragment in combined


def test_customer_dispute_references_one_invoice_with_tenant_aware_fk():
    table = CustomerDispute.__table__
    assert table.c.invoice_reference_id.nullable is False

    invoice_fk = next(
        fk
        for fk in _foreign_keys(CustomerDispute)
        if fk.name == "fk_customer_disputes_invoice"
    )

    assert [element.parent.name for element in invoice_fk.elements] == [
        "organization_id",
        "invoice_reference_id",
    ]
    assert [element.target_fullname for element in invoice_fk.elements] == [
        "o2c.invoice_references.organization_id",
        "o2c.invoice_references.id",
    ]
    assert invoice_fk.ondelete == "RESTRICT"


def test_deduction_references_one_invoice_with_tenant_aware_fk():
    table = DeductionReference.__table__
    assert table.c.invoice_reference_id.nullable is False

    invoice_fk = next(
        fk
        for fk in _foreign_keys(DeductionReference)
        if fk.name == "fk_deduction_references_invoice"
    )

    assert [element.parent.name for element in invoice_fk.elements] == [
        "organization_id",
        "invoice_reference_id",
    ]
    assert [element.target_fullname for element in invoice_fk.elements] == [
        "o2c.invoice_references.organization_id",
        "o2c.invoice_references.id",
    ]
    assert invoice_fk.ondelete == "RESTRICT"


def test_cash_application_references_customer_not_invoice():
    table = CashApplicationReference.__table__

    assert table.c.customer_reference_id.nullable is False
    assert "invoice_reference_id" not in table.columns

    customer_fk = next(
        fk
        for fk in _foreign_keys(CashApplicationReference)
        if fk.name == "fk_cash_application_references_customer"
    )

    assert [element.parent.name for element in customer_fk.elements] == [
        "organization_id",
        "customer_reference_id",
    ]
    assert [element.target_fullname for element in customer_fk.elements] == [
        "o2c.customer_references.organization_id",
        "o2c.customer_references.id",
    ]
    assert customer_fk.ondelete == "RESTRICT"


def test_cash_application_has_unapplied_amount_integrity_constraints():
    checks = " ".join(_check_constraints(CashApplicationReference))

    assert "unapplied_amount >= 0" in checks
    assert "unapplied_amount <= received_amount" in checks


def test_new_o2c_models_have_required_typed_business_fields():
    dispute_columns = CustomerDispute.__table__.columns
    assert dispute_columns.dispute_date.nullable is False
    assert dispute_columns.currency_code.nullable is False
    assert dispute_columns.reason_code.nullable is False
    assert dispute_columns.disputed_amount.nullable is False

    deduction_columns = DeductionReference.__table__.columns
    assert deduction_columns.deduction_date.nullable is False
    assert deduction_columns.currency_code.nullable is False
    assert deduction_columns.reason_code.nullable is False
    assert deduction_columns.deduction_amount.nullable is False

    cash_columns = CashApplicationReference.__table__.columns
    assert cash_columns.receipt_date.nullable is False
    assert cash_columns.currency_code.nullable is False
    assert cash_columns.received_amount.nullable is False
    assert cash_columns.unapplied_amount.nullable is False
