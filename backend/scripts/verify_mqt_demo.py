
"""Read-only audit of the Northstar AI MVP MQT seed dataset.

Run from backend:
    uv run python scripts/verify_mqt_demo.py

This script sets the PostgreSQL transaction to READ ONLY and rolls it back.
It never inserts, updates, or deletes records.
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter, defaultdict

from sqlalchemy import URL, create_engine, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from enterprise_flow_ai_api.core.config import get_settings
from enterprise_flow_ai_api.db.session import SessionLocal
from enterprise_flow_ai_api.models.identity.employee_profile import EmployeeProfile
from enterprise_flow_ai_api.models.identity.role import Role
from enterprise_flow_ai_api.models.mqt.inspection_measurement import (
    InspectionMeasurement,
)
from enterprise_flow_ai_api.models.mqt.inspection_plan_reference import (
    InspectionPlanReference,
)
from enterprise_flow_ai_api.models.mqt.mqt_references import (
    ProductionBatchReference,
    ProductReference,
)
from enterprise_flow_ai_api.models.mqt.nonconformance import Nonconformance
from enterprise_flow_ai_api.models.mqt.quality_hold import QualityHold
from enterprise_flow_ai_api.models.mqt.quality_inspection import QualityInspection
from enterprise_flow_ai_api.models.platform.business_object_reference import (
    BusinessObjectReference,
)
from enterprise_flow_ai_api.models.platform.facility import Facility
from enterprise_flow_ai_api.models.platform.organization import Organization

ORG_CODE = "NORTHSTAR"
DATASET_ID = "NORTHSTAR_AI_MVP"
BATCH_PREFIX = "BAT-2026-"
SAMPLE_PREFIX = "SMP-BAT-2026-"

EXPECTED = {
    "facilities": 3,
    "products": 8,
    "inspection_plans": 8,
    "production_batches": 120,
    "quality_samples": 240,
    "inspection_measurements": 948,
    "employee_profiles": 25,
    "nonconformances": 16,
    "quality_holds": 16,
    "business_object_references": 528,
}

EXPECTED_SCENARIOS = {
    "PASS": 212,
    "FAIL": 16,
    "INCOMPLETE": 12,
}

EXPECTED_MEASUREMENT_CODES = {
    "MOISTURE_PCT",
    "PARTICLE_SIZE",
    "VISCOSITY",
    "COLOR_VALUE",
}

EXPECTED_ROLE_CODES = {
    "QUALITY_ANALYST",
    "QUALITY_TECHNICIAN",
    "QUALITY_SUPERVISOR",
    "QUALITY_MANAGER",
    "PRODUCTION_SUPERVISOR",
    "PLANT_MANAGER",
    "OPERATIONS_ANALYST",
    "REGULATORY_VIEWER",
}


class Audit:
    def __init__(self) -> None:
        self.passed = 0
        self.failed = 0

    def check(self, label: str, condition: bool, detail: str = "") -> None:
        if condition:
            self.passed += 1
            print(f"PASS  {label}")
        else:
            self.failed += 1
            suffix = f" — {detail}" if detail else ""
            print(f"FAIL  {label}{suffix}")

    def count(self, label: str, actual: int, expected: int) -> None:
        self.check(
            f"{label}: {actual} (expected {expected})",
            actual == expected,
        )


def source_is_dataset(snapshot: dict | None) -> bool:
    return bool(snapshot and snapshot.get("source") == DATASET_ID)


def run_audit(db) -> Audit:
    audit = Audit()

    organization = db.scalar(
        select(Organization).where(Organization.code == ORG_CODE)
    )
    if organization is None:
        audit.check("Northstar organization exists", False)
        return audit

    organization_id = organization.id
    audit.check(
        "Northstar organization exists",
        organization.name == "Northstar Chocolate Manufacturing Group",
        organization.name,
    )

    # Facilities: Miami is pre-existing; Atlanta and Chicago are seeded.
    facilities = db.scalars(
        select(Facility).where(
            Facility.organization_id == organization_id
        )
    ).all()
    facility_codes = {facility.code for facility in facilities}

    audit.count("Northstar facilities", len(facilities), EXPECTED["facilities"])
    audit.check(
        "Expected facilities exist",
        {"MIAMI", "ATLANTA", "CHICAGO"}.issubset(facility_codes),
        str(sorted(facility_codes)),
    )

    # Products and plans.
    products = db.scalars(
        select(ProductReference).where(
            ProductReference.organization_id == organization_id,
            ProductReference.product_code.like("NS-%"),
        )
    ).all()
    product_ids = {product.id for product in products}

    audit.count("Northstar products", len(products), EXPECTED["products"])
    audit.check(
        "All seeded products are active finished goods",
        all(
            product.status == "ACTIVE"
            and product.product_type_code == "FINISHED_GOOD"
            and source_is_dataset(product.source_snapshot)
            for product in products
        ),
    )

    plans = db.scalars(
        select(InspectionPlanReference).where(
            InspectionPlanReference.organization_id == organization_id,
            InspectionPlanReference.plan_code.like("NS-QC-%"),
        )
    ).all()
    plan_ids = {plan.id for plan in plans}

    audit.count("Northstar inspection plans", len(plans), EXPECTED["inspection_plans"])
    audit.check(
        "Inspection plans are active version 1.0",
        all(
            plan.status == "ACTIVE"
            and plan.plan_version_code == "1.0"
            and source_is_dataset(plan.source_snapshot)
            for plan in plans
        ),
    )
    audit.check(
        "Every inspection plan references a seeded product",
        all(plan.product_reference_id in product_ids for plan in plans),
    )
    audit.check(
        "Each seeded product has exactly one seeded plan",
        len({plan.product_reference_id for plan in plans}) == len(products),
    )

    # Production batches.
    batches = db.scalars(
        select(ProductionBatchReference).where(
            ProductionBatchReference.organization_id == organization_id,
            ProductionBatchReference.batch_number.like(f"{BATCH_PREFIX}%"),
        )
    ).all()
    batch_ids = {batch.id for batch in batches}
    batch_numbers = [batch.batch_number for batch in batches]

    audit.count(
        "Production batches",
        len(batches),
        EXPECTED["production_batches"],
    )
    audit.check(
        "Batch numbers are unique",
        len(batch_numbers) == len(set(batch_numbers)),
    )
    expected_batch_numbers = {
        f"{BATCH_PREFIX}{number:06d}"
        for number in range(125, 245)
    }
    audit.check(
        "Batch identifier range is complete",
        set(batch_numbers) == expected_batch_numbers,
    )
    audit.check(
        "Batches are production released",
        all(batch.status == "PRODUCTION_RELEASED" for batch in batches),
    )
    audit.check(
        "Every batch references a seeded product and Northstar facility",
        all(
            batch.product_reference_id in product_ids
            and batch.facility_id in {facility.id for facility in facilities}
            for batch in batches
        ),
    )
    audit.check(
        "Every batch has formula and packaging snapshots",
        all(
            bool(batch.formula_snapshot)
            and bool(batch.packaging_configuration_snapshot)
            and bool(batch.formula_version_code)
            and bool(batch.packaging_configuration_code)
            for batch in batches
        ),
    )
    audit.check(
        "Every batch carries the Northstar AI MVP source marker",
        all(source_is_dataset(batch.source_snapshot) for batch in batches),
    )

    batch_to_product = {
        batch.id: batch.product_reference_id for batch in batches
    }

    # Samples are represented by QualityInspection records.
    inspections = db.scalars(
        select(QualityInspection).where(
            QualityInspection.organization_id == organization_id,
            QualityInspection.sample_identifier.like(f"{SAMPLE_PREFIX}%"),
        )
    ).all()
    inspection_ids = {inspection.id for inspection in inspections}
    sample_identifiers = [
        inspection.sample_identifier for inspection in inspections
    ]

    audit.count(
        "Quality samples / inspections",
        len(inspections),
        EXPECTED["quality_samples"],
    )
    audit.check(
        "Sample identifiers are unique",
        len(sample_identifiers) == len(set(sample_identifiers)),
    )
    audit.check(
        "Every batch has exactly two samples",
        len(inspections) == 2 * len(batches)
        and all(
            sum(
                inspection.production_batch_reference_id == batch.id
                for inspection in inspections
            ) == 2
            for batch in batches
        ),
    )
    audit.check(
        "Every sample references a seeded batch",
        all(
            inspection.production_batch_reference_id in batch_ids
            for inspection in inspections
        ),
    )
    audit.check(
        "Every sample references a seeded inspection plan",
        all(
            inspection.inspection_plan_reference_id in plan_ids
            for inspection in inspections
        ),
    )
    audit.check(
        "Sample source markers are present",
        all(
            source_is_dataset(inspection.source_snapshot)
            for inspection in inspections
        ),
    )

    # Validate product-to-plan consistency through each inspection's batch.
    plan_product_by_id = {
        plan.id: plan.product_reference_id for plan in plans
    }
    audit.check(
        "Sample inspection plan matches its batch product",
        all(
            batch_to_product.get(inspection.production_batch_reference_id)
            == plan_product_by_id.get(inspection.inspection_plan_reference_id)
            for inspection in inspections
        ),
    )

    # Scenario counts and inspection statuses.
    scenario_counts = Counter()
    inspection_by_id = {inspection.id: inspection for inspection in inspections}

    for inspection in inspections:
        scenario = (inspection.source_snapshot or {}).get("scenario")
        if scenario:
            scenario_counts[scenario] += 1

    for scenario, expected_count in EXPECTED_SCENARIOS.items():
        audit.count(
            f"{scenario} sample scenarios",
            scenario_counts[scenario],
            expected_count,
        )

    status_expectations = {
        "PASS": "PASSED",
        "FAIL": "FAILED",
        "INCOMPLETE": "IN_PROGRESS",
    }
    for scenario, expected_status in status_expectations.items():
        matching = [
            inspection
            for inspection in inspections
            if (inspection.source_snapshot or {}).get("scenario") == scenario
        ]
        audit.check(
            f"{scenario} inspections have status {expected_status}",
            all(inspection.status == expected_status for inspection in matching),
            str(Counter(inspection.status for inspection in matching)),
        )

    # Measurements.
    measurements = db.scalars(
        select(InspectionMeasurement).where(
            InspectionMeasurement.organization_id == organization_id,
            InspectionMeasurement.quality_inspection_id.in_(inspection_ids),
        )
    ).all() if inspection_ids else []

    audit.count(
        "Inspection measurements",
        len(measurements),
        EXPECTED["inspection_measurements"],
    )

    measurements_by_inspection = defaultdict(list)
    for measurement in measurements:
        measurements_by_inspection[measurement.quality_inspection_id].append(
            measurement
        )

    audit.check(
        "Every inspection has unique measurement codes",
        all(
            len(codes := [
                measurement.measurement_code
                for measurement in rows
            ]) == len(set(codes))
            for rows in measurements_by_inspection.values()
        ),
    )

    audit.check(
        "Measurement records reference seeded inspections",
        all(
            measurement.quality_inspection_id in inspection_ids
            for measurement in measurements
        ),
    )

    expected_codes_by_scenario = {
        "PASS": EXPECTED_MEASUREMENT_CODES,
        "FAIL": EXPECTED_MEASUREMENT_CODES,
        "INCOMPLETE": EXPECTED_MEASUREMENT_CODES - {"COLOR_VALUE"},
    }

    for scenario, expected_codes in expected_codes_by_scenario.items():
        scenario_inspections = [
            inspection
            for inspection in inspections
            if (inspection.source_snapshot or {}).get("scenario") == scenario
        ]
        audit.check(
            f"{scenario} samples have the expected measurement codes",
            all(
                {
                    measurement.measurement_code
                    for measurement in measurements_by_inspection[inspection.id]
                } == expected_codes
                for inspection in scenario_inspections
            ),
        )

    audit.check(
        "PASS samples contain only passing measurements",
        all(
            all(measurement.result_code == "PASS"
                for measurement in measurements_by_inspection[inspection.id])
            for inspection in inspections
            if (inspection.source_snapshot or {}).get("scenario") == "PASS"
        ),
    )
    audit.check(
        "FAIL samples contain exactly one failed measurement",
        all(
            sum(
                measurement.result_code == "FAIL"
                for measurement in measurements_by_inspection[inspection.id]
            ) == 1
            for inspection in inspections
            if (inspection.source_snapshot or {}).get("scenario") == "FAIL"
        ),
    )
    audit.check(
        "INCOMPLETE samples have three passing measurements",
        all(
            len(measurements_by_inspection[inspection.id]) == 3
            and all(
                measurement.result_code == "PASS"
                for measurement in measurements_by_inspection[inspection.id]
            )
            for inspection in inspections
            if (inspection.source_snapshot or {}).get("scenario") == "INCOMPLETE"
        ),
    )

    # Nonconformances: one for each failed inspection.
    failed_inspection_ids = {
        inspection.id
        for inspection in inspections
        if (inspection.source_snapshot or {}).get("scenario") == "FAIL"
    }
    nonconformances = db.scalars(
        select(Nonconformance).where(
            Nonconformance.organization_id == organization_id,
            Nonconformance.quality_inspection_id.in_(failed_inspection_ids),
        )
    ).all() if failed_inspection_ids else []

    nonconformance_ids = {item.id for item in nonconformances}

    audit.count(
        "Nonconformances",
        len(nonconformances),
        EXPECTED["nonconformances"],
    )
    audit.check(
        "Every failed inspection has one nonconformance",
        {item.quality_inspection_id for item in nonconformances}
        == failed_inspection_ids
        and len(nonconformances) == len(failed_inspection_ids),
    )
    audit.check(
        "Nonconformances reference the correct batch",
        all(
            item.quality_inspection_id in inspection_by_id
            and item.production_batch_reference_id
            == inspection_by_id[item.quality_inspection_id].production_batch_reference_id
            for item in nonconformances
        ),
    )

    # Holds: one hold per nonconformance.
    holds = db.scalars(
        select(QualityHold).where(
            QualityHold.organization_id == organization_id,
            QualityHold.nonconformance_id.in_(nonconformance_ids),
        )
    ).all() if nonconformance_ids else []

    audit.count(
        "Quality holds",
        len(holds),
        EXPECTED["quality_holds"],
    )
    audit.check(
        "Every nonconformance has one quality hold",
        {hold.nonconformance_id for hold in holds} == nonconformance_ids
        and len(holds) == len(nonconformance_ids),
    )
    audit.check(
        "Seeded quality holds are active",
        all(hold.status == "ACTIVE" for hold in holds),
    )
    audit.check(
        "Quality holds reference the same batch as their nonconformance",
        all(
            hold.nonconformance_id in {
                item.id for item in nonconformances
            }
            and hold.production_batch_reference_id
            == next(
                item.production_batch_reference_id
                for item in nonconformances
                if item.id == hold.nonconformance_id
            )
            for hold in holds
        ),
    )

    # Employees and roles.
    employees = db.scalars(
        select(EmployeeProfile).where(
            EmployeeProfile.organization_id == organization_id,
            EmployeeProfile.employee_number.like("NS-EMP-%"),
        )
    ).all()

    audit.count(
        "Northstar employee profiles",
        len(employees),
        EXPECTED["employee_profiles"],
    )
    audit.check(
        "All seeded employees are active",
        all(employee.employment_status == "ACTIVE" for employee in employees),
    )
    audit.check(
        "Employee facility references are valid",
        all(
            employee.primary_facility_id in {
                facility.id for facility in facilities
            }
            for employee in employees
        ),
    )

    roles = db.scalars(
        select(Role).where(Role.organization_id == organization_id)
    ).all()
    role_codes = {role.code for role in roles}
    audit.check(
        "All eight Northstar AI MVP roles exist",
        EXPECTED_ROLE_CODES.issubset(role_codes),
        f"Missing: {sorted(EXPECTED_ROLE_CODES - role_codes)}",
    )

    # Verify the 528 BORs referenced by this dataset.
    bor_ids = set()

    for product in products:
        bor_ids.add(product.business_object_reference_id)
    for plan in plans:
        bor_ids.add(plan.business_object_reference_id)
    for batch in batches:
        bor_ids.add(batch.business_object_reference_id)
        bor_ids.add(batch.production_order_business_object_reference_id)
    for inspection in inspections:
        bor_ids.add(inspection.business_object_reference_id)
    for item in nonconformances:
        bor_ids.add(item.business_object_reference_id)
    for hold in holds:
        bor_ids.add(hold.business_object_reference_id)

    existing_bor_ids = set(
        db.scalars(
            select(BusinessObjectReference.id).where(
                BusinessObjectReference.organization_id == organization_id,
                BusinessObjectReference.id.in_(bor_ids),
            )
        ).all()
    ) if bor_ids else set()

    audit.count(
        "Referenced business-object references",
        len(existing_bor_ids),
        EXPECTED["business_object_references"],
    )
    audit.check(
        "All dataset records have their business-object references",
        existing_bor_ids == bor_ids,
        f"Missing references: {len(bor_ids - existing_bor_ids)}",
    )

    return audit


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--database",
        choices=("application", "test"),
        default="application",
        help="Database to audit; test uses the dedicated migration account.",
    )
    args = parser.parse_args()

    engine = None
    if args.database == "test":
        settings = get_settings()
        password = settings.migration_password.get_secret_value()
        if not password:
            raise RuntimeError("EF_MIGRATION_PASSWORD is required for the test database.")
        url = URL.create(
            "postgresql+psycopg",
            username=settings.migration_user,
            password=password,
            host=settings.database_host,
            port=settings.database_port,
            database=settings.database_testdb_name,
        )
        engine = create_engine(url, pool_pre_ping=True)
        db = Session(engine, autoflush=False, expire_on_commit=False)
    else:
        db = SessionLocal()

    try:
        # Must be the first statement in this transaction.
        db.execute(text("SET TRANSACTION READ ONLY"))
        if args.database == "test":
            database = db.execute(text("SELECT current_database()")).scalar_one()
            user = db.execute(text("SELECT current_user")).scalar_one()
            if (
                database != get_settings().database_testdb_name
                or database == get_settings().database_name
                or user != get_settings().migration_user
            ):
                raise RuntimeError("Read-only audit refused an unexpected test database.")

        print("\nNorthstar AI MVP — MQT Read-Only Audit")
        print("=====================================")

        audit = run_audit(db)

        print("\nAudit results")
        print("-------------")
        print(f"Passed: {audit.passed}")
        print(f"Failed: {audit.failed}")

        if audit.failed:
            print("\nRESULT: AUDIT FAILED — investigate failed checks.")
            return 1

        print("\nRESULT: ALL CHECKS PASSED")
        return 0

    except SQLAlchemyError as exc:
        print(f"\nAUDIT ERROR: {type(exc).__name__}: {exc}")
        return 1

    finally:
        db.rollback()
        db.close()
        if engine is not None:
            engine.dispose()
        print("Database transaction rolled back; no data was changed.")


if __name__ == "__main__":
    sys.exit(main())

