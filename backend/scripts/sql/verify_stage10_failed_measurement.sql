-- Read-only verification for seed_stage10_failed_measurement.py.
\\set ON_ERROR_STOP on
-- Run with psql against enterpriseflow_portfolio_test_db.
-- The only session change is transaction-local tenant context; ROLLBACK clears it.

\echo '=== Connection and tenant context ==='
BEGIN;
SELECT set_config(
    'app.organization_id',
    'a963cbb3-61ff-4253-b78f-0567996ccb0c',
    true
);
SELECT
    current_database() AS database_name,
    current_user AS database_user,
    current_setting('app.organization_id', true) AS organization_context,
    current_setting('transaction_read_only') AS transaction_read_only;

\echo '=== Synthetic batch, product, and facility ==='
SELECT
    b.batch_number,
    p.product_code,
    p.product_name,
    f.code AS facility_code,
    b.status AS batch_status,
    b.production_started_at,
    b.production_completed_at,
    b.source_snapshot ->> 'dataset' AS synthetic_dataset
FROM mqt.production_batch_references b
JOIN mqt.product_references p
  ON p.organization_id = b.organization_id
 AND p.id = b.product_reference_id
JOIN platform.facilities f
  ON f.organization_id = b.organization_id
 AND f.id = b.facility_id
WHERE b.organization_id = 'a963cbb3-61ff-4253-b78f-0567996ccb0c'
  AND b.batch_number = 'BAT-2026-000300';

\echo '=== Sample status ==='
SELECT
    bor.external_record_id AS sample_number,
    qi.sample_sequence,
    qi.status AS sample_status,
    qi.sampled_at,
    qi.completed_at,
    qi.source_snapshot ->> 'dataset' AS synthetic_dataset
FROM mqt.quality_inspections qi
JOIN platform.business_object_references bor
  ON bor.organization_id = qi.organization_id
 AND bor.id = qi.business_object_reference_id
WHERE qi.organization_id = 'a963cbb3-61ff-4253-b78f-0567996ccb0c'
  AND bor.external_record_id = 'SMP-BAT-2026-000300-001';

\echo '=== Four measurements and frozen acceptance criteria ==='
SELECT
    bor.external_record_id AS sample_number,
    im.measurement_sequence,
    im.measurement_code,
    im.result_value_numeric,
    im.unit_of_measure_code,
    im.result_code,
    im.requirement_snapshot -> 'acceptance_criteria' AS acceptance_criteria,
    im.measured_at
FROM mqt.inspection_measurements im
JOIN mqt.quality_inspections qi
  ON qi.organization_id = im.organization_id
 AND qi.id = im.quality_inspection_id
JOIN platform.business_object_references bor
  ON bor.organization_id = qi.organization_id
 AND bor.id = qi.business_object_reference_id
WHERE im.organization_id = 'a963cbb3-61ff-4253-b78f-0567996ccb0c'
  AND bor.external_record_id = 'SMP-BAT-2026-000300-001'
ORDER BY im.measurement_sequence;

\echo '=== Nonconformance and active quality hold ==='
SELECT
    nc.nonconformance_number,
    nc.status AS nonconformance_status,
    nc.reason_code,
    nc.description,
    qh.hold_number,
    qh.status AS hold_status,
    qh.hold_reason_code,
    qh.hold_description,
    qh.placed_at
FROM mqt.nonconformances nc
JOIN mqt.quality_holds qh
  ON qh.organization_id = nc.organization_id
 AND qh.nonconformance_id = nc.id
WHERE nc.organization_id = 'a963cbb3-61ff-4253-b78f-0567996ccb0c'
  AND nc.quality_inspection_id = (
      SELECT qi.id
      FROM mqt.quality_inspections qi
      JOIN platform.business_object_references bor
        ON bor.organization_id = qi.organization_id
       AND bor.id = qi.business_object_reference_id
      WHERE qi.organization_id = 'a963cbb3-61ff-4253-b78f-0567996ccb0c'
        AND bor.external_record_id = 'SMP-BAT-2026-000300-001'
  );

\echo '=== Existing approved specification remains unchanged ==='
SELECT
    s.specification_number,
    s.status AS specification_status,
    s.effective_from,
    s.effective_to,
    r.requirement_code,
    r.minimum_value,
    r.maximum_value,
    r.unit_of_measure_code,
    r.test_method_code
FROM mqt.customer_quality_specifications s
JOIN mqt.customer_quality_specification_requirements r
  ON r.organization_id = s.organization_id
 AND r.specification_id = s.id
WHERE s.organization_id = 'a963cbb3-61ff-4253-b78f-0567996ccb0c'
  AND s.specification_number = 'NS-DARK-70-SPEC-001'
ORDER BY r.requirement_code;

ROLLBACK;
\echo '=== Verification complete; no database rows were changed ==='
