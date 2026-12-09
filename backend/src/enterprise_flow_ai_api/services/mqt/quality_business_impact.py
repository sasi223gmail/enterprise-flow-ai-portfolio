"""Aggregate sanitized operational outcomes for Quality Team Assistant runs.

This module is deliberately offline and side-effect free. It does not infer
customer outcomes, access application data, or persist measurements.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Any


class QualityBusinessImpactInputError(ValueError):
    """The supplied operational evaluation does not match the measurement contract."""


def _required_text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise QualityBusinessImpactInputError(f"{field} must be a non-empty string.")
    return value.strip()


def _non_negative_number(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value) or value < 0:
        raise QualityBusinessImpactInputError(f"{field} must be a non-negative number.")
    return float(value)


def _optional_bool(value: Any, field: str) -> bool | None:
    if value is not None and not isinstance(value, bool):
        raise QualityBusinessImpactInputError(f"{field} must be a boolean or null.")
    return value


def _rate(numerator: float, denominator: float) -> float | None:
    return numerator / denominator if denominator else None


@dataclass(frozen=True, slots=True)
class QualityBusinessImpactReport:
    run_id: str
    workflow_version: str
    commit_sha: str
    run_at: str
    investigation_count: int
    timed_investigation_count: int
    total_manual_baseline_minutes: float
    total_assisted_preparation_minutes: float
    total_time_saved_minutes: float
    average_time_saved_minutes: float | None
    time_saved_rate: float | None
    evidence_required_items: int
    evidence_available_items: int
    evidence_completeness: float | None
    escalation_observations: int
    escalated_investigations: int
    escalation_rate: float | None
    acceptance_observations: int
    accepted_investigations: int
    user_acceptance_rate: float | None
    ai_cost_observations: int
    average_ai_cost_usd: float | None
    staff_cost_observations: int
    average_staff_labor_cost_usd: float | None
    complete_cost_observations: int
    average_total_cost_per_investigation_usd: float | None
    cost_measurement_classes: tuple[str, ...]
    measurement_class: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "workflow_version": self.workflow_version,
            "commit_sha": self.commit_sha,
            "run_at": self.run_at,
            "investigation_count": self.investigation_count,
            "preparation_time": {
                "timed_investigations": self.timed_investigation_count,
                "manual_baseline_minutes": self.total_manual_baseline_minutes,
                "assisted_preparation_minutes": self.total_assisted_preparation_minutes,
                "time_saved_minutes": self.total_time_saved_minutes,
                "average_time_saved_minutes": self.average_time_saved_minutes,
                "time_saved_rate": self.time_saved_rate,
            },
            "evidence": {
                "required_items": self.evidence_required_items,
                "available_items": self.evidence_available_items,
                "completeness_rate": self.evidence_completeness,
            },
            "escalation": {
                "observations": self.escalation_observations,
                "escalated_investigations": self.escalated_investigations,
                "rate": self.escalation_rate,
            },
            "user_acceptance": {
                "observations": self.acceptance_observations,
                "accepted_investigations": self.accepted_investigations,
                "rate": self.user_acceptance_rate,
            },
            "cost": {
                "ai_cost_observations": self.ai_cost_observations,
                "average_ai_cost_usd": self.average_ai_cost_usd,
                "staff_cost_observations": self.staff_cost_observations,
                "average_staff_labor_cost_usd": self.average_staff_labor_cost_usd,
                "complete_cost_observations": self.complete_cost_observations,
                "average_total_cost_per_investigation_usd": self.average_total_cost_per_investigation_usd,
                "measurement_classes": list(self.cost_measurement_classes),
            },
            "measurement_class": self.measurement_class,
            "limitations": [
                "Results describe the supplied synthetic or operational workflow sample, not customer-validated outcomes.",
                "Manual and assisted durations are comparable only when they use the same workflow boundary.",
                "Evidence completeness depends on the curated required-evidence checklist.",
                "Escalation and acceptance rates exclude cases without an observation.",
                "Cost totals include only cases with both AI and staff cost inputs; their measurement class is reported separately.",
                "This report does not calculate customer ROI or realized cash savings.",
            ],
        }


def build_quality_business_impact_report(
    evaluation_run: dict[str, Any],
) -> QualityBusinessImpactReport:
    """Validate and aggregate sanitized per-investigation workflow outcomes."""
    if not isinstance(evaluation_run, dict):
        raise QualityBusinessImpactInputError("Evaluation run must be a JSON object.")

    run_id = _required_text(evaluation_run.get("run_id"), "run_id")
    workflow_version = _required_text(
        evaluation_run.get("workflow_version"), "workflow_version"
    )
    commit_sha = _required_text(evaluation_run.get("commit_sha"), "commit_sha")
    run_at = _required_text(evaluation_run.get("run_at"), "run_at")
    data_class = evaluation_run.get("data_class", "UNCLASSIFIED")
    if not isinstance(data_class, str) or data_class not in {"SYNTHETIC", "OPERATIONAL", "UNCLASSIFIED"}:
        raise QualityBusinessImpactInputError(
            "data_class must be SYNTHETIC, OPERATIONAL, or UNCLASSIFIED."
        )
    measurement_class = {
        "SYNTHETIC": "SYNTHETIC_OPERATIONAL_SAMPLE",
        "OPERATIONAL": "OPERATIONAL_RUN_NOT_CUSTOMER_VALIDATED",
        "UNCLASSIFIED": "UNCLASSIFIED_OPERATIONAL_SAMPLE",
    }[data_class]
    cases = evaluation_run.get("investigations")
    if not isinstance(cases, list) or not cases:
        raise QualityBusinessImpactInputError(
            "investigations must be a non-empty array."
        )

    baseline_total = 0.0
    assisted_total = 0.0
    timed_count = 0
    required_total = 0
    available_total = 0
    escalation_values: list[bool] = []
    acceptance_values: list[bool] = []
    ai_costs: list[float] = []
    staff_costs: list[float] = []
    total_costs: list[float] = []
    cost_classes: set[str] = set()

    for index, case in enumerate(cases):
        prefix = f"investigations[{index}]"
        if not isinstance(case, dict):
            raise QualityBusinessImpactInputError(f"{prefix} must be an object.")
        _required_text(case.get("investigation_id"), f"{prefix}.investigation_id")

        baseline = case.get("manual_baseline_minutes")
        assisted = case.get("assisted_preparation_minutes")
        if (baseline is None) != (assisted is None):
            raise QualityBusinessImpactInputError(
                f"{prefix} must provide both preparation durations or neither."
            )
        if baseline is not None:
            baseline_value = _non_negative_number(
                baseline, f"{prefix}.manual_baseline_minutes"
            )
            assisted_value = _non_negative_number(
                assisted, f"{prefix}.assisted_preparation_minutes"
            )
            if baseline_value <= 0:
                raise QualityBusinessImpactInputError(
                    f"{prefix}.manual_baseline_minutes must be greater than zero."
                )
            baseline_total += baseline_value
            assisted_total += assisted_value
            timed_count += 1

        required = case.get("evidence_required_count", 0)
        available = case.get("evidence_available_count", 0)
        if isinstance(required, bool) or not isinstance(required, int) or required < 0:
            raise QualityBusinessImpactInputError(
                f"{prefix}.evidence_required_count must be a non-negative integer."
            )
        if isinstance(available, bool) or not isinstance(available, int) or available < 0:
            raise QualityBusinessImpactInputError(
                f"{prefix}.evidence_available_count must be a non-negative integer."
            )
        if available > required:
            raise QualityBusinessImpactInputError(
                f"{prefix}.evidence_available_count cannot exceed required count."
            )
        required_total += required
        available_total += available

        escalated = _optional_bool(
            case.get("human_escalated"), f"{prefix}.human_escalated"
        )
        if escalated is not None:
            escalation_values.append(escalated)
        accepted = _optional_bool(
            case.get("user_accepted"), f"{prefix}.user_accepted"
        )
        if accepted is not None:
            acceptance_values.append(accepted)

        ai_cost = case.get("ai_cost_usd")
        staff_cost = case.get("staff_labor_cost_usd")
        cost_class = case.get("cost_measurement_class")
        if ai_cost is not None:
            ai_cost_value = _non_negative_number(ai_cost, f"{prefix}.ai_cost_usd")
            ai_costs.append(ai_cost_value)
        if staff_cost is not None:
            staff_cost_value = _non_negative_number(
                staff_cost, f"{prefix}.staff_labor_cost_usd"
            )
            staff_costs.append(staff_cost_value)
        if ai_cost is not None or staff_cost is not None:
            if not isinstance(cost_class, str) or cost_class not in {"MEASURED", "ESTIMATED"}:
                raise QualityBusinessImpactInputError(
                    f"{prefix}.cost_measurement_class must be MEASURED or ESTIMATED when cost is supplied."
                )
            if cost_classes and cost_class not in cost_classes:
                raise QualityBusinessImpactInputError(
                    "A run cannot mix MEASURED and ESTIMATED cost inputs."
                )
            cost_classes.add(cost_class)
        elif cost_class is not None:
            raise QualityBusinessImpactInputError(
                f"{prefix}.cost_measurement_class must be null when no cost is supplied."
            )
        if ai_cost is not None and staff_cost is not None:
            total_costs.append(ai_cost_value + staff_cost_value)

    total_saved = baseline_total - assisted_total
    return QualityBusinessImpactReport(
        run_id=run_id,
        workflow_version=workflow_version,
        commit_sha=commit_sha,
        run_at=run_at,
        investigation_count=len(cases),
        timed_investigation_count=timed_count,
        total_manual_baseline_minutes=baseline_total,
        total_assisted_preparation_minutes=assisted_total,
        total_time_saved_minutes=total_saved,
        average_time_saved_minutes=total_saved / timed_count if timed_count else None,
        time_saved_rate=_rate(total_saved, baseline_total),
        evidence_required_items=required_total,
        evidence_available_items=available_total,
        evidence_completeness=_rate(available_total, required_total),
        escalation_observations=len(escalation_values),
        escalated_investigations=sum(escalation_values),
        escalation_rate=_rate(sum(escalation_values), len(escalation_values)),
        acceptance_observations=len(acceptance_values),
        accepted_investigations=sum(acceptance_values),
        user_acceptance_rate=_rate(sum(acceptance_values), len(acceptance_values)),
        ai_cost_observations=len(ai_costs),
        average_ai_cost_usd=sum(ai_costs) / len(ai_costs) if ai_costs else None,
        staff_cost_observations=len(staff_costs),
        average_staff_labor_cost_usd=(
            sum(staff_costs) / len(staff_costs) if staff_costs else None
        ),
        complete_cost_observations=len(total_costs),
        average_total_cost_per_investigation_usd=(
            sum(total_costs) / len(total_costs) if total_costs else None
        ),
        cost_measurement_classes=tuple(sorted(cost_classes)),
        measurement_class=measurement_class,
    )


def build_illustrative_capacity_value(
    *,
    manual_baseline_minutes: float,
    assisted_preparation_minutes: float,
    investigations_per_month: int,
    loaded_labor_rate_usd_per_hour: float,
) -> dict[str, Any]:
    """Calculate an explicitly assumption-based capacity scenario, never ROI."""
    baseline = _non_negative_number(
        manual_baseline_minutes, "manual_baseline_minutes"
    )
    assisted = _non_negative_number(
        assisted_preparation_minutes, "assisted_preparation_minutes"
    )
    rate = _non_negative_number(
        loaded_labor_rate_usd_per_hour, "loaded_labor_rate_usd_per_hour"
    )
    if baseline <= 0:
        raise QualityBusinessImpactInputError(
            "manual_baseline_minutes must be greater than zero."
        )
    if isinstance(investigations_per_month, bool) or not isinstance(
        investigations_per_month, int
    ) or investigations_per_month < 0:
        raise QualityBusinessImpactInputError(
            "investigations_per_month must be a non-negative integer."
        )

    saved_minutes = baseline - assisted
    monthly_hours = saved_minutes * investigations_per_month / 60
    monthly_value = monthly_hours * rate
    return {
        "measurement_class": "ILLUSTRATIVE_ASSUMPTION",
        "manual_baseline_minutes": baseline,
        "assisted_preparation_minutes": assisted,
        "time_difference_minutes_per_investigation": saved_minutes,
        "investigations_per_month": investigations_per_month,
        "loaded_labor_rate_usd_per_hour": rate,
        "illustrative_monthly_capacity_value_usd": monthly_value,
        "illustrative_annual_capacity_value_usd": monthly_value * 12,
        "limitations": [
            "All inputs are assumptions unless independently measured and documented.",
            "Capacity value is not realized cash savings, cost reduction, or customer ROI.",
            "The calculation excludes implementation, model, hosting, support, and change-management costs.",
        ],
    }
