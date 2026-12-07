"""Seed an additive, isolated Stage 10 frontend scenario suite.

Creates nine synthetic NORTHSTAR samples in MIAMI using existing products,
inspection plans, and the already-governed NS-DARK-70 specification. It does
not create documents/COAs, alter specifications, grant permissions, reset
existing data, or run migrations.

Dry run performs no database connection. Writes require --apply and
EF_ALLOW_STAGE10_TEST_DB_MUTATIONS=1 and are restricted to DATABASE_TESTDB_NAME.

Run from backend:
    uv run python scripts/seed_stage10_frontend_scenarios.py
    EF_ALLOW_STAGE10_TEST_DB_MUTATIONS=1 uv run python scripts/seed_stage10_frontend_scenarios.py --apply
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
from enterprise_flow_ai_api.db.tenant_context import set_organization_context
from enterprise_flow_ai_api.models.mqt import (
    InspectionMeasurement,
    InspectionPlanReference,
    Nonconformance,
    ProductionBatchReference,
    ProductReference,
    QualityHold,
    QualityInspection,
)
from enterprise_flow_ai_api.models.platform.business_object_reference import BusinessObjectReference
from enterprise_flow_ai_api.models.platform.facility import Facility
from enterprise_flow_ai_api.models.platform.organization import Organization
from enterprise_flow_ai_api.services.mqt.customer_specification_service import (
    resolve_northstar_product_specification,
)
from enterprise_flow_ai_api.services.mqt.quality_inspection_service import (
    MeasurementInput,
    record_inspection_measurement,
    start_quality_inspection,
)

ORG_CODE = "NORTHSTAR"
FACILITY_CODE = "MIAMI"
DATASET = "NORTHSTAR_STAGE10_FRONTEND_SCENARIOS_V1"
NAMESPACE = uuid5(NAMESPACE_URL, f"enterprise-flow-ai:{DATASET}")
FIRST_BATCH_SEQUENCE = 310
SYNTHETIC_NOTICE = (
    "Synthetic portfolio test data only. Not a real production batch, "
    "customer specification, regulatory limit, or manufacturing result."
)
SAMPLE_AT = datetime(2026, 1, 9, 16, 0, tzinfo=UTC)
PRODUCTION_STARTED_AT = datetime(2026, 1, 9, 7, 0, tzinfo=UTC)
PRODUCTION_COMPLETED_AT = datetime(2026, 1, 9, 15, 0, tzinfo=UTC)

TESTS = (
    {"code": "MOISTURE_PCT", "name": "Moisture", "unit": "PCT", "minimum": Decimal("0"), "maximum": Decimal("2.5"), "normal": Decimal("1.2"), "failure": Decimal("3.0")},
    {"code": "PARTICLE_SIZE", "name": "Particle Size", "unit": "UM", "minimum": Decimal("15"), "maximum": Decimal("35"), "normal": Decimal("25"), "failure": Decimal("42")},
    {"code": "VISCOSITY", "name": "Viscosity", "unit": "CP", "minimum": Decimal("1200"), "maximum": Decimal("1800"), "normal": Decimal("1500"), "failure": Decimal("1950")},
    {"code": "COLOR_VALUE", "name": "Color Value", "unit": "PT", "minimum": Decimal("40"), "maximum": Decimal("60"), "normal": Decimal("50"), "failure": Decimal("68")},
)

CASES = (
    {"key": "PASS_NORMAL", "product": "NS-DARK-70", "outcome": "PASSED", "mode": "NORMAL", "failed_code": None},
    {"key": "FAIL_MOISTURE", "product": "NS-DARK-70", "outcome": "FAILED", "mode": "FAIL", "failed_code": "MOISTURE_PCT"},
    {"key": "FAIL_PARTICLE_SIZE", "product": "NS-DARK-70", "outcome": "FAILED", "mode": "FAIL", "failed_code": "PARTICLE_SIZE"},
    {"key": "FAIL_VISCOSITY", "product": "NS-DARK-70", "outcome": "FAILED", "mode": "FAIL", "failed_code": "VISCOSITY"},
    {"key": "FAIL_COLOR_VALUE", "product": "NS-DARK-70", "outcome": "FAILED", "mode": "FAIL", "failed_code": "COLOR_VALUE"},
    {"key": "INCOMPLETE_MISSING_COLOR", "product": "NS-DARK-70", "outcome": "IN_PROGRESS", "mode": "INCOMPLETE", "failed_code": None},
    {"key": "PASS_BOUNDARY_MIN", "product": "NS-DARK-70", "outcome": "PASSED", "mode": "MINIMUM", "failed_code": None},
    {"key": "PASS_BOUNDARY_MAX", "product": "NS-DARK-70", "outcome": "PASSED", "mode": "MAXIMUM", "failed_code": None},
    {"key": "INSUFFICIENT_SPEC_NS_CHIPS", "product": "NS-CHIPS", "outcome": "PASSED", "mode": "NORMAL", "failed_code": None},
)


def stable_id(label: str):
    return uuid5(NAMESPACE, label)


def database_target():
    settings = get_settings()
    password = settings.database_password.get_secret_value()
    expected_database = settings.database_testdb_name.strip()
    if not password:
        raise RuntimeError("EF_APP_PASSWORD is required.")
    if not expected_database or expected_database == settings.database_name:
        raise RuntimeError("DATABASE_TESTDB_NAME must be configured and differ from DATABASE_NAME.")
    url = URL.create(
        "postgresql+psycopg",
        username=settings.database_user,
        password=password,
        host=settings.database_host,
        port=settings.database_port,
        database=expected_database,
    )
    engine = create_engine(url, pool_pre_ping=True)
    try:
        with engine.connect() as connection:
            actual_database = connection.execute(text("SELECT current_database()")).scalar_one()
            actual_user = connection.execute(text("SELECT current_user")).scalar_one()
            read_only = connection.execute(text("SHOW transaction_read_only")).scalar_one()
    finally:
        engine.dispose()
    if actual_database != expected_database or actual_user != settings.database_user or read_only != "off":
        raise RuntimeError("Database safety check failed; refusing synthetic writes.")
    return url, actual_database, actual_user


def eligible_memberships(db: Session, organization_id, facility_id):
    return db.execute(
        text(
            """
            SELECT DISTINCT om.id AS membership_id, u.email
            FROM identity.organization_memberships om
            JOIN identity.users u ON u.id = om.user_id
            JOIN identity.user_role_assignments ura
              ON ura.organization_id = om.organization_id AND ura.membership_id = om.id
            JOIN identity.roles r
              ON r.organization_id = ura.organization_id AND r.id = ura.role_id
            JOIN identity.role_permissions rp
              ON rp.organization_id = r.organization_id AND rp.role_id = r.id
            JOIN identity.permissions p ON p.id = rp.permission_id
            WHERE om.organization_id = :organization_id
              AND om.status = 'ACTIVE' AND om.user_id IS NOT NULL
              AND om.service_principal_id IS NULL
              AND ura.status = 'ACTIVE' AND r.status = 'ACTIVE' AND p.status = 'ACTIVE'
              AND p.code = 'quality.inspections.read'
              AND (ura.facility_id IS NULL OR ura.facility_id = :facility_id)
            ORDER BY u.email
            """
        ),
        {"organization_id": organization_id, "facility_id": facility_id},
    ).mappings().all()


def resolve_membership(db, organization_id, facility_id, requested_id):
    candidates = eligible_memberships(db, organization_id, facility_id)
    if requested_id:
        matches = [row for row in candidates if str(row["membership_id"]) == requested_id]
        if len(matches) == 1:
            return matches[0]
        raise RuntimeError("Requested membership is not an active human MIAMI member with quality.inspections.read.")
    if len(candidates) != 1:
        eligible = ", ".join(f'{row["membership_id"]} ({row["email"]})' for row in candidates) or "none"
        raise RuntimeError(f"Specify --membership-id; eligible MIAMI memberships: {eligible}")
    return candidates[0]


def object_reference(db, organization_id, object_type, external_id):
    existing = db.scalar(
        select(BusinessObjectReference).where(
            BusinessObjectReference.organization_id == organization_id,
            BusinessObjectReference.source_system_code == "ENTERPRISE_FLOW_AI",
            BusinessObjectReference.object_type_code == object_type,
            BusinessObjectReference.external_record_id == external_id,
        )
    )
    if existing:
        raise RuntimeError(f"Reference {object_type}/{external_id} already exists; refusing to reuse unrelated data.")
    row = BusinessObjectReference(
        id=stable_id(f"bor:{object_type}:{external_id}"),
        organization_id=organization_id,
        source_system_code="ENTERPRISE_FLOW_AI",
        object_type_code=object_type,
        external_record_id=external_id,
    )
    db.add(row)
    db.flush()
    return row


def verify_specifications(db, organization_id, products):
    effective_on = SAMPLE_AT.date()
    dark = resolve_northstar_product_specification(
        db, organization_id=organization_id, product_code="NS-DARK-70", effective_on=effective_on
    )
    if dark.specification is None or len(dark.requirements) != 4:
        raise RuntimeError("The currently governed NS-DARK-70 specification must resolve with four requirements.")
    chips = resolve_northstar_product_specification(
        db, organization_id=organization_id, product_code="NS-CHIPS", effective_on=effective_on
    )
    if chips.specification is None or len(chips.requirements) != 0:
        raise RuntimeError("NS-CHIPS must resolve to its approved specification with zero structured requirements.")
    if set(products) != {"NS-DARK-70", "NS-CHIPS"}:
        raise RuntimeError("Unexpected products in Stage 10 scenario suite.")
    print("Verified governed NS-DARK-70 specification (4 requirements) and NS-CHIPS approved specification (0 requirements).")


def scenario_values(case):
    mode = case["mode"]
    values = {}
    for test in TESTS:
        if mode == "MINIMUM":
            value = test["minimum"]
        elif mode == "MAXIMUM":
            value = test["maximum"]
        elif mode == "FAIL" and test["code"] == case["failed_code"]:
            value = test["failure"]
        else:
            value = test["normal"]
        values[test["code"]] = value
    ordered = list(TESTS)
    if mode == "FAIL":
        ordered = [test for test in TESTS if test["code"] != case["failed_code"]]
        ordered.append(next(test for test in TESTS if test["code"] == case["failed_code"]))
    if mode == "INCOMPLETE":
        ordered = list(TESTS[:-1])
    return ordered, values


def create_case(db, organization_id, facility, product, plan, membership_id, case, index):
    batch_number = f"BAT-2026-{FIRST_BATCH_SEQUENCE + index:06d}"
    order_number = f"NS-PO-STAGE10-{FIRST_BATCH_SEQUENCE + index:06d}"
    batch_reference = object_reference(db, organization_id, "PRODUCTION_BATCH", batch_number)
    order_reference = object_reference(db, organization_id, "PRODUCTION_ORDER", order_number)
    batch = ProductionBatchReference(
        id=stable_id(f"batch:{batch_number}"),
        organization_id=organization_id,
        business_object_reference_id=batch_reference.id,
        product_reference_id=product.id,
        production_order_business_object_reference_id=order_reference.id,
        batch_number=batch_number,
        facility_id=facility.id,
        status="PRODUCTION_RELEASED",
        production_started_at=PRODUCTION_STARTED_AT,
        production_completed_at=PRODUCTION_COMPLETED_AT,
        formula_version_code="SYNTHETIC-FORMULA-1",
        formula_snapshot={"formula_code": f"SYNTHETIC-{case['product']}", "version": "1", "synthetic": True},
        packaging_configuration_code="SYNTHETIC-PACK-1",
        packaging_configuration_snapshot={"configuration": "Stage 10 synthetic test packaging", "synthetic": True},
        produced_quantity=Decimal("1000.000000"),
        unit_of_measure_code="KG",
        source_snapshot={
            "dataset": DATASET,
            "synthetic": True,
            "scenario": case["key"],
            "disclaimer": SYNTHETIC_NOTICE,
        },
    )
    db.add(batch)
    db.flush()

    started = start_quality_inspection(
        db,
        organization_id=organization_id,
        production_batch_reference_id=batch.id,
        inspection_plan_reference_id=plan.id,
        sampled_by_membership_id=membership_id,
        sampled_at=SAMPLE_AT + timedelta(minutes=index),
        sample_identifier=f"STAGE10-{case['key']}",
        source_snapshot={
            "dataset": DATASET,
            "synthetic": True,
            "scenario": case["key"],
            "disclaimer": SYNTHETIC_NOTICE,
        },
    )
    ordered_tests, values = scenario_values(case)
    for measurement_index, test in enumerate(ordered_tests, start=1):
        value = values[test["code"]]
        is_failure = case["mode"] == "FAIL" and test["code"] == case["failed_code"]
        record_inspection_measurement(
            db,
            organization_id=organization_id,
            quality_inspection_id=started.inspection_id,
            measurement=MeasurementInput(
                measurement_code=test["code"],
                measured_by_membership_id=membership_id,
                measured_at=SAMPLE_AT + timedelta(minutes=index, seconds=measurement_index * 30),
                numeric_value=value,
                unit_of_measure_code=test["unit"],
                source_snapshot={"dataset": DATASET, "synthetic": True, "disclaimer": SYNTHETIC_NOTICE},
            ),
            failure_description=(
                f"Synthetic {test['name']} result {value} {test['unit']} is outside "
                "the approved synthetic NS-DARK-70 range."
                if is_failure else None
            ),
        )
    db.flush()
    return batch, started.sample_number


def verify_case(db, organization_id, batch, case, sample_number):
    inspection = db.scalar(
        select(QualityInspection).where(
            QualityInspection.organization_id == organization_id,
            QualityInspection.production_batch_reference_id == batch.id,
        )
    )
    if inspection is None:
        raise RuntimeError(f"Missing inspection for {case['key']}.")
    reference = db.scalar(
        select(BusinessObjectReference).where(
            BusinessObjectReference.organization_id == organization_id,
            BusinessObjectReference.id == inspection.business_object_reference_id,
        )
    )
    measurements = db.scalars(
        select(InspectionMeasurement).where(
            InspectionMeasurement.organization_id == organization_id,
            InspectionMeasurement.quality_inspection_id == inspection.id,
        )
    ).all()
    nonconformance = db.scalar(
        select(Nonconformance).where(
            Nonconformance.organization_id == organization_id,
            Nonconformance.quality_inspection_id == inspection.id,
        )
    )
    hold = (
        db.scalar(select(QualityHold).where(
            QualityHold.organization_id == organization_id,
            QualityHold.nonconformance_id == nonconformance.id,
        ))
        if nonconformance else None
    )
    expected_count = 3 if case["mode"] == "INCOMPLETE" else 4
    if reference is None or reference.external_record_id != sample_number:
        raise RuntimeError(f"Sample reference mismatch for {case['key']}.")
    if inspection.status != case["outcome"] or len(measurements) != expected_count:
        raise RuntimeError(f"Unexpected inspection state or measurement count for {case['key']}.")
    if case["outcome"] == "FAILED":
        if nonconformance is None or nonconformance.status != "OPEN" or hold is None or hold.status != "ACTIVE":
            raise RuntimeError(f"Expected open nonconformance and active hold for {case['key']}.")
        failed = [row for row in measurements if row.result_code == "FAIL"]
        if len(failed) != 1 or failed[0].measurement_code != case["failed_code"]:
            raise RuntimeError(f"Expected only {case['failed_code']} to fail for {case['key']}.")
    elif nonconformance is not None or hold is not None:
        raise RuntimeError(f"Unexpected nonconformance/hold for {case['key']}.")
    return len(measurements)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Commit the synthetic scenario suite.")
    parser.add_argument("--membership-id", help="Existing active human MIAMI membership with quality.inspections.read.")
    args = parser.parse_args()

    settings = get_settings()
    target = settings.database_testdb_name.strip()
    if not target or target == settings.database_name:
        raise RuntimeError("A distinct DATABASE_TESTDB_NAME must be configured.")
    print(f"Target: {target}")
    print(f"Dataset: {DATASET}")
    print("Cases: " + ", ".join(case["key"] for case in CASES))
    if not args.apply:
        print("DRY RUN — no database connection, embedding call, or mutation performed.")
        print("To commit, set EF_ALLOW_STAGE10_TEST_DB_MUTATIONS=1 and pass --apply.")
        return 0
    if os.getenv("EF_ALLOW_STAGE10_TEST_DB_MUTATIONS") != "1":
        raise RuntimeError("Explicit opt-in required: EF_ALLOW_STAGE10_TEST_DB_MUTATIONS=1.")

    url, database, user = database_target()
    engine = create_engine(url, pool_pre_ping=True)
    try:
        with Session(engine, autoflush=False, expire_on_commit=False) as db:
            organization = db.scalar(select(Organization).where(Organization.code == ORG_CODE))
            if organization is None:
                raise RuntimeError(f"Organization {ORG_CODE} was not found.")
            set_organization_context(db, organization.id)
            facility = db.scalar(select(Facility).where(
                Facility.organization_id == organization.id,
                Facility.code == FACILITY_CODE,
                Facility.status == "ACTIVE",
            ))
            if facility is None:
                raise RuntimeError("Existing active MIAMI facility was not found.")

            products = {}
            plans = {}
            for product_code in sorted({case["product"] for case in CASES}):
                product = db.scalar(select(ProductReference).where(
                    ProductReference.organization_id == organization.id,
                    ProductReference.product_code == product_code,
                    ProductReference.status == "ACTIVE",
                ))
                if product is None:
                    raise RuntimeError(f"Existing active product {product_code} was not found.")
                plan = db.scalar(select(InspectionPlanReference).where(
                    InspectionPlanReference.organization_id == organization.id,
                    InspectionPlanReference.product_reference_id == product.id,
                    InspectionPlanReference.plan_code == f"NS-QC-{product_code}",
                    InspectionPlanReference.plan_version_code == "1.0",
                    InspectionPlanReference.status == "ACTIVE",
                ))
                if plan is None:
                    raise RuntimeError(f"Existing active inspection plan for {product_code} was not found.")
                products[product_code] = product
                plans[product_code] = plan

            verify_specifications(db, organization.id, products)
            membership = resolve_membership(db, organization.id, facility.id, args.membership_id)
            print(f"Authorized MIAMI membership: {membership['membership_id']} ({membership['email']})")

            batch_numbers = [
                f"BAT-2026-{FIRST_BATCH_SEQUENCE + i:06d}"
                for i in range(len(CASES))
            ]
            existing = db.scalars(select(ProductionBatchReference).where(
                ProductionBatchReference.organization_id == organization.id,
                ProductionBatchReference.batch_number.in_(batch_numbers),
            )).all()
            if existing:
                raise RuntimeError(
                    "At least one Stage 10 suite batch already exists. "
                    "This suite refuses partial repair or overwriting; inspect the existing dataset first."
                )

            # Fail fast on orphaned business-object references before creating anything.
            orphan = db.scalar(select(BusinessObjectReference.id).where(
                BusinessObjectReference.organization_id == organization.id,
                BusinessObjectReference.external_record_id.in_(
                    batch_numbers + [f"NS-PO-STAGE10-{FIRST_BATCH_SEQUENCE + i:06d}" for i in range(len(CASES))]
                ),
            ).limit(1))
            if orphan is not None:
                raise RuntimeError("A synthetic batch/order reference already exists without its batch; refusing writes.")

            created = []
            for index, case in enumerate(CASES):
                product = products[case["product"]]
                plan = plans[case["product"]]
                batch, sample_number = create_case(
                    db, organization.id, facility, product, plan,
                    membership["membership_id"], case, index,
                )
                count = verify_case(db, organization.id, batch, case, sample_number)
                created.append((case, batch, sample_number, count))

            db.commit()
            print(f"COMMITTED to {database} as {user}.")
            print(f"Created {len(created)} batches and {len(created)} samples.")
            for case, batch, sample_number, count in created:
                print(f"{case['key']}: {batch.batch_number} / {sample_number} / {case['outcome']} / {count} measurements")
            print("All rows are labelled synthetic; no COA documents are linked.")
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
