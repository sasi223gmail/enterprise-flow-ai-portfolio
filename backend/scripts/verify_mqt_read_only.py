"""Capture and compare read-only fingerprints for the 15 MQT tables.

The database connection is forced into a REPEATABLE READ, READ ONLY
transaction. The script refuses to run unless current_database() is exactly
enterpriseflow_portfolio_test_db. It exports aggregate counts and SHA-256
fingerprints only; no row contents are written to the output file.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import psycopg
from psycopg.rows import dict_row

EXPECTED_DATABASE = "enterpriseflow_portfolio_test_db"
TABLES = (
    "mqt.corrective_actions",
    "mqt.customer_quality_specification_requirements",
    "mqt.customer_quality_specifications",
    "mqt.customers",
    "mqt.inspection_measurements",
    "mqt.inspection_plan_references",
    "mqt.lot_genealogy_links",
    "mqt.material_lot_references",
    "mqt.mqt_exceptions",
    "mqt.nonconformances",
    "mqt.production_batch_references",
    "mqt.product_references",
    "mqt.quality_dispositions",
    "mqt.quality_holds",
    "mqt.quality_inspections",
)


def _connect() -> psycopg.Connection[Any]:
    database_url = os.environ.get("MQT_AUDIT_DATABASE_URL", "").strip()
    if not database_url:
        raise RuntimeError(
            "Set MQT_AUDIT_DATABASE_URL in your shell to a read-capable "
            "connection URL for the isolated test database. The value is "
            "never printed or stored."
        )
    return psycopg.connect(database_url, row_factory=dict_row)


def capture_snapshot() -> dict[str, Any]:
    snapshot: dict[str, Any] = {
        "database": EXPECTED_DATABASE,
        "captured_at_utc": datetime.now(timezone.utc).isoformat(),
        "algorithm": "sha256 of newline-delimited canonical PostgreSQL jsonb row text, sorted lexicographically",
        "tables": {},
    }

    with _connect() as connection:
        with connection.transaction():
            connection.execute(
                "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY"
            )
            connection.execute("SET LOCAL statement_timeout = '120s'")
            database = connection.execute(
                "SELECT current_database() AS database"
            ).fetchone()["database"]
            if database != EXPECTED_DATABASE:
                raise RuntimeError(
                    f"Refusing database '{database}'. Expected exactly "
                    f"'{EXPECTED_DATABASE}'."
                )

            for table in TABLES:
                # Table identifiers come only from the fixed allowlist above.
                cursor = connection.execute(
                    f"SELECT to_jsonb(t)::text AS row_json "
                    f"FROM {table} AS t "
                    f"ORDER BY to_jsonb(t)::text"
                )
                digest = hashlib.sha256()
                row_count = 0
                while rows := cursor.fetchmany(500):
                    for row in rows:
                        digest.update(row["row_json"].encode("utf-8"))
                        digest.update(b"\n")
                        row_count += 1
                snapshot["tables"][table] = {
                    "row_count": row_count,
                    "sha256": digest.hexdigest(),
                }
                print(
                    f"{table:<58} rows={row_count:<8} "
                    f"sha256={digest.hexdigest()}"
                )

    return snapshot


def write_snapshot(snapshot: dict[str, Any], output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(snapshot, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(f"Snapshot written: {output.resolve()}")


def compare_snapshots(before_path: Path, after_path: Path) -> int:
    before = json.loads(before_path.read_text(encoding="utf-8"))
    after = json.loads(after_path.read_text(encoding="utf-8"))

    for label, snapshot in (("before", before), ("after", after)):
        if snapshot.get("database") != EXPECTED_DATABASE:
            raise RuntimeError(
                f"{label} snapshot is not from {EXPECTED_DATABASE}."
            )
        if set(snapshot.get("tables", {})) != set(TABLES):
            raise RuntimeError(
                f"{label} snapshot does not contain exactly the expected "
                "15 MQT tables."
            )

    print(f"Before: {before.get('captured_at_utc')}")
    print(f"After:  {after.get('captured_at_utc')}")
    print("\nComparison:")
    changed = False
    for table in TABLES:
        old = before["tables"][table]
        new = after["tables"][table]
        same = (
            old.get("row_count") == new.get("row_count")
            and old.get("sha256") == new.get("sha256")
        )
        status = "UNCHANGED" if same else "CHANGED"
        print(
            f"{status:<10} {table:<52} "
            f"{old.get('row_count')} -> {new.get('row_count')}"
        )
        changed |= not same

    if changed:
        print("\nFAIL: One or more MQT tables changed.")
        return 2

    print("\nPASS: All 15 MQT tables have identical row counts and fingerprints.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    capture_parser = subparsers.add_parser(
        "capture", help="Capture a read-only MQT fingerprint snapshot."
    )
    capture_parser.add_argument(
        "--output", required=True, type=Path, help="Path for aggregate JSON snapshot."
    )

    compare_parser = subparsers.add_parser(
        "compare", help="Compare two snapshots and return nonzero on any change."
    )
    compare_parser.add_argument("--before", required=True, type=Path)
    compare_parser.add_argument("--after", required=True, type=Path)

    args = parser.parse_args()
    try:
        if args.command == "capture":
            write_snapshot(capture_snapshot(), args.output)
            return 0
        return compare_snapshots(args.before, args.after)
    except (OSError, ValueError, psycopg.Error, RuntimeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
