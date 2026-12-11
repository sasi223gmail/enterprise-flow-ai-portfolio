import pytest

from enterprise_flow_ai_api.services.mqt.quality_business_impact import (
    QualityBusinessImpactInputError,
    build_illustrative_capacity_value,
    build_quality_business_impact_report,
)


def _run():
    return {
        "run_id": "northstar-impact-001",
        "workflow_version": "mqt-investigation-v1",
        "commit_sha": "abc123",
        "run_at": "2026-12-08T14:00:00Z",
        "data_class": "SYNTHETIC",
        "investigations": [
            {
                "investigation_id": "INV-001",
                "manual_baseline_minutes": 90,
                "assisted_preparation_minutes": 30,
                "evidence_required_count": 5,
                "evidence_available_count": 4,
                "human_escalated": False,
                "user_accepted": True,
                "ai_cost_usd": 0.08,
                "staff_labor_cost_usd": 12.50,
                "cost_measurement_class": "ESTIMATED",
            },
            {
                "investigation_id": "INV-002",
                "manual_baseline_minutes": 60,
                "assisted_preparation_minutes": 75,
                "evidence_required_count": 3,
                "evidence_available_count": 3,
                "human_escalated": True,
                "user_accepted": False,
                "ai_cost_usd": 0.12,
                "staff_labor_cost_usd": 31.25,
                "cost_measurement_class": "ESTIMATED",
            },
            {
                "investigation_id": "INV-003",
                "manual_baseline_minutes": None,
                "assisted_preparation_minutes": None,
                "evidence_required_count": 0,
                "evidence_available_count": 0,
                "human_escalated": None,
                "user_accepted": None,
                "ai_cost_usd": None,
                "staff_labor_cost_usd": None,
                "cost_measurement_class": None,
            },
        ],
    }


def test_aggregates_preparation_time_evidence_escalation_acceptance_and_cost():
    report = build_quality_business_impact_report(_run())

    assert report.investigation_count == 3
    assert report.timed_investigation_count == 2
    assert report.total_manual_baseline_minutes == 150
    assert report.total_assisted_preparation_minutes == 105
    assert report.total_time_saved_minutes == 45
    assert report.average_time_saved_minutes == 22.5
    assert report.time_saved_rate == pytest.approx(0.30)
    assert report.evidence_required_items == 8
    assert report.evidence_available_items == 7
    assert report.evidence_completeness == pytest.approx(7 / 8)
    assert report.escalation_observations == 2
    assert report.escalated_investigations == 1
    assert report.escalation_rate == 0.5
    assert report.acceptance_observations == 2
    assert report.accepted_investigations == 1
    assert report.user_acceptance_rate == 0.5
    assert report.ai_cost_observations == 2
    assert report.average_ai_cost_usd == pytest.approx(0.10)
    assert report.staff_cost_observations == 2
    assert report.average_staff_labor_cost_usd == pytest.approx(21.875)
    assert report.complete_cost_observations == 2
    assert report.average_total_cost_per_investigation_usd == pytest.approx(21.975)
    assert report.cost_measurement_classes == ("ESTIMATED",)


def test_report_is_explicitly_operational_and_not_customer_roi():
    payload = build_quality_business_impact_report(_run()).as_dict()

    assert payload["measurement_class"] == "SYNTHETIC_OPERATIONAL_SAMPLE"
    assert any("not customer-validated outcomes" in item for item in payload["limitations"])
    assert "customer ROI" in payload["limitations"][-1]


def test_negative_time_saved_is_preserved_not_clamped():
    payload = _run()
    payload["investigations"] = [payload["investigations"][1]]

    report = build_quality_business_impact_report(payload)

    assert report.total_time_saved_minutes == -15
    assert report.time_saved_rate == pytest.approx(-0.25)


