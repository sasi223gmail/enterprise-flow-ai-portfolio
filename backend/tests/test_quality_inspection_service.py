"""Unit tests for deterministic quality inspection service logic."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from enterprise_flow_ai_api.services.mqt.quality_inspection_service import (
    MeasurementInput,
    QualityInspectionError,
    _effective_requirements,
    _evaluate_measurement,
    _normalize_requirements,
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
