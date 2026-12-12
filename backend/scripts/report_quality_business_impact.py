"""Generate an offline operational business-impact report from JSON."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from enterprise_flow_ai_api.services.mqt.quality_business_impact import (
    QualityBusinessImpactInputError,
    build_illustrative_capacity_value,
    build_quality_business_impact_report,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Aggregate sanitized investigation workflow outcomes. This does not "
            "call the AI provider, database, or application APIs."
        )
    )
    parser.add_argument("input", type=Path, help="Path to operational-run JSON.")
    parser.add_argument("--output", type=Path, help="Optional output JSON path.")
    parser.add_argument(
        "--illustrative-capacity",
        action="store_true",
        help="Include a separately labelled assumptions-only capacity scenario.",
    )
    parser.add_argument("--manual-baseline-minutes", type=float)
    parser.add_argument("--assisted-preparation-minutes", type=float)
    parser.add_argument("--investigations-per-month", type=int)
    parser.add_argument("--loaded-labor-rate-usd-per-hour", type=float)
    args = parser.parse_args()

    scenario_values = (
        args.manual_baseline_minutes,
        args.assisted_preparation_minutes,
        args.investigations_per_month,
        args.loaded_labor_rate_usd_per_hour,
    )
    if args.illustrative_capacity and any(value is None for value in scenario_values):
        parser.error(
            "--illustrative-capacity requires all four scenario input arguments."
        )
    if not args.illustrative_capacity and any(value is not None for value in scenario_values):
        parser.error("Scenario input arguments require --illustrative-capacity.")

    try:
        payload = json.loads(args.input.read_text(encoding="utf-8"))
        report = build_quality_business_impact_report(payload).as_dict()
        if args.illustrative_capacity:
            report["illustrative_capacity_scenario"] = build_illustrative_capacity_value(
                manual_baseline_minutes=args.manual_baseline_minutes,
                assisted_preparation_minutes=args.assisted_preparation_minutes,
                investigations_per_month=args.investigations_per_month,
                loaded_labor_rate_usd_per_hour=args.loaded_labor_rate_usd_per_hour,
            )
    except (OSError, json.JSONDecodeError, QualityBusinessImpactInputError) as exc:
        print(f"Unable to build operational impact report: {exc}", file=sys.stderr)
        return 2

    rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
        print(f"Report written to {args.output}")
    else:
        print(rendered, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