def test_unobserved_rates_and_costs_are_null():
    payload = _run()
    payload["investigations"] = [
        {
            "investigation_id": "INV-EMPTY",
            "manual_baseline_minutes": None,
            "assisted_preparation_minutes": None,
            "evidence_required_count": 0,
            "evidence_available_count": 0,
            "human_escalated": None,
            "user_accepted": None,
            "ai_cost_usd": None,
            "staff_labor_cost_usd": None,
            "cost_measurement_class": None,
        }
    ]

    report = build_quality_business_impact_report(payload)

    assert report.average_time_saved_minutes is None
    assert report.time_saved_rate is None
    assert report.evidence_completeness is None
    assert report.escalation_rate is None
    assert report.user_acceptance_rate is None
    assert report.average_ai_cost_usd is None
    assert report.average_staff_labor_cost_usd is None
    assert report.average_total_cost_per_investigation_usd is None


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("manual_baseline_minutes", -1, "manual_baseline_minutes"),
        ("assisted_preparation_minutes", -1, "assisted_preparation_minutes"),
        ("evidence_required_count", -1, "evidence_required_count"),
        ("evidence_available_count", 6, "cannot exceed"),
        ("human_escalated", "yes", "human_escalated"),
        ("user_accepted", 1, "user_accepted"),
        ("ai_cost_usd", -0.1, "ai_cost_usd"),
        ("cost_measurement_class", "UNKNOWN", "cost_measurement_class"),
    ],
)
def test_rejects_invalid_operational_measurements(field, value, message):
    payload = _run()
    payload["investigations"][0][field] = value

    with pytest.raises(QualityBusinessImpactInputError, match=message):
        build_quality_business_impact_report(payload)


def test_requires_preparation_duration_pair():
    payload = _run()
    payload["investigations"][0]["assisted_preparation_minutes"] = None

    with pytest.raises(QualityBusinessImpactInputError, match="both preparation durations"):
        build_quality_business_impact_report(payload)


def test_illustrative_capacity_value_is_separate_and_labelled_as_assumption():
    result = build_illustrative_capacity_value(
        manual_baseline_minutes=90,
        assisted_preparation_minutes=30,
        investigations_per_month=100,
        loaded_labor_rate_usd_per_hour=50,
    )

    assert result["measurement_class"] == "ILLUSTRATIVE_ASSUMPTION"
    assert result["time_difference_minutes_per_investigation"] == 60
    assert result["illustrative_monthly_capacity_value_usd"] == 5000
    assert result["illustrative_annual_capacity_value_usd"] == 60000
    assert any("customer ROI" in item for item in result["limitations"])


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        (
            {
                "manual_baseline_minutes": 0,
                "assisted_preparation_minutes": 30,
                "investigations_per_month": 100,
                "loaded_labor_rate_usd_per_hour": 50,
            },
            "manual_baseline_minutes",
        ),
        (
            {
                "manual_baseline_minutes": 90,
                "assisted_preparation_minutes": 30,
                "investigations_per_month": -1,
                "loaded_labor_rate_usd_per_hour": 50,
            },
            "investigations_per_month",
        ),
    ],
)
def test_rejects_invalid_illustrative_assumptions(kwargs, message):
    with pytest.raises(QualityBusinessImpactInputError, match=message):
        build_illustrative_capacity_value(**kwargs)



def test_rejects_mixing_measured_and_estimated_cost_inputs():
    payload = _run()
    payload["investigations"][1]["cost_measurement_class"] = "MEASURED"

    with pytest.raises(QualityBusinessImpactInputError, match="cannot mix"):
        build_quality_business_impact_report(payload)


@pytest.mark.parametrize("field", ["manual_baseline_minutes", "assisted_preparation_minutes", "ai_cost_usd", "staff_labor_cost_usd"])
@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_rejects_non_finite_operational_numeric_values(field, value):
    payload = _run()
    payload["investigations"][0][field] = value

    with pytest.raises(QualityBusinessImpactInputError, match=field):
        build_quality_business_impact_report(payload)


def test_rejects_unknown_data_class_and_labels_unclassified_runs():
    payload = _run()
    payload["data_class"] = "CUSTOMER_CONFIRMED"
    with pytest.raises(QualityBusinessImpactInputError, match="data_class"):
        build_quality_business_impact_report(payload)

    payload = _run()
    payload.pop("data_class")
    report = build_quality_business_impact_report(payload).as_dict()
    assert report["measurement_class"] == "UNCLASSIFIED_OPERATIONAL_SAMPLE"
