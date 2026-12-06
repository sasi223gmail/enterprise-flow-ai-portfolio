
"""Seed the deterministic Northstar AI MVP MQT dataset.

Dry-run by default. Pass --apply to commit the transaction.

Run from backend:
    uv run python scripts/seed_mqt_demo.py
    uv run python scripts/seed_mqt_demo.py --apply
"""

from __future__ import annotations

import argparse
import os
import sys
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import URL, create_engine, select, text
from sqlalchemy.orm import Session

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT / "src"))

from enterprise_flow_ai_api.core.config import get_settings
from enterprise_flow_ai_api.db.session import SessionLocal
from enterprise_flow_ai_api.models.identity.employee_profile import (
    EmployeeProfile,
)
from enterprise_flow_ai_api.models.identity.organization_membership import (
    OrganizationMembership,
)
from enterprise_flow_ai_api.models.identity.role import Role
from enterprise_flow_ai_api.models.mqt.inspection_plan_reference import (
    InspectionPlanReference,
)
from enterprise_flow_ai_api.models.mqt.mqt_references import (
    ProductionBatchReference,
    ProductReference,
)
from enterprise_flow_ai_api.models.platform.business_object_reference import (
    BusinessObjectReference,
)
from enterprise_flow_ai_api.models.platform.facility import Facility
from enterprise_flow_ai_api.models.platform.organization import Organization
from enterprise_flow_ai_api.services.mqt.quality_inspection_service import (
    MeasurementInput,
    record_inspection_measurement,
    start_quality_inspection,
)

ORG_CODE = "NORTHSTAR"
DATASET_ID = "NORTHSTAR_AI_MVP"
BATCH_YEAR = 2026
FIRST_BATCH_SEQUENCE = 125
BATCH_PREFIX = f"BAT-{BATCH_YEAR}-"
START_DATE = date(2025, 11, 1)
END_DATE = date(2026, 12, 2)
SEED_NAMESPACE = uuid5(
    NAMESPACE_URL,
    f"enterprise-flow-ai:{DATASET_ID}:v1",
)

FACILITY_DATA = (
    ("ATLANTA", "Northstar Chocolate Manufacturing Plant — Atlanta"),
    ("CHICAGO", "Northstar Chocolate Manufacturing Plant — Chicago"),
)

PRODUCT_DATA = (
    ("NS-DARK-70", "Dark Chocolate 70%", "KG"),
    ("NS-MILK-45", "Milk Chocolate 45%", "KG"),
    ("NS-WHITE", "White Chocolate", "KG"),
    ("NS-COCOA", "Cocoa Powder", "KG"),
    ("NS-COUVERTURE", "Dark Couverture", "KG"),
    ("NS-CHIPS", "Semi-Sweet Chocolate Chips", "KG"),
    ("NS-BLOCK", "Industrial Chocolate Blocks", "KG"),
    ("NS-DRINK", "Chocolate Beverage Base", "KG"),
)

TESTS = (
    {
        "code": "MOISTURE_PCT",
        "name": "Moisture",
        "uom": "PCT",
        "minimum": "0.0",
        "maximum": "2.5",
        "normal": "1.2",
        "failure": "3.2",
    },
    {
        "code": "PARTICLE_SIZE",
        "name": "Particle Size",
        "uom": "UM",
        "minimum": "15",
        "maximum": "35",
        "normal": "25",
        "failure": "42",
    },
    {
        "code": "VISCOSITY",
        "name": "Viscosity",
        "uom": "CP",
        "minimum": "1200",
        "maximum": "1800",
        "normal": "1500",
        "failure": "1950",
    },
    {
        "code": "COLOR_VALUE",
        "name": "Color Value",
        "uom": "PT",
        "minimum": "40",
        "maximum": "60",
        "normal": "50",
        "failure": "68",
    },
)

