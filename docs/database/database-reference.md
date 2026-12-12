# Database Reference

Last verified: 2026-12-07  
Repository branch: `main`  
Purpose: durable, sanitized reference for database structure and security so project work does not repeatedly request the same schema details.

> **Data handling:** This document stores schema metadata, security configuration, and aggregate MQT fingerprints only. It does not contain database credentials, connection strings, secrets, customer PII, document contents, or raw production records. Do not commit raw database dumps or unsanitized exports to this public repository.

## Canonical sources

The authoritative schema definition remains the committed SQLAlchemy models and Alembic migrations under `backend/src` and `backend/migrations/versions`. This document is a consolidated operational reference, not a replacement for those sources.

Relevant security implementation:
- Migration: `backend/migrations/versions/7c4e9a1d2f60_add_document_rls_and_append_only_decisions.py`
- Tenant context: `backend/src/enterprise_flow_ai_api/db/tenant_context.py`
- PostgreSQL security integration tests: `backend/tests/integration/test_database_security_postgres.py`
- Document RLS migration test: `backend/tests/integration/test_document_rls_migration_postgres.py`
- Read-only role audit: `backend/scripts/audit_database_security.py`

## Known database environments

| Environment | Database | Purpose |
|---|---|---|
| Local application | `enterpriseflow_portfolio_db` | Application and live MQT validation |
| Local test | `enterpriseflow_portfolio_test_db` | Automated tests and PostgreSQL security verification |

Local PostgreSQL container observed: `enterprise-flow-ai-portfolio-postgres`; host port `5433` mapped to container port `5432`.

Never store database passwords or full credential-bearing URLs in this reference.

## Schemas

Known application schemas:
- `identity`
- `platform`
- `documents`
- `workflow`
- `o2c`
- `s2p`
- `mqt`
- `audit`

## MQT tables

The verified MQT table set contains 15 tables:

1. `mqt.customers`
2. `mqt.customer_quality_specifications`
3. `mqt.customer_quality_specification_requirements`
4. `mqt.product_references`
5. `mqt.inspection_plan_references`
6. `mqt.production_batch_references`
7. `mqt.quality_inspections`
8. `mqt.inspection_measurements`
9. `mqt.nonconformances`
10. `mqt.quality_dispositions`
11. `mqt.quality_holds`
12. `mqt.corrective_actions`
13. `mqt.material_lot_references`
14. `mqt.lot_genealogy_links`
15. `mqt.mqt_exceptions`

Use these exact names. In particular, there is no verified `mqt.inspection_samples` table.

## Documents tables

The verified `documents` schema contains:

- `documents`
- `document_versions`
- `document_extractions`
- `document_chunk_sets`
- `document_chunks`
- `document_retrieval_decisions`
- `document_approval_requests`
- `document_business_exceptions`
- `document_production_batches`
- `document_workflow_instances`
- `document_workflow_tasks`

## Database roles and security

Observed role names:
- Runtime/application role: `ef_portfolio_app_user`
- Migration role: `ef_portfolio_migration_user`

Test-database audit on 2026-12-07 reported both roles as login-enabled and neither superuser, CREATEDB, CREATEROLE, nor BYPASSRLS.

All 11 `documents` tables were owned by `ef_portfolio_migration_user`, not the runtime role.

### RLS coverage

RLS was enabled and policy configuration was observed on all 11 tables in the `documents` schema.

The Stage 10 migration explicitly enables RLS on these three MQT tables:
- `mqt.customers`
- `mqt.customer_quality_specifications`
- `mqt.customer_quality_specification_requirements`

Do not infer that RLS is enabled on all 15 MQT tables. The current verified coverage is the three listed tables.

Policies use the transaction-local tenant setting:
`NULLIF(current_setting('app.organization_id', true), '')::uuid`

The policy compares that value with `organization_id` in both `USING` and `WITH CHECK`, providing fail-closed behavior when tenant context is absent.

### Runtime RLS test evidence

On 2026-12-07, a read-only PL/pgSQL verification ran against the test database while switching locally to `ef_portfolio_app_user`:

| Check | Visible rows |
|---|---:|
| No tenant context | 0 |
| Wrong tenant | 0 |
| Correct tenant | 4 |
| Expected rows for selected tenant | 4 |

Result: **PASSED** for `mqt.customers`. This proves runtime visibility behavior for that table and test case, not every RLS-protected table.

### Retrieval-decision immutability

For `documents.document_retrieval_decisions`:
- Runtime role grants observed: `SELECT`, `INSERT` only.
- `UPDATE`, `DELETE`, and `TRUNCATE` are revoked.
- Trigger: `trg_document_retrieval_decisions_append_only`.
- Trigger fires before `UPDATE OR DELETE` and calls `documents.reject_retrieval_decision_mutation()`.

## Test database MQT baseline

Captured from `enterpriseflow_portfolio_test_db` on 2026-12-07. These are aggregate counts and MD5 row fingerprints, not raw row data. Fingerprints are useful for before/after comparison using the same query and serialization/order algorithm.

| MQT table | Rows | Fingerprint |
|---|---:|---|
| corrective_actions | 0 | `d41d8cd98f00b204e9800998ecf8427e` |
| customer_quality_specification_requirements | 4 | `d426ef0fe27936c951ab8037f9a7eb2d` |
| customer_quality_specifications | 2 | `05cc039a510da8e6730e76342beb1719` |
| customers | 4 | `0c836c5ee97e6c3be79a48152c4f19b1` |
| inspection_measurements | 983 | `c3350f72f3fb5ed8f4ca7a8ec686b16b` |
| inspection_plan_references | 8 | `c3591762341cab1a82356f18e5dad11a` |
| lot_genealogy_links | 0 | `d41d8cd98f00b204e9800998ecf8427e` |
| material_lot_references | 0 | `d41d8cd98f00b204e9800998ecf8427e` |
| mqt_exceptions | 0 | `d41d8cd98f00b204e9800998ecf8427e` |
| nonconformances | 20 | `0923a189f8a2b3b345dd82099f9f041b` |
| production_batch_references | 129 | `f32e50b206b27814c3418d04f8b2ec25` |
| product_references | 8 | `99d19d56a20d2d8e01f4df7c5486f1cb` |
| quality_dispositions | 0 | `d41d8cd98f00b204e9800998ecf8427e` |
| quality_holds | 20 | `a8c45baef0b38e1937f10dfeefe78d89` |
| quality_inspections | 249 | `7d37d5a65032e1055fe77b8c9e0d56e0` |

These values are specifically the **test database** snapshot. They must not be treated as the live application database baseline.

## Operating rules for future work

1. Read the relevant SQLAlchemy model and Alembic migration before writing SQL.
2. Use the exact table names in this reference; do not invent table names or columns.
3. Keep test and application database results clearly labeled.
4. Use read-only queries for audits. Do not run seed, reset, migration, or data-changing scripts without explicit approval.
5. Update this reference when migrations change schemas, RLS, grants, ownership, or triggers.
6. Refresh the MQT aggregate baseline after an intentional dataset change. Never commit raw database rows or sensitive document contents.
7. For a live before/after non-mutation audit, capture the same 15-table row counts and fingerprints from `enterpriseflow_portfolio_db` before and after the read-only agent exercise.

## Known limitations of this snapshot

This is the consolidated information verified in the project conversation and committed source files as of the date above. It is not yet a full catalog export of every column, key, index, constraint, sequence, enum, extension, or every schema's table contents. The source models and migrations remain authoritative for those details.
