"""Pure aggregation for versioned Quality Team Agent evaluation runs.

This module processes sanitized evaluation records. It does not collect runtime
telemetry, access customer data, or persist measurements.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from statistics import median
from typing import Any


class QualityBusinessMetricsInputError(ValueError):
    """The supplied evaluation run does not match the measurement contract."""


@dataclass(frozen=True, slots=True)
class QualityBusinessMetricsReport:
    run_id: str
    evaluation_set_version: str
    commit_sha: str
    run_at: str
    suite_class: str
    case_count: int
    latency_sample_count: int
    latency_median_ms: float | None
    latency_p95_ms: float | None
    retrieval_success_cases: int
    retrieval_observation_cases: int
    retrieval_success_rate: float | None
    expected_evidence_items: int
    retrieved_expected_evidence_items: int
    evidence_coverage: float | None
    returned_citations: int
    valid_citations: int
    citation_validity: float | None
    passed_cases: int
    evaluation_pass_rate: float | None
    provider_attempts: int
    provider_failures: int
    provider_failure_rate: float | None
    api_latency_sample_count: int
    api_latency_median_ms: float | None
    api_latency_p95_ms: float | None
    browser_latency_sample_count: int
    browser_latency_median_ms: float | None
    browser_latency_p95_ms: float | None

    def as_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "evaluation_set_version": self.evaluation_set_version,
            "commit_sha": self.commit_sha,
            "run_at": self.run_at,
            "suite_class": self.suite_class,
            "case_count": self.case_count,
            "latency": {
                "sample_count": self.latency_sample_count,
                "median_ms": self.latency_median_ms,
                "p95_ms": self.latency_p95_ms,
                "api_request": {
                    "sample_count": self.api_latency_sample_count,
                    "median_ms": self.api_latency_median_ms,
                    "p95_ms": self.api_latency_p95_ms,
                },
                "browser_end_to_end": {
                    "sample_count": self.browser_latency_sample_count,
                    "median_ms": self.browser_latency_median_ms,
                    "p95_ms": self.browser_latency_p95_ms,
                },
            },
            "retrieval": {
                "successful_cases": self.retrieval_success_cases,
                "observed_cases": self.retrieval_observation_cases,
                "success_rate": self.retrieval_success_rate,
            },
            "evidence_coverage": {
                "expected_items": self.expected_evidence_items,
                "retrieved_expected_items": self.retrieved_expected_evidence_items,
                "rate": self.evidence_coverage,
            },
            "citations": {
                "returned": self.returned_citations,
                "valid": self.valid_citations,
                "validity_rate": self.citation_validity,
            },
            "evaluation": {
                "passed_cases": self.passed_cases,
                "pass_rate": self.evaluation_pass_rate,
            },
            "provider": {
                "attempts": self.provider_attempts,
                "failures": self.provider_failures,
                "failure_rate": self.provider_failure_rate,
            },
            "measurement_class": "MEASURED_EVALUATION_RUN",
            "limitations": [
                "Results describe this evaluation run, not customer outcomes.",
                "API request latency and browser end-to-end latency are separate distributions; neither is Gemini-only model latency.",
                "Legacy latency_ms values retain their original single-boundary meaning.",
                "Evidence coverage depends on the curated expected-evidence set.",
                "Citation validity does not establish evidence completeness.",
            ],
        }


def _required_text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise QualityBusinessMetricsInputError(f"{field} must be a non-empty string.")
    return value.strip()


def _rate(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def _percentile_95(values: list[float]) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    # Nearest-rank percentile: rank = ceil(0.95 * n), using 1-based indexing.
    rank = max(1, (95 * len(ordered) + 99) // 100)
    return ordered[rank - 1]


def build_quality_business_metrics_report(
    evaluation_run: dict[str, Any],
) -> QualityBusinessMetricsReport:
    """Validate and aggregate a sanitized evaluation-run payload."""
    if not isinstance(evaluation_run, dict):
        raise QualityBusinessMetricsInputError("Evaluation run must be a JSON object.")

    run_id = _required_text(evaluation_run.get("run_id"), "run_id")
    version = _required_text(
        evaluation_run.get("evaluation_set_version"), "evaluation_set_version"
    )
    commit_sha = _required_text(evaluation_run.get("commit_sha"), "commit_sha")
    run_at = _required_text(evaluation_run.get("run_at"), "run_at")
    suite_class = _required_text(evaluation_run.get("suite_class", "UNSPECIFIED"), "suite_class")
    cases = evaluation_run.get("cases")
    if not isinstance(cases, list) or not cases:
        raise QualityBusinessMetricsInputError("cases must be a non-empty array.")

    latencies: list[float] = []
    api_latencies: list[float] = []
    browser_latencies: list[float] = []
    retrieval_success_cases = 0
    retrieval_observation_cases = 0
    expected_count = 0
    retrieved_expected_count = 0
    returned_citations = 0
    valid_citations = 0
    passed_cases = 0
    provider_attempts = 0
    provider_failures = 0

    for index, case in enumerate(cases):
        prefix = f"cases[{index}]"
        if not isinstance(case, dict):
            raise QualityBusinessMetricsInputError(f"{prefix} must be an object.")
        _required_text(case.get("case_id"), f"{prefix}.case_id")

        latency = case.get("latency_ms")
        if latency is not None:
            if isinstance(latency, bool) or not isinstance(latency, (int, float)) or not isfinite(latency) or latency < 0:
                raise QualityBusinessMetricsInputError(
                    f"{prefix}.latency_ms must be a non-negative number or null."
                )
            latencies.append(float(latency))

        for field, target in (
            ("api_latency_ms", api_latencies),
            ("browser_latency_ms", browser_latencies),
        ):
            value = case.get(field)
            if value is not None:
                if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value) or value < 0:
                    raise QualityBusinessMetricsInputError(
                        f"{prefix}.{field} must be a non-negative number or null."
                    )
                target.append(float(value))

        expected = case.get("expected_source_ids", [])
        retrieved = case.get("retrieved_source_ids", [])
        if not isinstance(expected, list) or not all(isinstance(item, str) for item in expected):
            raise QualityBusinessMetricsInputError(
                f"{prefix}.expected_source_ids must be an array of strings."
            )
        if not isinstance(retrieved, list) or not all(isinstance(item, str) for item in retrieved):
            raise QualityBusinessMetricsInputError(
                f"{prefix}.retrieved_source_ids must be an array of strings."
            )
        retrieval_observed = case.get("retrieval_observed", "retrieved_source_ids" in case)
        if not isinstance(retrieval_observed, bool):
            raise QualityBusinessMetricsInputError(
                f"{prefix}.retrieval_observed must be a boolean."
            )
        if retrieval_observed:
            expected_set = set(expected)
            retrieved_set = set(retrieved)
            expected_count += len(expected_set)
            retrieved_expected_count += len(expected_set & retrieved_set)
            if expected_set:
                retrieval_observation_cases += 1
                if expected_set.issubset(retrieved_set):
                    retrieval_success_cases += 1

        citations = case.get("citations", [])
        if not isinstance(citations, list) or any(
            not isinstance(item, dict) for item in citations
        ):
            raise QualityBusinessMetricsInputError(
                f"{prefix}.citations must be an array of objects."
            )
        for citation in citations:
            returned_citations += 1
            if citation.get("valid") is True:
                valid_citations += 1

        passed = case.get("passed")
        if not isinstance(passed, bool):
            raise QualityBusinessMetricsInputError(f"{prefix}.passed must be a boolean.")
        passed_cases += int(passed)

        attempted = case.get("provider_attempted", False)
        succeeded = case.get("provider_succeeded")
        if not isinstance(attempted, bool):
            raise QualityBusinessMetricsInputError(
                f"{prefix}.provider_attempted must be a boolean."
            )
        if attempted:
            if not isinstance(succeeded, bool):
                raise QualityBusinessMetricsInputError(
                    f"{prefix}.provider_succeeded must be a boolean when attempted."
                )
            provider_attempts += 1
            provider_failures += int(not succeeded)
        elif succeeded is not None:
            raise QualityBusinessMetricsInputError(
                f"{prefix}.provider_succeeded must be null when provider was not attempted."
            )

    count = len(cases)
    return QualityBusinessMetricsReport(
        run_id=run_id,
        evaluation_set_version=version,
        commit_sha=commit_sha,
        run_at=run_at,
        suite_class=suite_class,
        case_count=count,
        latency_sample_count=len(latencies),
        latency_median_ms=median(latencies) if latencies else None,
        latency_p95_ms=_percentile_95(latencies),
        retrieval_success_cases=retrieval_success_cases,
        retrieval_observation_cases=retrieval_observation_cases,
        retrieval_success_rate=_rate(retrieval_success_cases, retrieval_observation_cases),
        expected_evidence_items=expected_count,
        retrieved_expected_evidence_items=retrieved_expected_count,
        evidence_coverage=_rate(retrieved_expected_count, expected_count),
        returned_citations=returned_citations,
        valid_citations=valid_citations,
        citation_validity=_rate(valid_citations, returned_citations),
        passed_cases=passed_cases,
        evaluation_pass_rate=_rate(passed_cases, count),
        provider_attempts=provider_attempts,
        provider_failures=provider_failures,
        provider_failure_rate=_rate(provider_failures, provider_attempts),
        api_latency_sample_count=len(api_latencies),
        api_latency_median_ms=median(api_latencies) if api_latencies else None,
        api_latency_p95_ms=_percentile_95(api_latencies),
        browser_latency_sample_count=len(browser_latencies),
        browser_latency_median_ms=median(browser_latencies) if browser_latencies else None,
        browser_latency_p95_ms=_percentile_95(browser_latencies),
    )
