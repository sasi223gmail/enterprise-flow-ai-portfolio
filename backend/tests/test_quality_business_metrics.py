import pytest

from enterprise_flow_ai_api.services.mqt.quality_business_metrics import (
    QualityBusinessMetricsInputError,
    build_quality_business_metrics_report,
)


def _run():
    return {
        "run_id": "northstar-quality-eval-001",
        "evaluation_set_version": "mqt-quality-v1",
        "commit_sha": "abc123",
        "run_at": "2026-12-08T14:00:00Z",
        "cases": [
            {
                "case_id": "spec-001",
                "latency_ms": 100,
                "expected_source_ids": ["SPEC-1", "METHOD-1"],
                "retrieved_source_ids": ["SPEC-1", "METHOD-1"],
                "citations": [{"valid": True}, {"valid": True}],
                "passed": True,
                "provider_attempted": True,
                "provider_succeeded": True,
            },
            {
                "case_id": "sample-001",
                "latency_ms": 300,
                "expected_source_ids": ["SAMPLE-1"],
                "retrieved_source_ids": ["SAMPLE-1", "BATCH-1"],
                "citations": [{"valid": True}, {"valid": False}],
                "passed": False,
                "provider_attempted": True,
                "provider_succeeded": False,
            },
            {
                "case_id": "abstain-001",
                "latency_ms": None,
                "expected_source_ids": [],
                "retrieved_source_ids": [],
                "citations": [],
                "passed": True,
                "provider_attempted": False,
                "provider_succeeded": None,
            },
        ],
    }


def test_aggregates_latency_retrieval_coverage_citations_and_pass_rate():
    report = build_quality_business_metrics_report(_run())

    assert report.case_count == 3
    assert report.latency_sample_count == 2
    assert report.latency_median_ms == 200
    assert report.latency_p95_ms == 300
    assert report.retrieval_success_cases == 2
    assert report.retrieval_observation_cases == 2
    assert report.retrieval_success_rate == 1
    assert report.expected_evidence_items == 3
    assert report.retrieved_expected_evidence_items == 3
    assert report.evidence_coverage == 1
    assert report.returned_citations == 4
    assert report.valid_citations == 3
    assert report.citation_validity == 0.75
    assert report.passed_cases == 2
    assert report.evaluation_pass_rate == pytest.approx(2 / 3)
    assert report.provider_attempts == 2
    assert report.provider_failures == 1
    assert report.provider_failure_rate == 0.5


def test_report_labels_results_as_evaluation_run_not_customer_outcomes():
    payload = build_quality_business_metrics_report(_run()).as_dict()

    assert payload["measurement_class"] == "MEASURED_EVALUATION_RUN"
    assert any("not customer outcomes" in item for item in payload["limitations"])


def test_rejects_empty_evaluation_cases():
    payload = _run()
    payload["cases"] = []

    with pytest.raises(QualityBusinessMetricsInputError, match="non-empty"):
        build_quality_business_metrics_report(payload)


def test_rejects_invalid_latency_and_provider_outcome():
    payload = _run()
    payload["cases"][0]["latency_ms"] = -1

    with pytest.raises(QualityBusinessMetricsInputError, match="latency_ms"):
        build_quality_business_metrics_report(payload)

    payload = _run()
    payload["cases"][0]["provider_succeeded"] = "yes"
    with pytest.raises(QualityBusinessMetricsInputError, match="provider_succeeded"):
        build_quality_business_metrics_report(payload)


def test_empty_metric_denominators_are_reported_as_null():
    payload = _run()
    for case in payload["cases"]:
        case["expected_source_ids"] = []
        case["retrieved_source_ids"] = []
        case["citations"] = []
        case["provider_attempted"] = False
        case["provider_succeeded"] = None

    report = build_quality_business_metrics_report(payload)

    assert report.retrieval_success_rate is None
    assert report.evidence_coverage is None
    assert report.citation_validity is None
    assert report.provider_failure_rate is None



def test_retrieval_success_requires_every_expected_source():
    payload = _run()
    payload["cases"][0]["retrieved_source_ids"] = ["SPEC-1"]

    report = build_quality_business_metrics_report(payload)

    assert report.retrieval_success_cases == 1
    assert report.retrieval_success_rate == pytest.approx(1 / 2)
    assert report.evidence_coverage == pytest.approx(2 / 3)


