"""Safely reset the Northstar MQT seed dataset.

Dry-run by default. Pass --apply to commit deletions.

Run from backend:
    uv run python scripts/reset_mqt.py
    uv run python scripts/reset_mqt.py --apply

This script removes only the Northstar rows owned by seed_mqt_demo.py.
It preserves the Northstar organization, facilities, employee profiles,
roles, memberships, authentication records, schema, and all other tenants.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT / "src"))

from sqlalchemy import delete, func, select

from enterprise_flow_ai_api.core.config import get_settings
from enterprise_flow_ai_api.db.session import SessionLocal
from enterprise_flow_ai_api.models.mqt import (
    InspectionMeasurement,
    InspectionPlanReference,
    Nonconformance,
    ProductionBatchReference,
    ProductReference,
    QualityDisposition,
    QualityHold,
    QualityInspection,
)
from enterprise_flow_ai_api.models.mqt.corrective_action import CorrectiveAction
from enterprise_flow_ai_api.models.mqt.lot_genealogy_link import LotGenealogyLink
from enterprise_flow_ai_api.models.mqt.mqt_references import MaterialLotReference
from enterprise_flow_ai_api.models.platform.business_object_reference import (
    BusinessObjectReference,
)
from enterprise_flow_ai_api.models.platform.facility import Facility
from enterprise_flow_ai_api.models.platform.organization import Organization


EXPECTED_DATABASE = "enterpriseflow_portfolio_db"
ORG_CODE = "NORTHSTAR"
BATCH_PREFIX = "NS-DEMO-"
SEED_SOURCE = "NORTHSTAR_DEMO_SEED"

PRODUCT_CODES = {
    "NS-DARK-70",
    "NS-MILK-45",
    "NS-WHITE",
    "NS-COCOA",
    "NS-COUVERTURE",
    "NS-CHIPS",
    "NS-BLOCK",
    "NS-DRINK",
}
PLAN_CODES = {f"NS-QC-{code}" for code in PRODUCT_CODES}

EXPECTED_COUNTS = {
    "production_batches": 120,
    "quality_samples": 240,
    "inspection_measurements": 948,
    "nonconformances": 16,
    "quality_holds": 16,
    "products": 8,
    "inspection_plans": 8,
}


def _is_seed_owned(row) -> bool:
    snapshot = getattr(row, "source_snapshot", None)
    return isinstance(snapshot, dict) and snapshot.get("source") == SEED_SOURCE


def _count(db, model, *criteria) -> int:
    return int(
        db.scalar(
            select(func.count()).select_from(model).where(*criteria)
        )
        or 0
    )


def _require_all_seed_owned(rows, description: str) -> None:
    unowned = [row for row in rows if not _is_seed_owned(row)]
    if unowned:
        raise RuntimeError(
            f"Found {len(unowned)} {description} row(s) with the seed's "
            "business key but without its ownership marker. Nothing was deleted."
        )


def reset(db) -> dict[str, int]:
    organization = db.scalar(
        select(Organization)
        .where(Organization.code == ORG_CODE)
        .with_for_update()
    )
    if organization is None:
        raise RuntimeError(f"Organization {ORG_CODE} was not found.")

    org_id = organization.id

    # Resolve only the exact seed batch namespace, then verify ownership.
    batches = list(
        db.scalars(
            select(ProductionBatchReference).where(
                ProductionBatchReference.organization_id == org_id,
                ProductionBatchReference.batch_number.like(f"{BATCH_PREFIX}%"),
            )
        )
    )
    _require_all_seed_owned(batches, "production batch")
    batch_ids = [row.id for row in batches]

    products = list(
        db.scalars(
            select(ProductReference).where(
                ProductReference.organization_id == org_id,
                ProductReference.product_code.in_(PRODUCT_CODES),
            )
        )
    )
    _require_all_seed_owned(products, "product reference")
    product_ids = [row.id for row in products]

    plans = list(
        db.scalars(
            select(InspectionPlanReference).where(
                InspectionPlanReference.organization_id == org_id,
                InspectionPlanReference.plan_code.in_(PLAN_CODES),
            )
        )
    )
    _require_all_seed_owned(plans, "inspection plan")
    plan_ids = [row.id for row in plans]

    if batch_ids:
        inspections = list(
            db.scalars(
                select(QualityInspection).where(
                    QualityInspection.organization_id == org_id,
                    QualityInspection.production_batch_reference_id.in_(batch_ids),
                )
            )
        )
        _require_all_seed_owned(inspections, "quality inspection")
    else:
        inspections = []

    inspection_ids = [row.id for row in inspections]

    nonconformances = (
        list(
            db.scalars(
                select(Nonconformance).where(
                    Nonconformance.organization_id == org_id,
                    Nonconformance.production_batch_reference_id.in_(batch_ids),
                )
            )
        )
        if batch_ids
        else []
    )
    nonconformance_ids = [row.id for row in nonconformances]

    holds = (
        list(
            db.scalars(
                select(QualityHold).where(
                    QualityHold.organization_id == org_id,
                    QualityHold.production_batch_reference_id.in_(batch_ids),
                )
            )
        )
        if batch_ids
        else []
    )

    measurements_count = (
        _count(
            db,
            InspectionMeasurement,
            InspectionMeasurement.organization_id == org_id,
            InspectionMeasurement.quality_inspection_id.in_(inspection_ids),
        )
        if inspection_ids
        else 0
    )

    # Never erase follow-on business work. These records require a human decision.
    disposition_count = (
        _count(
            db,
            QualityDisposition,
            QualityDisposition.organization_id == org_id,
            QualityDisposition.nonconformance_id.in_(nonconformance_ids),
        )
        if nonconformance_ids
        else 0
    )
    corrective_action_count = (
        _count(
            db,
            CorrectiveAction,
            CorrectiveAction.organization_id == org_id,
            CorrectiveAction.nonconformance_id.in_(nonconformance_ids),
        )
        if nonconformance_ids
        else 0
    )
    genealogy_count = (
        _count(
            db,
            LotGenealogyLink,
            LotGenealogyLink.organization_id == org_id,
            LotGenealogyLink.production_batch_reference_id.in_(batch_ids),
        )
        if batch_ids
        else 0
    )
    material_lot_count = (
        _count(
            db,
            MaterialLotReference,
            MaterialLotReference.organization_id == org_id,
            MaterialLotReference.product_reference_id.in_(product_ids),
        )
        if product_ids
        else 0
    )
    external_batch_product_count = (
        _count(
            db,
            ProductionBatchReference,
            ProductionBatchReference.organization_id == org_id,
            ProductionBatchReference.product_reference_id.in_(product_ids),
            ProductionBatchReference.id.not_in(batch_ids),
        )
        if product_ids and batch_ids
        else (
            _count(
                db,
                ProductionBatchReference,
                ProductionBatchReference.organization_id == org_id,
                ProductionBatchReference.product_reference_id.in_(product_ids),
            )
            if product_ids
            else 0
        )
    )
    external_plan_product_count = (
        _count(
            db,
            InspectionPlanReference,
            InspectionPlanReference.organization_id == org_id,
            InspectionPlanReference.product_reference_id.in_(product_ids),
            InspectionPlanReference.id.not_in(plan_ids),
        )
        if product_ids and plan_ids
        else (
            _count(
                db,
                InspectionPlanReference,
                InspectionPlanReference.organization_id == org_id,
                InspectionPlanReference.product_reference_id.in_(product_ids),
            )
            if product_ids
            else 0
        )
    )
    external_inspection_plan_count = (
        _count(
            db,
            QualityInspection,
            QualityInspection.organization_id == org_id,
            QualityInspection.inspection_plan_reference_id.in_(plan_ids),
            QualityInspection.id.not_in(inspection_ids),
        )
        if plan_ids and inspection_ids
        else (
            _count(
                db,
                QualityInspection,
                QualityInspection.organization_id == org_id,
                QualityInspection.inspection_plan_reference_id.in_(plan_ids),
            )
            if plan_ids
            else 0
        )
    )

    blockers = {
        "quality dispositions": disposition_count,
        "corrective actions": corrective_action_count,
        "lot genealogy links": genealogy_count,
        "material lots using seeded products": material_lot_count,
        "other batches using seeded products": external_batch_product_count,
        "other plans using seeded products": external_plan_product_count,
        "other inspections using seeded plans": external_inspection_plan_count,
    }
    blockers = {name: count for name, count in blockers.items() if count}
    if blockers:
        detail = ", ".join(f"{name}: {count}" for name, count in blockers.items())
        raise RuntimeError(
            "Reset stopped because seeded records have downstream business "
            f"dependencies ({detail}). Resolve these dependencies deliberately; "
            "the script did not delete anything."
        )

    actual_counts = {
        "production_batches": len(batches),
        "quality_samples": len(inspections),
        "inspection_measurements": measurements_count,
        "nonconformances": len(nonconformances),
        "quality_holds": len(holds),
        "products": len(products),
        "inspection_plans": len(plans),
    }

    has_seed_data = any(actual_counts.values())
    if has_seed_data and actual_counts != EXPECTED_COUNTS:
        differences = {
            key: {"found": actual_counts[key], "expected": expected}
            for key, expected in EXPECTED_COUNTS.items()
            if actual_counts[key] != expected
        }
        raise RuntimeError(
            "The Northstar seed dataset is not in its expected complete state. "
            f"Reset refused. Count differences: {differences}"
        )

    # Collect only BORs directly owned by the seed-created MQT rows.
    reference_ids = set()
    for row in batches:
        reference_ids.add(row.business_object_reference_id)
        reference_ids.add(row.production_order_business_object_reference_id)
    for row in inspections:
        reference_ids.add(row.business_object_reference_id)
    for row in nonconformances:
        reference_ids.add(row.business_object_reference_id)
    for row in holds:
        reference_ids.add(row.business_object_reference_id)
    for row in products:
        reference_ids.add(row.business_object_reference_id)
    for row in plans:
        reference_ids.add(row.business_object_reference_id)

    # Child-to-parent deletion order. FK RESTRICT remains the final safety net:
    # any unrecognized external dependency aborts the transaction.
    if inspection_ids:
        db.execute(
            delete(InspectionMeasurement).where(
                InspectionMeasurement.organization_id == org_id,
                InspectionMeasurement.quality_inspection_id.in_(inspection_ids),
            )
        )

    if batch_ids:
        db.execute(
            delete(QualityHold).where(
                QualityHold.organization_id == org_id,
                QualityHold.production_batch_reference_id.in_(batch_ids),
            )
        )
        db.execute(
            delete(Nonconformance).where(
                Nonconformance.organization_id == org_id,
                Nonconformance.production_batch_reference_id.in_(batch_ids),
            )
        )
        db.execute(
            delete(QualityInspection).where(
                QualityInspection.organization_id == org_id,
                QualityInspection.production_batch_reference_id.in_(batch_ids),
            )
        )
        db.execute(
            delete(ProductionBatchReference).where(
                ProductionBatchReference.organization_id == org_id,
                ProductionBatchReference.id.in_(batch_ids),
            )
        )

    if plan_ids:
        db.execute(
            delete(InspectionPlanReference).where(
                InspectionPlanReference.organization_id == org_id,
                InspectionPlanReference.id.in_(plan_ids),
            )
        )

    if product_ids:
        db.execute(
            delete(ProductReference).where(
                ProductReference.organization_id == org_id,
                ProductReference.id.in_(product_ids),
            )
        )

    if reference_ids:
        db.execute(
            delete(BusinessObjectReference).where(
                BusinessObjectReference.organization_id == org_id,
                BusinessObjectReference.id.in_(reference_ids),
            )
        )

    db.flush()

    return {
        **actual_counts,
        "business_object_references": len(reference_ids),
        "preserved_facilities": _count(
            db,
            Facility,
            Facility.organization_id == org_id,
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Commit the reset. Without this flag, all deletes are rolled back.",
    )
    args = parser.parse_args()

    settings = get_settings()
    if settings.database_name != EXPECTED_DATABASE:
        raise SystemExit(
            "SAFETY STOP: reset_mqt.py is restricted to database "
            f"{EXPECTED_DATABASE!r}; configured database is "
            f"{settings.database_name!r}."
        )

    db = SessionLocal()
    try:
        summary = reset(db)

        print("\nNorthstar MQT reset summary")
        print("---------------------------")
        for key, value in summary.items():
            print(f"{key}: {value}")

        if args.apply:
            db.commit()
            print("\nCOMMITTED: Northstar seed-owned MQT data was deleted.")
        else:
            db.rollback()
            print("\nDRY RUN: transaction rolled back; no data was deleted.")
            print("Review the counts, then rerun with --apply to commit.")
    except Exception as exc:
        db.rollback()
        print(f"\nRESET ABORTED: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
    finally:
        db.close()


if __name__ == "__main__":
    main()

