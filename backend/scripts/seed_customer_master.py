"""Dry-run-first seed for synthetic customer master identities.

Run from backend:
    uv run python scripts/seed_customer_master.py
    uv run python scripts/seed_customer_master.py --apply

Only the configured isolated test database is writable. No customer limits,
specification documents, approvals, or embeddings are seeded.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from sqlalchemy import URL, create_engine, select, text
from sqlalchemy.orm import Session

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from enterprise_flow_ai_api.core.config import get_settings
from enterprise_flow_ai_api.models.mqt.customer_quality_specification import Customer

SYNTHETIC_CUSTOMERS = (
    "Mars",
    "The Hershey Company",
    "Ferrero",
    "Mondelez International",
)


def customer_code(name: str, sequence: int = 1) -> str:
    """Use first four alphanumeric name characters plus a two-digit sequence."""
    prefix = "".join(re.findall(r"[A-Za-z0-9]", name)).upper()[:4]
    if len(prefix) != 4 or not 1 <= sequence <= 99:
        raise ValueError("Customer name must yield four characters and sequence must be 01-99.")
    return f"{prefix}{sequence:02d}"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Persist the synthetic customer master.")
    args = parser.parse_args()
    settings = get_settings()
    database = settings.database_testdb_name
    password = settings.migration_password.get_secret_value()
    if not password:
        raise RuntimeError("EF_MIGRATION_PASSWORD is required.")
    url = URL.create("postgresql+psycopg", username=settings.migration_user, password=password,
                     host=settings.database_host, port=settings.database_port, database=database)
    engine = create_engine(url, pool_pre_ping=True)
    try:
        with engine.begin() as connection:
            current = connection.execute(text("SELECT current_database()")).scalar_one()
            user = connection.execute(text("SELECT current_user")).scalar_one()
            if current != settings.database_testdb_name or current == settings.database_name:
                raise RuntimeError("Refusing to seed a non-test database.")
            if user != settings.migration_user:
                raise RuntimeError("Refusing unexpected database user.")
            if not args.apply:
                print(f"DRY RUN: target={current}, user={user}")
                for name in SYNTHETIC_CUSTOMERS:
                    print(f"WOULD CREATE {customer_code(name)} | {name} | synthetic=true")
                print("No writes performed. Use --apply to persist customer master records.")
                return 0
            with Session(bind=connection) as db:
                from enterprise_flow_ai_api.models.platform.organization import Organization
                organization = db.scalar(select(Organization).where(Organization.code == "NORTHSTAR"))
                if organization is None:
                    raise RuntimeError("NORTHSTAR organization not found.")
                for name in SYNTHETIC_CUSTOMERS:
                    code = customer_code(name)
                    existing = db.scalar(select(Customer).where(
                        Customer.organization_id == organization.id,
                        Customer.customer_code == code,
                    ))
                    if existing is None:
                        db.add(Customer(organization_id=organization.id, customer_code=code,
                                        display_name=name, is_synthetic=True, status="ACTIVE"))
                        print(f"CREATE {code} | {name}")
                    elif existing.display_name != name or not existing.is_synthetic:
                        raise RuntimeError(f"Existing customer {code} does not match the synthetic seed.")
                    else:
                        print(f"UNCHANGED {code} | {name}")
                db.flush()
        print("Synthetic customer master seed completed. No specifications or limits were created.")
        return 0
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