def test_rejects_boolean_latency_and_non_string_source_ids():
    payload = _run()
    payload["cases"][0]["latency_ms"] = True
    with pytest.raises(QualityBusinessMetricsInputError, match="latency_ms"):
        build_quality_business_metrics_report(payload)

    payload = _run()
    payload["cases"][0]["expected_source_ids"] = ["SPEC-1", 7]
    with pytest.raises(QualityBusinessMetricsInputError, match="expected_source_ids"):
        build_quality_business_metrics_report(payload)


def test_rejects_invalid_citation_and_pass_outcomes():
    payload = _run()
    payload["cases"][0]["citations"] = ["not-an-object"]
    with pytest.raises(QualityBusinessMetricsInputError, match="citations"):
        build_quality_business_metrics_report(payload)

    payload = _run()
    payload["cases"][0]["passed"] = "true"
    with pytest.raises(QualityBusinessMetricsInputError, match="passed"):
        build_quality_business_metrics_report(payload)


def test_rejects_provider_success_when_provider_was_not_attempted():
    payload = _run()
    payload["cases"][2]["provider_succeeded"] = True

    with pytest.raises(QualityBusinessMetricsInputError, match="provider_succeeded"):
        build_quality_business_metrics_report(payload)



def test_reports_api_and_browser_latency_as_separate_distributions():
    payload = _run()
    payload["cases"][0]["api_latency_ms"] = 120
    payload["cases"][0]["browser_latency_ms"] = 450
    payload["cases"][1]["api_latency_ms"] = 300
    payload["cases"][1]["browser_latency_ms"] = 800
    payload["cases"][2]["api_latency_ms"] = None
    payload["cases"][2]["browser_latency_ms"] = None

    report = build_quality_business_metrics_report(payload)

    assert report.api_latency_sample_count == 2
    assert report.api_latency_median_ms == 210
    assert report.api_latency_p95_ms == 300
    assert report.browser_latency_sample_count == 2
    assert report.browser_latency_median_ms == 625
    assert report.browser_latency_p95_ms == 800
    output = report.as_dict()["latency"]
    assert output["api_request"]["median_ms"] == 210
    assert output["browser_end_to_end"]["median_ms"] == 625


def test_new_latency_metrics_are_null_when_not_recorded():
    report = build_quality_business_metrics_report(_run())

    assert report.api_latency_sample_count == 0
    assert report.api_latency_median_ms is None
    assert report.api_latency_p95_ms is None
    assert report.browser_latency_sample_count == 0
    assert report.browser_latency_median_ms is None
    assert report.browser_latency_p95_ms is None


def test_rejects_invalid_api_and_browser_latency():
    payload = _run()
    payload["cases"][0]["api_latency_ms"] = True
    with pytest.raises(QualityBusinessMetricsInputError, match="api_latency_ms"):
        build_quality_business_metrics_report(payload)

    payload = _run()
    payload["cases"][0]["browser_latency_ms"] = -1
    with pytest.raises(QualityBusinessMetricsInputError, match="browser_latency_ms"):
        build_quality_business_metrics_report(payload)


def test_report_preserves_suite_class_to_distinguish_mocked_and_live_runs():
    payload = _run()
    payload["suite_class"] = "LIVE_ENTRA_GEMINI_EVALUATION"

    report = build_quality_business_metrics_report(payload).as_dict()

    assert report["suite_class"] == "LIVE_ENTRA_GEMINI_EVALUATION"


@pytest.mark.parametrize("field", ["latency_ms", "api_latency_ms", "browser_latency_ms"])
@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_rejects_non_finite_latency_values(field, value):
    payload = _run()
    payload["cases"][0][field] = value

    with pytest.raises(QualityBusinessMetricsInputError, match=field):
        build_quality_business_metrics_report(payload)


def test_unobserved_retrieval_is_not_reported_as_failure_or_zero_coverage():
    payload = _run()
    for case in payload["cases"]:
        case.pop("retrieved_source_ids", None)
        case["retrieval_observed"] = False

    report = build_quality_business_metrics_report(payload)

    assert report.retrieval_observation_cases == 0
    assert report.retrieval_success_rate is None
    assert report.expected_evidence_items == 0
    assert report.evidence_coverage is None
