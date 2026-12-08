"""Generate a sanitized Quality Team Agent evaluation metrics report."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from enterprise_flow_ai_api.services.mqt.quality_business_metrics import (
    QualityBusinessMetricsInputError,
    build_quality_business_metrics_report,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Aggregate a sanitized evaluation-run JSON file into a business "
            "measurement report. This does not call the AI provider or database."
        )
    )
    parser.add_argument("input", type=Path, help="Path to evaluation-run JSON.")
    parser.add_argument(
        "--output",
        type=Path,
        help="Optional output path. Defaults to standard output.",
    )
    args = parser.parse_args()

    try:
        payload = json.loads(args.input.read_text(encoding="utf-8"))
        report = build_quality_business_metrics_report(payload).as_dict()
    except (OSError, json.JSONDecodeError, QualityBusinessMetricsInputError) as exc:
        print(f"Unable to build evaluation report: {exc}", file=sys.stderr)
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
