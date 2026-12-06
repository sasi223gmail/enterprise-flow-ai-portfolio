"""Unit tests for deterministic quality inspection service logic."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from enterprise_flow_ai_api.models.mqt import (
    InspectionMeasurement,
    QualityInspection,
)
from enterprise_flow_ai_api.models.platform.business_object_reference import (
    BusinessObjectReference,
)
from enterprise_flow_ai_api.services.mqt import (\n    quality_inspection_service as quality_inspection_service_module,\n)
from enterprise_flow_ai_api.services.mqt.quality_inspection_service import (
    MeasurementInput,
    QualityInspectionDetail,
    QualityInspectionError,
    QualityInspectionNotFoundError,
    QualitySampleInvestigation,
    _effective_requirements,
    _evaluate_measurement,
    _normalize_requirements,
    get_quality_inspection,
    get_quality_sample_investigation,
    start_quality_inspection,
)


def requirement(
    code: str = "PH",
    *,
    scope: str = "INTERNAL",
    criteria: dict | None = None,
    required: bool = True,
    uom: str | None = None,
) -> dict:
    return {
        "measurement_code": code,
        "measurement_name": f"Test {code}",
        "requirement_scope_code": scope,
        "acceptance_criteria": criteria
        or {
            "type": "NUMERIC_RANGE",
            "minimum": "6.0",
            "maximum": "8.0",
        },
        "required": required,
        "unit_of_measure_code": uom,
    }


def snapshot(*items: dict) -> dict:
    return {"requirements": list(items)}


def measurement(
    *,
    code: str = "PH",
    numeric: Decimal | None = None,
    text: str | None = None,
    tester_passed: bool | None = None,
    uom: str | None = None,
) -> MeasurementInput:
    return MeasurementInput(
        measurement_code=code,
        measured_by_membership_id=uuid.uuid4(),
        measured_at=datetime.now(UTC),
        numeric_value=numeric,
        text_value=text,
        tester_passed=tester_passed,
        unit_of_measure_code=uom,
    )


def test_normalize_internal_requirements():
    result = _normalize_requirements(
        snapshot(requirement()),
        require_internal=True,
    )

    assert len(result) == 1
    assert result[0]["measurement_code"] == "PH"
    assert result[0]["required"] is True


def test_internal_snapshot_rejects_customer_scope():
    with pytest.raises(QualityInspectionError, match="INTERNAL scope"):
        _normalize_requirements(
            snapshot(requirement(scope="CUSTOMER")),
            require_internal=True,
        )


def test_customer_snapshot_rejects_internal_scope():
    with pytest.raises(QualityInspectionError, match="CUSTOMER scope"):
        _normalize_requirements(
            snapshot(requirement(scope="INTERNAL")),
            require_internal=False,
        )


def test_internal_snapshot_requires_at_least_one_required_internal_test():
    with pytest.raises(
        QualityInspectionError,
        match="at least one required internal test",
    ):
        _normalize_requirements(
            snapshot(requirement(required=False)),
            require_internal=True,
        )


def test_duplicate_measurement_codes_are_rejected():
    with pytest.raises(QualityInspectionError, match="Duplicate"):
        _normalize_requirements(
            snapshot(requirement(), requirement()),
            require_internal=True,
        )


def test_customer_numeric_limits_intersect_internal_limits():
    internal = requirement(
        criteria={
            "type": "NUMERIC_RANGE",
            "minimum": "0",
            "maximum": "10",
            "inclusive": True,
        }
    )
    customer = requirement(
        scope="CUSTOMER",
        criteria={
            "type": "NUMERIC_RANGE",
            "minimum": "2",
            "maximum": "8",
            "inclusive": False,
        },
    )

    result = _effective_requirements(
        snapshot(internal),
        snapshot(customer),
    )

    criteria = result[0]["acceptance_criteria"]
    assert criteria["minimum"] == "2"
    assert criteria["maximum"] == "8"
    assert criteria["minimum_inclusive"] is False
    assert criteria["maximum_inclusive"] is False
    assert result[0]["effective_requirement_sources"] == [
        "INTERNAL",
        "CUSTOMER",
    ]


def test_conflicting_numeric_ranges_are_rejected():
    internal = requirement(
        criteria={
            "type": "NUMERIC_RANGE",
            "minimum": "0",
            "maximum": "2",
        }
    )
    customer = requirement(
        scope="CUSTOMER",
        criteria={
            "type": "NUMERIC_RANGE",
            "minimum": "3",
            "maximum": "5",
        },
    )

    with pytest.raises(QualityInspectionError, match="do not overlap"):
        _effective_requirements(
            snapshot(internal),
            snapshot(customer),
        )


def test_customer_text_values_intersect_internal_values():
    internal = requirement(
        code="COLOR",
        criteria={
            "type": "ALLOWED_TEXT_VALUES",
            "allowed_values": ["WHITE", "CREAM", "IVORY"],
        },
    )
    customer = requirement(
        code="COLOR",
        scope="CUSTOMER",
        criteria={
            "type": "ALLOWED_TEXT_VALUES",
            "allowed_values": ["CREAM", "IVORY"],
        },
    )

    result = _effective_requirements(
        snapshot(internal),
        snapshot(customer),
    )

    assert result[0]["acceptance_criteria"]["allowed_values"] == [
        "CREAM",
        "IVORY",
    ]


def test_disjoint_customer_text_values_are_rejected():
    internal = requirement(
        code="COLOR",
        criteria={
            "type": "ALLOWED_TEXT_VALUES",
            "allowed_values": ["WHITE"],
        },
    )
    customer = requirement(
        code="COLOR",
        scope="CUSTOMER",
        criteria={
            "type": "ALLOWED_TEXT_VALUES",
            "allowed_values": ["BLACK"],
        },
    )

    with pytest.raises(QualityInspectionError, match="no overlap"):
        _effective_requirements(
            snapshot(internal),
            snapshot(customer),
        )


def test_customer_only_requirement_is_preserved():
    internal = requirement()
    customer_only = requirement(
        code="ODOR",
        scope="CUSTOMER",
        criteria={"type": "PASS_FAIL"},
    )

    result = _effective_requirements(
        snapshot(internal),
        snapshot(customer_only),
    )

    assert [item["measurement_code"] for item in result] == [
        "PH",
        "ODOR",
    ]
    assert result[1]["effective_requirement_sources"] == ["CUSTOMER"]


def test_customer_requirement_can_make_existing_test_required():
    mandatory_internal = requirement(
        code="COLOR",
        required=True,
    )
    optional_internal = requirement(
        code="VISCOSITY",
        required=False,
    )
    customer = requirement(
        code="VISCOSITY",
        scope="CUSTOMER",
        required=True,
    )

    result = _effective_requirements(
        snapshot(mandatory_internal, optional_internal),
        snapshot(customer),
    )

    requirements_by_code = {item["measurement_code"]: item for item in result}

    assert requirements_by_code["COLOR"]["required"] is True
    assert requirements_by_code["VISCOSITY"]["required"] is True


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (Decimal("6.0"), "PASS"),
        (Decimal("7.0"), "PASS"),
        (Decimal("8.0"), "PASS"),
        (Decimal("5.999"), "FAIL"),
        (Decimal("8.001"), "FAIL"),
    ],
)
def test_numeric_measurement_evaluation(value, expected):
    req = requirement()
    result = _evaluate_measurement(
        req,
        measurement(numeric=value),
    )

    assert result[0] == expected
    assert result[1] == value


def test_numeric_measurement_honors_exclusive_boundaries():
    req = requirement(
        criteria={
            "type": "NUMERIC_RANGE",
            "minimum": "2",
            "maximum": "8",
            "minimum_inclusive": False,
            "maximum_inclusive": False,
        }
    )

    assert (
        _evaluate_measurement(
            req,
            measurement(numeric=Decimal(2)),
        )[0]
        == "FAIL"
    )

    assert (
        _evaluate_measurement(
            req,
            measurement(numeric=Decimal(8)),
        )[0]
        == "FAIL"
    )

    assert (
        _evaluate_measurement(
            req,
            measurement(numeric=Decimal(5)),
        )[0]
        == "PASS"
    )


@pytest.mark.parametrize(
    "value",
    [
        Decimal("NaN"),
        Decimal("Infinity"),
        Decimal("-Infinity"),
        Decimal(1000000000000),
        Decimal("1.1234567"),
    ],
)
def test_invalid_numeric_measurements_are_rejected(value):
    with pytest.raises(QualityInspectionError):
        _evaluate_measurement(
            requirement(),
            measurement(numeric=value),
        )


def test_numeric_measurement_requires_expected_unit():
    req = requirement(uom="LB")

    with pytest.raises(QualityInspectionError, match="requires unit"):
        _evaluate_measurement(
            req,
            measurement(numeric=Decimal(7), uom="KG"),
        )


def test_text_measurement_passes_for_allowed_value():
    req = requirement(
        code="COLOR",
        criteria={
            "type": "ALLOWED_TEXT_VALUES",
            "allowed_values": ["WHITE", "CREAM"],
        },
    )

    result = _evaluate_measurement(
        req,
        measurement(code="COLOR", text="CREAM"),
    )

    assert result == ("PASS", None, "CREAM", None)


def test_text_measurement_fails_for_unlisted_value():
    req = requirement(
        code="COLOR",
        criteria={
            "type": "ALLOWED_TEXT_VALUES",
            "allowed_values": ["WHITE", "CREAM"],
        },
    )

    result = _evaluate_measurement(
        req,
        measurement(code="COLOR", text="YELLOW"),
    )

    assert result == ("FAIL", None, "YELLOW", None)


def test_pass_fail_uses_explicit_tester_result():
    req = requirement(
        code="VISUAL",
        criteria={"type": "PASS_FAIL"},
    )

    passed = _evaluate_measurement(
        req,
        measurement(code="VISUAL", tester_passed=True),
    )
    failed = _evaluate_measurement(
        req,
        measurement(code="VISUAL", tester_passed=False),
    )

    assert passed[0] == "PASS"
    assert failed[0] == "FAIL"


def test_pass_fail_requires_explicit_boolean_tester_result():
    req = requirement(
        code="VISUAL",
        criteria={"type": "PASS_FAIL"},
    )

    with pytest.raises(QualityInspectionError, match="explicitly record"):
        _evaluate_measurement(
            req,
            measurement(code="VISUAL"),
        )


def test_pass_fail_rejects_numeric_or_text_values():
    req = requirement(
        code="VISUAL",
        criteria={"type": "PASS_FAIL"},
    )

    with pytest.raises(QualityInspectionError, match="not a numeric"):
        _evaluate_measurement(
            req,
            measurement(
                code="VISUAL",
                tester_passed=False,
                text="PASS",
            ),
        )


def test_effective_requirements_do_not_mutate_source_snapshots():
    original = requirement()
    original_snapshot = snapshot(original)

    _effective_requirements(original_snapshot, None)

    assert "effective_requirement_sources" not in original
    assert "effective_requirement_sources" not in (original_snapshot["requirements"][0])


def test_get_quality_inspection_returns_detail_and_measurements():
    organization_id = uuid.uuid4()
    inspection_id = uuid.uuid4()

    inspection = SimpleNamespace(
        id=inspection_id,
        organization_id=organization_id,
    )
    first_measurement = SimpleNamespace(measurement_sequence=1)
    second_measurement = SimpleNamespace(measurement_sequence=2)

    db = Mock()
    db.scalar.return_value = inspection
    db.scalars.return_value.all.return_value = [
        first_measurement,
        second_measurement,
    ]

    result = get_quality_inspection(
        db,
        organization_id=organization_id,
        quality_inspection_id=inspection_id,
    )

    assert isinstance(result, QualityInspectionDetail)
    assert result.inspection is inspection
    assert result.measurements == (
        first_measurement,
        second_measurement,
    )


def test_get_quality_inspection_orders_measurements_by_sequence():
    organization_id = uuid.uuid4()
    inspection_id = uuid.uuid4()

    inspection = SimpleNamespace(
        id=inspection_id,
        organization_id=organization_id,
    )

    db = Mock()
    db.scalar.return_value = inspection
    db.scalars.return_value.all.return_value = []

    get_quality_inspection(
        db,
        organization_id=organization_id,
        quality_inspection_id=inspection_id,
    )

    measurement_query = db.scalars.call_args.args[0]
    order_by_clause = measurement_query._order_by_clauses

    assert len(order_by_clause) == 1
    assert (
        order_by_clause[0].element
        if hasattr(order_by_clause[0], "element")
        else order_by_clause[0]
    ) == InspectionMeasurement.measurement_sequence


def test_get_quality_inspection_raises_not_found_when_missing():
    db = Mock()
    db.scalar.return_value = None

    with pytest.raises(QualityInspectionNotFoundError):
        get_quality_inspection(
            db,
            organization_id=uuid.uuid4(),
            quality_inspection_id=uuid.uuid4(),
        )

    db.scalars.assert_not_called()


def test_get_quality_inspection_hides_foreign_tenant_inspection():
    organization_id = uuid.uuid4()
    inspection_id = uuid.uuid4()

    # Simulate an inspection that is not visible to this organization.
    db = Mock()
    db.scalar.return_value = None

    with pytest.raises(QualityInspectionNotFoundError):
        get_quality_inspection(
            db,
            organization_id=organization_id,
            quality_inspection_id=inspection_id,
        )

    inspection_query = db.scalar.call_args.args[0]

    # The inspection lookup must filter by both ID and organization.
    assert len(inspection_query._where_criteria) == 2
    assert "organization_id" in str(inspection_query)
    assert "id" in str(inspection_query)

    # No measurement query should run for an inaccessible inspection.
    db.scalars.assert_not_called()


def test_get_quality_inspection_scopes_measurements_to_tenant_and_inspection():
    organization_id = uuid.uuid4()
    inspection_id = uuid.uuid4()

    inspection = SimpleNamespace(
        id=inspection_id,
        organization_id=organization_id,
    )

    db = Mock()
    db.scalar.return_value = inspection
    db.scalars.return_value.all.return_value = []

    get_quality_inspection(
        db,
        organization_id=organization_id,
        quality_inspection_id=inspection_id,
    )

    measurement_query = db.scalars.call_args.args[0]

    assert "organization_id" in str(measurement_query)
    assert "quality_inspection_id" in str(measurement_query)
    assert len(measurement_query._where_criteria) == 2


def test_get_quality_inspection_performs_no_writes_or_commits():
    organization_id = uuid.uuid4()
    inspection_id = uuid.uuid4()

    inspection = SimpleNamespace(
        id=inspection_id,
        organization_id=organization_id,
    )

    db = Mock()
    db.scalar.return_value = inspection
    db.scalars.return_value.all.return_value = []

    get_quality_inspection(
        db,
        organization_id=organization_id,
        quality_inspection_id=inspection_id,
    )

    db.add.assert_not_called()
    db.add_all.assert_not_called()
    db.flush.assert_not_called()
    db.commit.assert_not_called()
    db.delete.assert_not_called()
    db.execute.assert_not_called()


@pytest.mark.parametrize(
    ("last_sequence", "expected_sequence", "expected_sample_number"),
    [
        (0, 1, "SMP-BAT-2026-000125-001"),
        (1, 2, "SMP-BAT-2026-000125-002"),
        (999, 1000, "SMP-BAT-2026-000125-1000"),
    ],
)
def test_start_quality_inspection_generates_sample_number(
    last_sequence: int,
    expected_sequence: int,
    expected_sample_number: str,
) -> None:
    organization_id = uuid.uuid4()
    batch_id = uuid.uuid4()
    plan_id = uuid.uuid4()
    membership_id = uuid.uuid4()
    product_id = uuid.uuid4()

    membership = SimpleNamespace(id=membership_id)

    batch = SimpleNamespace(
        id=batch_id,
        batch_number="BAT-2026-000125",
        product_reference_id=product_id,
        status="PRODUCTION_RELEASED",
    )

    plan = SimpleNamespace(
        id=plan_id,
        product_reference_id=product_id,
        status="ACTIVE",
        effective_from=None,
        effective_to=None,
        plan_snapshot=snapshot(requirement()),
    )

    db = Mock()
    db.scalar.side_effect = [
        membership,  # Active membership
        batch,  # Locked production batch
        None,  # No active quality hold
        plan,  # Inspection plan
        None,  # No inspection in progress
        last_sequence,  # Previous sample sequence
    ]

    added_objects = []
    db.add.side_effect = added_objects.append

    result = start_quality_inspection(
        db,
        organization_id=organization_id,
        production_batch_reference_id=batch_id,
        inspection_plan_reference_id=plan_id,
        sampled_by_membership_id=membership_id,
    )

    assert result.sample_sequence == expected_sequence
    assert result.sample_number == expected_sample_number
    assert result.status == "IN_PROGRESS"

    reference = next(
        item for item in added_objects if isinstance(item, BusinessObjectReference)
    )

    inspection = next(
        item for item in added_objects if isinstance(item, QualityInspection)
    )

    assert reference.external_record_id == expected_sample_number
    assert reference.object_type_code == "QUALITY_INSPECTION"
    assert reference.source_system_code == "ENTERPRISE_FLOW_AI"

    assert inspection.sample_sequence == expected_sequence
    assert inspection.business_object_reference_id == reference.id


def test_sample_investigation_returns_complete_evidence_chain():
    organization_id = uuid.uuid4()
    sample_number = "SMP-BAT-2026-000125-001"

    reference = SimpleNamespace(id=uuid.uuid4())
    batch_id = uuid.uuid4()
    product_id = uuid.uuid4()
    facility_id = uuid.uuid4()
    plan_id = uuid.uuid4()

    inspection = SimpleNamespace(
        id=uuid.uuid4(),
        production_batch_reference_id=batch_id,
        inspection_plan_reference_id=plan_id,
        inspection_plan_snapshot={"requirements": [{"measurement_code": "PH"}]},
        customer_requirement_snapshot={"requirements": [{"measurement_code": "COLOR"}]},
    )

    batch = SimpleNamespace(
        id=batch_id,
        product_reference_id=product_id,
        facility_id=facility_id,
    )
    product = SimpleNamespace(id=product_id)
    facility = SimpleNamespace(id=facility_id)
    plan = SimpleNamespace(id=plan_id)
    measurement_row = SimpleNamespace(measurement_sequence=1)
    nonconformance = SimpleNamespace(id=uuid.uuid4())

    first_disposition = SimpleNamespace(
        id=uuid.uuid4(),
        approval_request_id=uuid.uuid4(),
    )
    second_disposition = SimpleNamespace(
        id=uuid.uuid4(),
        approval_request_id=uuid.uuid4(),
    )
    quality_hold = SimpleNamespace(id=uuid.uuid4())
    approval_requests = [
        SimpleNamespace(id=first_disposition.approval_request_id),
        SimpleNamespace(id=second_disposition.approval_request_id),
    ]
    approval_assignments = [SimpleNamespace(id=uuid.uuid4())]

    db = Mock()
    db.scalar.side_effect = [
        reference,
        inspection,
        batch,
        product,
        facility,
        plan,
        nonconformance,
        quality_hold,
    ]

    scalar_results = [
        [measurement_row],
        [first_disposition, second_disposition],
        approval_requests,
        approval_assignments,
        [],  # No currently approved, extracted, embedded COA source.
    ]
    db.scalars.side_effect = [
        Mock(all=Mock(return_value=rows)) for rows in scalar_results
    ]

    result = get_quality_sample_investigation(
        db,
        organization_id=organization_id,
        sample_number=sample_number,
    )

    assert isinstance(result, QualitySampleInvestigation)
    assert result.sample_number == sample_number
    assert result.inspection is inspection
    assert result.batch is batch
    assert result.product is product
    assert result.facility is facility
    assert result.inspection_plan is plan
    assert result.measurements == (measurement_row,)
    assert result.nonconformance is nonconformance
    assert result.quality_hold is quality_hold
    assert result.dispositions == (first_disposition, second_disposition)
    assert result.approval_requests == tuple(approval_requests)
    assert result.approval_assignments == tuple(approval_assignments)
    assert result.inspection_plan_snapshot == inspection.inspection_plan_snapshot
    assert (
        result.customer_requirement_snapshot == inspection.customer_requirement_snapshot
    )
    assert any("COA" in gap for gap in result.evidence_gaps)


def test_sample_investigation_does_not_report_coa_gap_when_approved_source_exists(
    monkeypatch,
):
    approved_chunk_set_id = uuid.uuid4()
    monkeypatch.setattr(
        quality_inspection_service_module,
        "_approved_coa_chunk_sets",
        lambda *args, **kwargs: (approved_chunk_set_id,),
    )

    organization_id = uuid.uuid4()
    sample_number = "SMP-BAT-2026-000125-001"
    reference = SimpleNamespace(id=uuid.uuid4())
    batch_id = uuid.uuid4()
    product_id = uuid.uuid4()
    facility_id = uuid.uuid4()
    plan_id = uuid.uuid4()
    inspection = SimpleNamespace(
        id=uuid.uuid4(),
        production_batch_reference_id=batch_id,
        inspection_plan_reference_id=plan_id,
        inspection_plan_snapshot={"requirements": [{"measurement_code": "PH"}]},
        customer_requirement_snapshot=None,
    )
    batch = SimpleNamespace(
        id=batch_id,
        product_reference_id=product_id,
        facility_id=facility_id,
    )

    db = Mock()
    db.scalar.side_effect = [
        reference,
        inspection,
        batch,
        SimpleNamespace(id=product_id),
        SimpleNamespace(id=facility_id),
        SimpleNamespace(id=plan_id),
        None,
    ]
    db.scalars.return_value.all.return_value = []

    result = get_quality_sample_investigation(
        db,
        organization_id=organization_id,
        sample_number=sample_number,
    )

    assert result.evidence_gaps == ()


def test_sample_investigation_returns_not_found_for_unknown_sample():
    db = Mock()
    db.scalar.return_value = None

    with pytest.raises(QualityInspectionNotFoundError):
        get_quality_sample_investigation(
            db,
            organization_id=uuid.uuid4(),
            sample_number="SMP-UNKNOWN-001",
        )

    db.scalars.assert_not_called()


def test_sample_investigation_scopes_sample_reference_to_organization():
    organization_id = uuid.uuid4()
    db = Mock()
    db.scalar.return_value = None

    with pytest.raises(QualityInspectionNotFoundError):
        get_quality_sample_investigation(
            db,
            organization_id=organization_id,
            sample_number="SMP-BAT-2026-000125-001",
        )

    query = db.scalar.call_args.args[0]
    query_text = str(query)

    assert "organization_id" in query_text
    assert "source_system_code" in query_text
    assert "object_type_code" in query_text
    assert "external_record_id" in query_text


def test_sample_investigation_without_nonconformance_has_no_hold_or_dispositions():
    organization_id = uuid.uuid4()
    reference = SimpleNamespace(id=uuid.uuid4())

    batch_id = uuid.uuid4()
    product_id = uuid.uuid4()
    facility_id = uuid.uuid4()
    plan_id = uuid.uuid4()

    inspection = SimpleNamespace(
        id=uuid.uuid4(),
        production_batch_reference_id=batch_id,
        inspection_plan_reference_id=plan_id,
        inspection_plan_snapshot={"requirements": [{"measurement_code": "PH"}]},
        customer_requirement_snapshot={"requirements": [{"measurement_code": "COLOR"}]},
    )

    batch = SimpleNamespace(
        id=batch_id,
        product_reference_id=product_id,
        facility_id=facility_id,
    )
    product = SimpleNamespace(id=product_id)
    facility = SimpleNamespace(id=facility_id)
    plan = SimpleNamespace(id=plan_id)

    db = Mock()
    db.scalar.side_effect = [
        reference,
        inspection,
        batch,
        product,
        facility,
        plan,
        None,
    ]
    db.scalars.return_value.all.return_value = []

    result = get_quality_sample_investigation(
        db,
        organization_id=organization_id,
        sample_number="SMP-BAT-2026-000125-001",
    )

    assert result.nonconformance is None
    assert result.quality_hold is None
    assert result.dispositions == ()
    assert result.approval_requests == ()
    assert result.approval_assignments == ()
    assert result.measurements == ()
    assert db.scalar.call_count == 7
    assert db.scalars.call_count == 2


def test_sample_investigation_performs_no_writes_or_commits():
    organization_id = uuid.uuid4()
    db = Mock()
    db.scalar.return_value = None

    with pytest.raises(QualityInspectionNotFoundError):
        get_quality_sample_investigation(
            db,
            organization_id=organization_id,
            sample_number="SMP-UNKNOWN-001",
        )

    db.add.assert_not_called()
    db.add_all.assert_not_called()
    db.flush.assert_not_called()
    db.commit.assert_not_called()
    db.delete.assert_not_called()
    db.execute.assert_not_called()
