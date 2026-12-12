-- Read-only verification for seed_stage10_frontend_scenarios.py.
-- Run against enterpriseflow_portfolio_test_db with psql.
\set ON_ERROR_STOP on

BEGIN;
SELECT set_config(
    'app.organization_id',
    'a963cbb3-61ff-4253-b78f-056799c6cb0c',
    true
);

\echo '=== Connection and tenant context ==='
SELECT
    current_database() AS database_name,
    current_user AS database_user,
    current_setting('app.organization_id', true) AS organization_context,
    current_setting('transaction_read_only') AS transaction_read_only;

\echo '=== Stage 10 frontend scenarios ==='
WITH target_batches AS (
    SELECT
        b.id AS batch_id,
        b.organization_id,
        b.batch_number,
        b.source_snapshot ->> 'scenario' AS scenario,
        p.product_code,
        f.code AS facility_code
    FROM mqt.production_batch_references b
    JOIN mqt.product_references p
      ON p.organization_id = b.organization_id
     AND p.id = b.product_reference_id
    JOIN platform.facilities f
      ON f.organization_id = b.organization_id
     AND f.id = b.facility_id
    WHERE b.organization_id = 'a963cbb3-61ff-4253-b78f-056799c6cb0c'
      AND b.batch_number BETWEEN 'BAT-2026-000310' AND 'BAT-2026-000318'
),
sample_rows AS (
    SELECT
        tb.*,
        qi.id AS inspection_id,
        qi.status AS sample_status,
        qi.sample_identifier,
        bor.external_record_id AS sample_number
    FROM target_batches tb
    JOIN mqt.quality_inspections qi
      ON qi.organization_id = tb.organization_id
     AND qi.production_batch_reference_id = tb.batch_id
    JOIN platform.business_object_references bor
      ON bor.organization_id = qi.organization_id
     AND bor.id = qi.business_object_reference_id
),
measurement_summary AS (
    SELECT
        im.organization_id,
        im.quality_inspection_id,
        COUNT(*) AS measurement_count,
        STRING_AGG(
            im.measurement_code || '=' || im.result_value_numeric::text || ' ' ||
            COALESCE(im.unit_of_measure_code, '') || ' [' || im.result_code || ']',
            '; ' ORDER BY im.measurement_sequence
        ) AS measurements,
        STRING_AGG(im.measurement_code, ', ' ORDER BY im.measurement_sequence)
            FILTER (WHERE im.result_code = 'FAIL') AS failed_measurements
    FROM mqt.inspection_measurements im
    WHERE im.organization_id = 'a963cbb3-61ff-4253-b78f-056799c6cb0c'
    GROUP BY im.organization_id, im.quality_inspection_id
),
nc_summary AS (
    SELECT
        nc.organization_id,
        nc.quality_inspection_id,
        COUNT(*) AS nonconformance_count,
        STRING_AGG(nc.nonconformance_number, ', ') AS nonconformance_numbers,
        STRING_AGG(nc.status, ', ') AS nonconformance_statuses
    FROM mqt.nonconformances nc
    WHERE nc.organization_id = 'a963cbb3-61ff-4253-b78f-056799c6cb0c'
    GROUP BY nc.organization_id, nc.quality_inspection_id
),
hold_summary AS (
    SELECT
        qh.organization_id,
        qh.nonconformance_id,
        COUNT(*) AS hold_count,
        STRING_AGG(qh.hold_number, ', ') AS hold_numbers,
        STRING_AGG(qh.status, ', ') AS hold_statuses
    FROM mqt.quality_holds qh
    WHERE qh.organization_id = 'a963cbb3-61ff-4253-b78f-056799c6cb0c'
    GROUP BY qh.organization_id, qh.nonconformance_id
)
SELECT
    sr.scenario,
    sr.batch_number,
    sr.sample_number,
    sr.product_code,
    sr.facility_code,
    sr.sample_status,
    COALESCE(ms.measurement_count, 0) AS measurement_count,
    ms.measurements,
    ms.failed_measurements,
    COALESCE(ns.nonconformance_count, 0) AS nonconformance_count,
    ns.nonconformance_numbers,
    ns.nonconformance_statuses,
    COALESCE(hs.hold_count, 0) AS hold_count,
    hs.hold_numbers,
    hs.hold_statuses
FROM sample_rows sr
LEFT JOIN measurement_summary ms
  ON ms.organization_id = sr.organization_id
 AND ms.quality_inspection_id = sr.inspection_id
LEFT JOIN nc_summary ns
  ON ns.organization_id = sr.organization_id
 AND ns.quality_inspection_id = sr.inspection_id
LEFT JOIN mqt.nonconformances nc
  ON nc.organization_id = sr.organization_id
 AND nc.quality_inspection_id = sr.inspection_id
LEFT JOIN hold_summary hs
  ON hs.organization_id = nc.organization_id
 AND hs.nonconformance_id = nc.id
ORDER BY sr.batch_number;

\echo '=== Governed product specification coverage ==='
SELECT
    s.specification_number,
    p.product_code,
    s.status AS specification_status,
    COUNT(r.id) AS structured_requirement_count,
    STRING_AGG(r.requirement_code, ', ' ORDER BY r.requirement_code)
        AS requirement_codes
FROM mqt.customer_quality_specifications s
JOIN mqt.product_references p
  ON p.organization_id = s.organization_id
 AND p.id = s.product_reference_id
LEFT JOIN mqt.customer_quality_specification_requirements r
  ON r.organization_id = s.organization_id
 AND r.specification_id = s.id
WHERE s.organization_id = 'a963cbb3-61ff-4253-b78f-056799c6cb0c'
  AND s.specification_number IN (
      'NS-DARK-70-SPEC-001',
      'NS-CHIPS-SPEC-001'
  )
GROUP BY s.id, s.specification_number, p.product_code, s.status
ORDER BY p.product_code;

\echo '=== Scenario totals ==='
SELECT
    COUNT(DISTINCT b.id) AS seeded_batches,
    COUNT(DISTINCT qi.id) AS seeded_samples,
    COUNT(DISTINCT im.id) AS seeded_measurements
FROM mqt.production_batch_references b
LEFT JOIN mqt.quality_inspections qi
  ON qi.organization_id = b.organization_id
 AND qi.production_batch_reference_id = b.id
LEFT JOIN mqt.inspection_measurements im
  ON im.organization_id = qi.organization_id
 AND im.quality_inspection_id = qi.id
WHERE b.organization_id = 'a963cbb3-61ff-4253-b78f-056799c6cb0c'
  AND b.batch_number BETWEEN 'BAT-2026-000310' AND 'BAT-2026-000318';

ROLLBACK;
\echo '=== Verification complete; no database rows were changed ==='
