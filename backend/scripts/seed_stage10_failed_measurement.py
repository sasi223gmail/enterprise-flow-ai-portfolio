"""Create one isolated Stage 10 failed-measurement scenario for NORTHSTAR.

The script reuses the existing approved synthetic NS-DARK-70 specification,
product, inspection plan, MIAMI facility, and an already-authorized human
membership. It creates only a dedicated synthetic production batch, sample,
measurements, and the nonconformance/quality hold produced by the application
service. No permissions, specifications, documents, migrations, or existing
seed rows are changed.

Dry run is the default and performs no database connection. Writes are limited
to DATABASE_TESTDB_NAME and require --apply plus
EF_ALLOW_STAGE10_TEST_DB_MUTATIONS=1.

Run from backend:
    uv run python scripts/seed_stage10_failed_measurement.py
    uv run python scripts/seed_stage10_failed_measurement.py --membership-id <MIAMI_MEMBERSHIP_UUID>
    EF_ALLOW_STAGE10_TEST_DB_MUTATIONS=1 uv run python scripts/seed_stage10_failed_measurement.py --apply --membership-id <MIAMI_MEMBERSHIP_UUID>
"""

from __future__ import annotations

import argparse
import os
import sys
from datetime import UTC, datetime, timedelta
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
from enterprise_flow_ai_api.models.mqt.customer_quality_specification import (
    CustomerQualitySpecification,
    CustomerQualitySpecificationRequirement,
)
from enterprise_flow_ai_api.models.platform.business_object_reference import BusinessObjectReference
from enterprise_flow_ai_api.models.platform.facility import Facility
from enterprise_flow_ai_api.models.platform.organization import Organization
from enterprise_flow_ai_api.services.mqt.quality_inspection_service import (
    MeasurementInput,
    record_inspection_measurement,
    start_quality_inspection,
)

ORG_CODE = "NORTHSTAR"
FACILITY_CODE = "MIAMI"
PRODUCT_CODE = "NS-DARK-70"
SPEC_NUMBER = "NS-DARK-70-SPEC-001"
BATCH_NUMBER = "BAT-2026-000300"
PRODUCTION_ORDER_NUMBER = "NS-PO-STAGE10-000300"
SAMPLED_AT = datetime(2026, 1, 9, 16, 0, tzinfo=UTC)
PRODUCTION_STARTED_AT = datetime(2026, 1, 9, 7, 0, tzinfo=UTC)
PRODUCTION_COMPLETED_AT = datetime(2026, 1, 9, 15, 0, tzinfo=UTC)
DATASET = "NORTHSTAR_STAGE10_FAILED_MEASUREMENT_V1"
NAMESPACE = uuid5(NAMESPACE_URL, f"enterprise-flow-ai:{DATASET}")
SYNTHETIC_NOTICE = (
    "Synthetic portfolio test data only. Not a real production batch, "
    "customer specification, regulatory limit, or manufacturing result."
)
TESTS = (
    {
        "code": "MOISTURE_PCT",
        "name": "Moisture",
        "value": Decimal("1.2"),
        "unit": "PCT",
        "method": "LAB-MOISTURE_PCT",
        "expected": "PASS",
    },
    {
        "code": "PARTICLE_SIZE",
        "name": "Particle Size",
        "value": Decimal("25"),
        "unit": "UM",
        "method": "LAB-PARTICLE_SIZE",
        "expected": "PASS",
    },
    {
        "code": "VISCOSITY",
        "name": "Viscosity",
        "value": Decimal("1500"),
        "unit": "CP",
        "method": "LAB-VISCOSITY",
        "expected": "PASS",
    },
    {
        "code": "COLOR_VALUE",
        "name": "Color Value",
        "value": Decimal("68"),
        "unit": "PT",
        "method": "LAB-COLOR_VALUE",
        "expected": "FAIL",
    },
)
EXPECTED_LIMITS = {
    "MOISTURE_PCT": (Decimal("0"), Decimal("2.5"), "PCT"),
    "PARTICLE_SIZE": (Decimal("15"), Decimal("35"), "UM"),
    "VISCOSITY": (Decimal("1200"), Decimal("1800"), "CP"),
    "COLOR_VALUE": (Decimal("40"), Decimal("60"), "PT"),
}