EMPLOYEES = (
    ("Evelyn", "Carter", "QUALITY", "Quality Director", "DAY"),
    ("Marcus", "Reed", "QUALITY", "Quality Manager", "DAY"),
    ("Priya", "Shah", "QUALITY", "Quality Supervisor", "DAY"),
    ("Daniel", "Brooks", "QUALITY", "Quality Supervisor", "NIGHT"),
    ("Sofia", "Martinez", "QUALITY", "Quality Engineer", "DAY"),
    ("Noah", "Bennett", "QUALITY", "Quality Engineer", "DAY"),
    ("Ava", "Thompson", "QUALITY", "Lab Technician", "DAY"),
    ("Liam", "Foster", "QUALITY", "Lab Technician", "NIGHT"),
    ("Mia", "Collins", "QUALITY", "Lab Technician", "DAY"),
    ("Ethan", "Parker", "QUALITY", "Lab Technician", "NIGHT"),
    ("Olivia", "Hayes", "PRODUCTION", "Production Manager", "DAY"),
    ("James", "Rivera", "PRODUCTION", "Production Supervisor", "DAY"),
    ("Amelia", "Ward", "PRODUCTION", "Production Supervisor", "NIGHT"),
    ("Lucas", "Cooper", "PRODUCTION", "Production Operator", "DAY"),
    ("Isabella", "Gray", "PRODUCTION", "Production Operator", "NIGHT"),
    ("Benjamin", "Price", "PRODUCTION", "Production Operator", "DAY"),
    ("Charlotte", "Bell", "OPERATIONS", "Plant Manager", "DAY"),
    ("Henry", "Adams", "OPERATIONS", "Operations Analyst", "DAY"),
    ("Harper", "Kelly", "WAREHOUSE", "Warehouse Supervisor", "DAY"),
    ("Alexander", "Cook", "WAREHOUSE", "Warehouse Associate", "NIGHT"),
    ("Ella", "Murphy", "MAINTENANCE", "Maintenance Manager", "DAY"),
    ("William", "Bailey", "MAINTENANCE", "Maintenance Technician", "DAY"),
    ("Grace", "Perry", "FINANCE", "Cost Analyst", "DAY"),
    ("Michael", "Long", "IT", "Business Systems Analyst", "DAY"),
    ("Chloe", "Ross", "REGULATORY", "Regulatory Specialist", "DAY"),
)

ROLE_DATA = (
    ("QUALITY_ANALYST", "Quality Analyst"),
    ("QUALITY_TECHNICIAN", "Quality Technician"),
    ("QUALITY_SUPERVISOR", "Quality Supervisor"),
    ("QUALITY_MANAGER", "Quality Manager"),
    ("PRODUCTION_SUPERVISOR", "Production Supervisor"),
    ("PLANT_MANAGER", "Plant Manager"),
    ("OPERATIONS_ANALYST", "Operations Analyst"),
    ("REGULATORY_VIEWER", "Regulatory Viewer"),
)


def stable_id(label: str):
    return uuid5(SEED_NAMESPACE, label)


def object_reference(
    db,
    organization_id,
    object_type: str,
    external_id: str,
):
    existing = db.scalar(
        select(BusinessObjectReference).where(
            BusinessObjectReference.organization_id == organization_id,
            BusinessObjectReference.source_system_code == "ENTERPRISE_FLOW_AI",
            BusinessObjectReference.object_type_code == object_type,
            BusinessObjectReference.external_record_id == external_id,
        )
    )
    if existing:
        return existing

    reference = BusinessObjectReference(
        id=stable_id(f"bor:{object_type}:{external_id}"),
        organization_id=organization_id,
        source_system_code="ENTERPRISE_FLOW_AI",
        object_type_code=object_type,
        external_record_id=external_id,
    )
    db.add(reference)
    db.flush()
    return reference