def stable_id(label: str):
    return uuid5(NAMESPACE, label)


def database_target():
    settings = get_settings()
    password = settings.database_password.get_secret_value()
    if not password:
        raise RuntimeError("EF_APP_PASSWORD is required.")
    expected_database = settings.database_testdb_name.strip()
    if not expected_database:
        raise RuntimeError("DATABASE_TESTDB_NAME must be configured.")
    if expected_database == settings.database_name:
        raise RuntimeError(
            "Refusing the development database: DATABASE_TESTDB_NAME must differ from DATABASE_NAME."
        )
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
    if actual_database != expected_database:
        raise RuntimeError(f"Refusing database {actual_database!r}; expected {expected_database!r}.")
    if actual_user != settings.database_user:
        raise RuntimeError("Refusing unexpected database user.")
    if read_only != "off":
        raise RuntimeError("Configured test database is read-only.")
    return url, actual_database, actual_user


def eligible_memberships(db: Session, organization_id, facility_id):
    return db.execute(
        text(
            """
            SELECT DISTINCT
                om.id AS membership_id,
                u.email
            FROM identity.organization_memberships om
            JOIN identity.users u
              ON u.id = om.user_id
            JOIN identity.user_role_assignments ura
              ON ura.organization_id = om.organization_id
             AND ura.membership_id = om.id
            JOIN identity.roles r
              ON r.organization_id = ura.organization_id
             AND r.id = ura.role_id
            JOIN identity.role_permissions rp
              ON rp.organization_id = r.organization_id
             AND rp.role_id = r.id
            JOIN identity.permissions p
              ON p.id = rp.permission_id
            WHERE om.organization_id = :organization_id
              AND om.status = 'ACTIVE'
              AND om.user_id IS NOT NULL
              AND om.service_principal_id IS NULL
              AND ura.status = 'ACTIVE'
              AND r.status = 'ACTIVE'
              AND p.status = 'ACTIVE'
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
        selected = [row for row in candidates if str(row["membership_id"]) == requested_id]
        if len(selected) != 1:
            raise RuntimeError(
                f"Membership {requested_id} is not an active human MIAMI membership "
                "with quality.inspections.read. No access was granted."
            )
        return selected[0]
    if len(candidates) != 1:
        choices = ", ".join(
            f'{row["membership_id"]} ({row["email"]})' for row in candidates
        ) or "none"
        raise RuntimeError(
            "Could not safely select one MIAMI-authorized human membership. "
            f"Eligible memberships: {choices}. Rerun with --membership-id."
        )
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
        return existing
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


def verify_approved_specification(db, organization_id, product):
    spec = db.scalar(
        select(CustomerQualitySpecification).where(
            CustomerQualitySpecification.organization_id == organization_id,
            CustomerQualitySpecification.product_reference_id == product.id,
            CustomerQualitySpecification.specification_number == SPEC_NUMBER,
            CustomerQualitySpecification.status == "APPROVED",
            CustomerQualitySpecification.effective_from <= SAMPLED_AT.date(),
            (
                CustomerQualitySpecification.effective_to.is_(None)
                | (CustomerQualitySpecification.effective_to >= SAMPLED_AT.date())
            ),
        )
    )
    if spec is None:
        raise RuntimeError(
            f"Approved {SPEC_NUMBER} is not effective on {SAMPLED_AT.date()}."
        )
    rows = db.scalars(
        select(CustomerQualitySpecificationRequirement).where(
            CustomerQualitySpecificationRequirement.organization_id == organization_id,
            CustomerQualitySpecificationRequirement.specification_id == spec.id,
        )
    ).all()
    actual = {
        row.requirement_code: (
            row.minimum_value,
            row.maximum_value,
            row.unit_of_measure_code,
        )
        for row in rows
    }
    if actual != EXPECTED_LIMITS:
        raise RuntimeError(
            f"{SPEC_NUMBER} requirement rows differ from the expected synthetic criteria; "
            "refusing to create a misleading test sample."
        )
    print(f"Verified approved specification {SPEC_NUMBER}: {len(rows)} structured requirements.")


def verify_plan(plan):
    if plan.status != "ACTIVE":
        raise RuntimeError("NS-DARK-70 inspection plan is not ACTIVE.")
    if plan.effective_from and SAMPLED_AT.date() < plan.effective_from:
        raise RuntimeError("Inspection plan is not effective on the synthetic sample date.")
    if plan.effective_to and SAMPLED_AT.date() > plan.effective_to:
        raise RuntimeError("Inspection plan has expired for the synthetic sample date.")
    requirements = {
        row.get("measurement_code"): row
        for row in (plan.plan_snapshot or {}).get("requirements", [])
    }
    if set(requirements) != set(EXPECTED_LIMITS):
        raise RuntimeError("Inspection plan does not contain the four expected test codes.")
    for code, (minimum, maximum, unit) in EXPECTED_LIMITS.items():
        row = requirements[code]
        criteria = row.get("acceptance_criteria") or {}
        if (
            criteria.get("type") != "NUMERIC_RANGE"
            or Decimal(str(criteria.get("minimum"))) != minimum
            or Decimal(str(criteria.get("maximum"))) != maximum
            or row.get("unit_of_measure_code") != unit
        ):
            raise RuntimeError(f"Inspection plan criteria do not match approved synthetic spec for {code}.")


def verify_existing_scenario(db, organization_id, batch, product, facility):
    if (
        batch.product_reference_id != product.id
        or batch.facility_id != facility.id
        or batch.status != "PRODUCTION_RELEASED"
    ):
        raise RuntimeError("Existing synthetic batch has unexpected product, facility, or status.")
    if (batch.source_snapshot or {}).get("dataset") != DATASET:
        raise RuntimeError(
            f"{BATCH_NUMBER} already exists but is not owned by this synthetic scenario; refusing changes."
        )
    inspections = db.scalars(
        select(QualityInspection).where(
            QualityInspection.organization_id == organization_id,
            QualityInspection.production_batch_reference_id == batch.id,
        )
    ).all()
    if len(inspections) != 1:
        raise RuntimeError("Existing synthetic batch does not have exactly one sample; refusing repair.")
    inspection = inspections[0]
    reference = db.scalar(
        select(BusinessObjectReference).where(
            BusinessObjectReference.organization_id == organization_id,
            BusinessObjectReference.id == inspection.business_object_reference_id,
            BusinessObjectReference.object_type_code == "QUALITY_INSPECTION",
        )
    )
    measurements = db.scalars(
        select(InspectionMeasurement).where(
            InspectionMeasurement.organization_id == organization_id,
            InspectionMeasurement.quality_inspection_id == inspection.id,
        ).order_by(InspectionMeasurement.measurement_sequence)
    ).all()
    actual = {
        row.measurement_code: (row.result_value_numeric, row.unit_of_measure_code, row.result_code)
        for row in measurements
    }
    expected = {
        row["code"]: (row["value"], row["unit"], row["expected"])
        for row in TESTS
    }
    nonconformance = db.scalar(
        select(Nonconformance).where(
            Nonconformance.organization_id == organization_id,
            Nonconformance.quality_inspection_id == inspection.id,
        )
    )
    hold = db.scalar(
        select(QualityHold).where(
            QualityHold.organization_id == organization_id,
            QualityHold.production_batch_reference_id == batch.id,
            QualityHold.status == "ACTIVE",
        )
    )
    if (
        reference is None
        or reference.external_record_id != f"SMP-{BATCH_NUMBER}-001"
        or inspection.status != "FAILED"
        or inspection.sample_identifier != "STAGE10-SYNTHETIC-FAILED-COLOR"
        or (inspection.source_snapshot or {}).get("dataset") != DATASET
        or actual != expected
        or nonconformance is None
        or hold is None
    ):
        raise RuntimeError("Existing synthetic batch/sample differs from the expected scenario; refusing repair.")
    print(f"UNCHANGED verified scenario: {reference.external_record_id}")
    print("Four measurements verified (three PASS, COLOR_VALUE 68 PT FAIL).")
    print(f"Nonconformance: {nonconformance.nonconformance_number}; active hold: {hold.hold_number}.")


def create_scenario(db, organization_id, product, facility, plan, membership):
    batch_bor = object_reference(db, organization_id, "PRODUCTION_BATCH", BATCH_NUMBER)
    order_bor = object_reference(db, organization_id, "PRODUCTION_ORDER", PRODUCTION_ORDER_NUMBER)
    batch = ProductionBatchReference(
        id=stable_id(f"batch:{BATCH_NUMBER}"),
        organization_id=organization_id,
        business_object_reference_id=batch_bor.id,
        product_reference_id=product.id,
        production_order_business_object_reference_id=order_bor.id,
        batch_number=BATCH_NUMBER,
        facility_id=facility.id,
        status="PRODUCTION_RELEASED",
        production_started_at=PRODUCTION_STARTED_AT,
        production_completed_at=PRODUCTION_COMPLETED_AT,
        formula_version_code="SYNTHETIC-FORMULA-1",
        formula_snapshot={
            "formula_code": "SYNTHETIC-NS-DARK-70",
            "version": "1",
            "ingredients": [
                {"ingredient": "Cocoa", "percentage": 70},
                {"ingredient": "Sugar", "percentage": 20},
                {"ingredient": "Cocoa Butter", "percentage": 10},
            ],
            "synthetic": True,
        },
        packaging_configuration_code="SYNTHETIC-PACK-1",
        packaging_configuration_snapshot={
            "configuration": "Synthetic Stage 10 test packaging",
            "unit": "KG",
            "synthetic": True,
        },
        produced_quantity=Decimal("1000.000000"),
        unit_of_measure_code="KG",
        source_snapshot={
            "dataset": DATASET,
            "synthetic": True,
            "scenario": "ONE_FAILED_COLOR_VALUE_MEASUREMENT",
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
        sampled_by_membership_id=membership["membership_id"],
        sampled_at=SAMPLED_AT,
        sample_identifier="STAGE10-SYNTHETIC-FAILED-COLOR",
        source_snapshot={
            "dataset": DATASET,
            "synthetic": True,
            "scenario": "ONE_FAILED_COLOR_VALUE_MEASUREMENT",
            "disclaimer": SYNTHETIC_NOTICE,
        },
    )
    print(f"Created batch {BATCH_NUMBER} at {FACILITY_CODE} for {PRODUCT_CODE}.")
    print(f"Created sample {started.sample_number}.")

    for index, test in enumerate(TESTS, start=1):
        measured_at = SAMPLED_AT + timedelta(minutes=index * 10)
        is_failure = test["expected"] == "FAIL"
        result = record_inspection_measurement(
            db,
            organization_id=organization_id,
            quality_inspection_id=started.inspection_id,
            measurement=MeasurementInput(
                measurement_code=test["code"],
                measured_by_membership_id=membership["membership_id"],
                measured_at=measured_at,
                numeric_value=test["value"],
                unit_of_measure_code=test["unit"],
                source_snapshot={
                    "dataset": DATASET,
                    "synthetic": True,
                    "disclaimer": SYNTHETIC_NOTICE,
                },
            ),
            failure_description=(
                "Synthetic Stage 10 test result: Color Value 68 PT exceeds "
                "the synthetic NS-DARK-70 specification maximum of 60 PT. "
                "This is fabricated test data, not a real manufacturing result."
                if is_failure
                else None
            ),
        )
        print(
            f"  {test['code']}: {test['value']} {test['unit']} -> "
            f"{result.result_code}"
        )
    db.flush()

    verify_existing_scenario(db, organization_id, batch, product, facility)
    return started.sample_number


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Commit synthetic rows to the configured test database.")
    parser.add_argument("--membership-id", help="Existing active MIAMI human membership with quality.inspections.read.")
    args = parser.parse_args()

    settings = get_settings()
    target = settings.database_testdb_name.strip()
    if not target or target == settings.database_name:
        raise RuntimeError("A distinct DATABASE_TESTDB_NAME must be configured.")
    print(f"Target: {target}")
    print(f"Scenario: {BATCH_NUMBER} / {PRODUCT_CODE} / {FACILITY_CODE}")
    print(f"Effective sample date: {SAMPLED_AT.date()}")
    print("Measurements: Moisture 1.2 PCT PASS; Particle Size 25 UM PASS; "
          "Viscosity 1500 CP PASS; Color Value 68 PT FAIL.")
    if not args.apply:
        print("DRY RUN — no database connection or mutation performed.")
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

            product = db.scalar(
                select(ProductReference).where(
                    ProductReference.organization_id == organization.id,
                    ProductReference.product_code == PRODUCT_CODE,
                    ProductReference.status == "ACTIVE",
                )
            )
            facility = db.scalar(
                select(Facility).where(
                    Facility.organization_id == organization.id,
                    Facility.code == FACILITY_CODE,
                    Facility.status == "ACTIVE",
                )
            )
            plan = db.scalar(
                select(InspectionPlanReference).where(
                    InspectionPlanReference.organization_id == organization.id,
                    InspectionPlanReference.plan_code == f"NS-QC-{PRODUCT_CODE}",
                    InspectionPlanReference.plan_version_code == "1.0",
                    InspectionPlanReference.status == "ACTIVE",
                )
            )
            if product is None or facility is None or plan is None:
                raise RuntimeError("Required existing NS-DARK-70 product, MIAMI facility, or inspection plan is missing.")
            if plan.product_reference_id != product.id:
                raise RuntimeError("Inspection plan is not linked to NS-DARK-70.")

            verify_approved_specification(db, organization.id, product)
            verify_plan(plan)
            membership = resolve_membership(
                db, organization.id, facility.id, args.membership_id
            )
            print(f"Authorized membership: {membership['membership_id']} ({membership['email']})")

            existing = db.scalar(
                select(ProductionBatchReference).where(
                    ProductionBatchReference.organization_id == organization.id,
                    ProductionBatchReference.batch_number == BATCH_NUMBER,
                )
            )
            if existing is not None:
                verify_existing_scenario(db, organization.id, existing, product, facility)
                db.rollback()
                print("No rows changed; existing synthetic scenario was already complete.")
                return 0

            # Refuse orphaned references that could otherwise make a partial seed.
            orphan = db.scalar(
                select(BusinessObjectReference.id).where(
                    BusinessObjectReference.organization_id == organization.id,
                    BusinessObjectReference.source_system_code == "ENTERPRISE_FLOW_AI",
                    BusinessObjectReference.external_record_id.in_(
                        [BATCH_NUMBER, PRODUCTION_ORDER_NUMBER]
                    ),
                ).limit(1)
            )
            if orphan is not None:
                raise RuntimeError("A batch/order business-object reference already exists without its batch; refusing repair.")

            sample_number = create_scenario(
                db, organization.id, product, facility, plan, membership
            )
            db.commit()
            print(f"COMMITTED to {database} as {user}.")
            print(f"Created sample: {sample_number}")
            print("Expected application result: FAILED sample, OPEN nonconformance, ACTIVE quality hold.")
    except Exception:
        raise
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