def date_for_batch(index: int) -> date:
    span = (END_DATE - START_DATE).days
    return START_DATE + timedelta(days=(span * index // 119))


def build_plan_snapshot() -> dict:
    return {
        "plan_name": "Northstar Finished Product Quality Inspection",
        "plan_version": "1.0",
        "requirements": [
            {
                "measurement_code": test["code"],
                "measurement_name": test["name"],
                "requirement_scope_code": "INTERNAL",
                "required": True,
                "unit_of_measure_code": test["uom"],
                "test_method_code": f"LAB-{test['code']}",
                "acceptance_criteria": {
                    "type": "NUMERIC_RANGE",
                    "minimum": test["minimum"],
                    "maximum": test["maximum"],
                    "inclusive": True,
                },
            }
            for test in TESTS
        ],
    }


def ensure_facilities(db, organization_id, existing_facility):
    facilities = [existing_facility]
    for code, name in FACILITY_DATA:
        facility = db.scalar(
            select(Facility).where(
                Facility.organization_id == organization_id,
                Facility.code == code,
            )
        )
        if facility is None:
            facility = Facility(
                id=stable_id(f"facility:{code}"),
                organization_id=organization_id,
                code=code,
                name=name,
                status="ACTIVE",
            )
            db.add(facility)
            db.flush()
        facilities.append(facility)
    return facilities


def ensure_products_and_plans(db, organization_id):
    products = []
    plans = []
    snapshot = build_plan_snapshot()

    for code, name, uom in PRODUCT_DATA:
        product = db.scalar(
            select(ProductReference).where(
                ProductReference.organization_id == organization_id,
                ProductReference.product_code == code,
            )
        )
        if product is None:
            bor = object_reference(
                db, organization_id, "PRODUCT", code
            )
            product = ProductReference(
                id=stable_id(f"product:{code}"),
                organization_id=organization_id,
                business_object_reference_id=bor.id,
                product_code=code,
                product_name=name,
                product_type_code="FINISHED_GOOD",
                status="ACTIVE",
                base_unit_of_measure_code=uom,
                source_snapshot={
                    "source": DATASET_ID,
                    "synthetic": True,
                },
            )
            db.add(product)
            db.flush()

        plan_code = f"NS-QC-{code}"
        plan = db.scalar(
            select(InspectionPlanReference).where(
                InspectionPlanReference.organization_id == organization_id,
                InspectionPlanReference.product_reference_id == product.id,
                InspectionPlanReference.plan_code == plan_code,
                InspectionPlanReference.plan_version_code == "1.0",
            )
        )
        if plan is None:
            bor = object_reference(
                db, organization_id, "INSPECTION_PLAN", plan_code
            )
            plan = InspectionPlanReference(
                id=stable_id(f"plan:{plan_code}:1.0"),
                organization_id=organization_id,
                business_object_reference_id=bor.id,
                product_reference_id=product.id,
                plan_code=plan_code,
                plan_version_code="1.0",
                status="ACTIVE",
                effective_from=START_DATE,
                effective_to=None,
                plan_snapshot=snapshot,
                source_snapshot={
                    "source": DATASET_ID,
                    "synthetic": True,
                },
            )
            db.add(plan)
            db.flush()

        products.append(product)
        plans.append(plan)

    return products, plans


def ensure_employees(db, organization_id, facilities):
    employees = []
    manager_id = stable_id("employee:001")

    for index, row in enumerate(EMPLOYEES, start=1):
        first, last, department, title, shift = row
        employee_number = f"NS-EMP-{index:03d}"

        employee = db.scalar(
            select(EmployeeProfile).where(
                EmployeeProfile.organization_id == organization_id,
                EmployeeProfile.employee_number == employee_number,
            )
        )
        if employee is None:
            facility = facilities[(index - 1) % len(facilities)]
            employee = EmployeeProfile(
                id=stable_id(f"employee:{index:03d}"),
                organization_id=organization_id,
                user_id=None,
                employee_number=employee_number,
                first_name=first,
                last_name=last,
                department_code=department,
                job_title=title,
                employment_status="ACTIVE",
                hire_date=date(2021, 1, 1) + timedelta(days=index * 37),
                termination_date=None,
                primary_facility_id=facility.id,
                manager_employee_id=(
                    None if index == 1 else manager_id
                ),
                shift_code=shift,
            )
            db.add(employee)
            db.flush()
        employees.append(employee)

    return employees


def ensure_roles(db, organization_id):
    created = 0
    for code, name in ROLE_DATA:
        role = db.scalar(
            select(Role).where(
                Role.organization_id == organization_id,
                Role.code == code,
            )
        )
        if role is None:
            db.add(
                Role(
                    id=stable_id(f"role:{code}"),
                    organization_id=organization_id,
                    code=code,
                    name=name,
                    description=f"Northstar AI MVP role: {name}",
                    status="ACTIVE",
                )
            )
            created += 1
    db.flush()
    return created


def ensure_batches(db, organization_id, facilities, products, plans):
    batches = []
    for index in range(120):
        batch_number = f"{BATCH_PREFIX}{index + FIRST_BATCH_SEQUENCE:06d}"
        existing = db.scalar(
            select(ProductionBatchReference).where(
                ProductionBatchReference.organization_id == organization_id,
                ProductionBatchReference.batch_number == batch_number,
            )
        )
        if existing:
            raise RuntimeError(
                f"Northstar AI MVP batch {batch_number} already exists. "
                "Refusing to create a partial or duplicate dataset."
            )

        product_index = index % len(products)
        product = products[product_index]
        plan = plans[product_index]
        facility = facilities[index % len(facilities)]
        production_date = date_for_batch(index)
        started_at = datetime(
            production_date.year,
            production_date.month,
            production_date.day,
            7 + (index % 3),
            0,
            tzinfo=UTC,
        )
        completed_at = started_at + timedelta(hours=8)

        batch_bor = object_reference(
            db, organization_id, "PRODUCTION_BATCH", batch_number
        )
        order_number = f"NS-PO-{index + 1:04d}"
        order_bor = object_reference(
            db, organization_id, "PRODUCTION_ORDER", order_number
        )

        batch = ProductionBatchReference(
            id=stable_id(f"batch:{batch_number}"),
            organization_id=organization_id,
            business_object_reference_id=batch_bor.id,
            product_reference_id=product.id,
            production_order_business_object_reference_id=order_bor.id,
            batch_number=batch_number,
            facility_id=facility.id,
            status="PRODUCTION_RELEASED",
            production_started_at=started_at,
            production_completed_at=completed_at,
            formula_version_code="FORMULA-1.0",
            formula_snapshot={
                "formula_code": f"FORM-{product.product_code}",
                "version": "1.0",
                "ingredients": [
                    {"ingredient": "Cocoa", "percentage": 42},
                    {"ingredient": "Sugar", "percentage": 38},
                    {"ingredient": "Cocoa Butter", "percentage": 20},
                ],
            },
            packaging_configuration_code="PACK-DEFAULT-1",
            packaging_configuration_snapshot={
                "configuration": "Standard finished-product packaging",
                "unit": "KG",
            },
            produced_quantity=Decimal("1000.000000"),
            unit_of_measure_code="KG",
            source_snapshot={
                "source": DATASET_ID,
                "synthetic": True,
                "production_order": order_number,
            },
        )
        db.add(batch)
        db.flush()
        batches.append((batch, plan, completed_at))

    return batches


def create_sample(
    db,
    organization_id,
    membership_id,
    batch,
    plan,
    sampled_at,
    sample_index,
    outcome,
):
    started = start_quality_inspection(
        db,
        organization_id=organization_id,
        production_batch_reference_id=batch.id,
        inspection_plan_reference_id=plan.id,
        sampled_by_membership_id=membership_id,
        sampled_at=sampled_at,
        sample_identifier=f"SMP-{batch.batch_number}-{sample_index:03d}",
        source_snapshot={
            "source": DATASET_ID,
            "synthetic": True,
            "scenario": outcome,
        },
    )

    for test_index, test in enumerate(TESTS):
        # Leave the final test unrecorded for the incomplete-evidence scenario.
        if outcome == "INCOMPLETE" and test_index == len(TESTS) - 1:
            break

        is_failure = outcome == "FAIL" and test_index == len(TESTS) - 1
        value = Decimal(test["failure"] if is_failure else test["normal"])
        measured_at = sampled_at + timedelta(minutes=10 * (test_index + 1))

        record_inspection_measurement(
            db,
            organization_id=organization_id,
            quality_inspection_id=started.inspection_id,
            measurement=MeasurementInput(
                measurement_code=test["code"],
                measured_by_membership_id=membership_id,
                measured_at=measured_at,
                numeric_value=value,
                unit_of_measure_code=test["uom"],
                source_snapshot={
                    "source": DATASET_ID,
                    "synthetic": True,
                },
            ),
            failure_description=(
                f"Synthetic result outside the approved range for {test['name']}."
                if is_failure
                else None
            ),
        )

    return started


def seed(db):
    organization = db.scalar(
        select(Organization).where(Organization.code == ORG_CODE)
    )
    if organization is None:
        raise RuntimeError(f"Organization {ORG_CODE} was not found.")

    membership = db.scalar(
        select(OrganizationMembership).where(
            OrganizationMembership.organization_id == organization.id,
            OrganizationMembership.status == "ACTIVE",
            OrganizationMembership.user_id.is_not(None),
            OrganizationMembership.service_principal_id.is_(None),
        )
    )
    if membership is None:
        raise RuntimeError("No active Northstar membership was found.")

    miami = db.scalar(
        select(Facility).where(
            Facility.organization_id == organization.id,
            Facility.code == "MIAMI",
        )
    )
    if miami is None:
        raise RuntimeError("Existing Miami facility was not found.")

    existing_demo_batches = db.scalar(
        select(ProductionBatchReference.id)
        .where(
            ProductionBatchReference.organization_id == organization.id,
            ProductionBatchReference.batch_number.like(f"{BATCH_PREFIX}%"),
        )
        .limit(1)
    )
    if existing_demo_batches is not None:
        raise RuntimeError(
            "Northstar AI MVP batches already exist. "
            "This seed intentionally refuses to duplicate or partially repair the dataset."
        )

    facilities = ensure_facilities(db, organization.id, miami)
    products, plans = ensure_products_and_plans(db, organization.id)
    employees = ensure_employees(db, organization.id, facilities)
    roles_created = ensure_roles(db, organization.id)
    batches = ensure_batches(
        db, organization.id, facilities, products, plans
    )

    samples_created = 0
    measurements_expected = 0
    scenario_counts = {"PASS": 0, "FAIL": 0, "INCOMPLETE": 0}

    for index, (batch, plan, completed_at) in enumerate(batches):
        first_sample_at = completed_at + timedelta(hours=1)
        create_sample(
            db,
            organization.id,
            membership.id,
            batch,
            plan,
            first_sample_at,
            1,
            "PASS",
        )
        samples_created += 1
        measurements_expected += 4
        scenario_counts["PASS"] += 1

        # The second sample is deliberately varied for the MVP dataset.
        if index % 10 == 0:
            outcome = "INCOMPLETE"
        elif index % 7 == 0:
            outcome = "FAIL"
        else:
            outcome = "PASS"

        second_sample_at = first_sample_at + timedelta(hours=2)
        create_sample(
            db,
            organization.id,
            membership.id,
            batch,
            plan,
            second_sample_at,
            2,
            outcome,
        )
        samples_created += 1
        scenario_counts[outcome] += 1
        measurements_expected += 3 if outcome == "INCOMPLETE" else 4

    return {
        "organization": organization.name,
        "facilities": len(facilities),
        "products": len(products),
        "inspection_plans": len(plans),
        "production_batches": len(batches),
        "quality_samples": samples_created,
        "expected_measurements": measurements_expected,
        "employee_profiles": len(employees),
        "new_roles": roles_created,
        "sample_scenarios": scenario_counts,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--database",
        choices=("application", "test"),
        default="application",
        help="Target database. Test is isolated and requires an explicit mutation opt-in.",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Commit the seed data. Without this flag, all changes are rolled back.",
    )
    args = parser.parse_args()

    engine = None
    if args.database == "test":
        settings = get_settings()
        if args.apply and os.getenv("EF_ALLOW_STAGE9_TEST_DB_MUTATIONS") != "1":
            raise RuntimeError(
                "Test database writes require EF_ALLOW_STAGE9_TEST_DB_MUTATIONS=1."
            )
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
        with engine.connect() as connection:
            database_name = connection.execute(
                text("SELECT current_database()")
            ).scalar_one()
            database_user = connection.execute(
                text("SELECT current_user")
            ).scalar_one()
        if (
            database_name != settings.database_testdb_name
            or database_name == settings.database_name
            or database_user != settings.migration_user
        ):
            engine.dispose()
            raise RuntimeError("Refusing an unexpected test database or database user.")
        db = Session(engine, autoflush=False, expire_on_commit=False)
        print(f"Target database: {database_name} as {database_user}")
    else:
        db = SessionLocal()
        print(f"Target database: {get_settings().database_name} (application)")

    try:
        summary = seed(db)

        print("\nNorthstar AI MVP MQT seed summary")
        print("--------------------------------")
        for key, value in summary.items():
            print(f"{key}: {value}")

        if args.apply:
            db.commit()
            print("\nCOMMITTED: Northstar AI MVP data was saved.")
        else:
            db.rollback()
            print("\nDRY RUN: transaction rolled back; no data was saved.")
            print("Review the summary, then rerun with --apply to commit.")

    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    main()
