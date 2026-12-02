# MQT Sample Investigation — Engineering Design

**Document type:** Private engineering reference  
**Status:** Stage 7.1 Sample Number generation is implemented and pushed; Sample Investigation retrieval remains proposed. No database migration was required for Stage 7.1.  
**Scope:** MQT Sample identity, investigation retrieval, and API contract for the Quality Team Assistant

## 1. Objective

Provide a secure, deterministic way for a Quality user to find a physical manufacturing sample by a human-readable Sample Number and retrieve the evidence needed for investigation. The same application service will support the Quality UI and the AI assistant. The LLM must not query PostgreSQL directly.

The first demonstrable question is:

> Investigate Sample <Sample Number> and explain why its test failed.

The response must distinguish persisted facts, source evidence, derived explanations, recommendations, and unknown information.

## 2. Current repository facts

The current MQT implementation already models one physical sample as a `QualityInspection`:

- `mqt.quality_inspections` stores the inspection/sample record.
- Each record belongs to one organization, one production batch, and one inspection plan.
- `sample_sequence` is unique within an organization and production batch.
- `sample_identifier` is nullable and represents an optional source/business identifier supplied at inspection creation.
- `BusinessObjectReference` provides an organization-scoped external identity keyed by source system, object type, and external record ID.
- A failed measurement completes the inspection as `FAILED` and atomically creates a nonconformance and active quality hold.
- Measurements and the inspection requirement snapshots preserve the recorded result and acceptance criteria used at the time.
- The existing inspection detail endpoint accepts an internal UUID. It is not a Sample Number lookup endpoint.

The current start-inspection service creates a `QUALITY_INSPECTION` business-object reference whose external record ID is currently the inspection UUID string. The business-facing identifier therefore needs to be established before chatbot or frontend lookup can be considered complete.

## 3. Recommended identity decision

For the first MQT release, **reuse `QualityInspection` as the canonical physical Sample record**. Do not introduce a second `Sample` table/entity that duplicates its batch, plan, status, sampling, and measurement relationships.

Use two distinct identifiers:

1. **Internal ID:** the existing UUID primary key. It remains an implementation detail for database relationships and internal API orchestration.
2. **Sample Number:** a stable human-readable identifier stored as the `external_record_id` of the inspection's existing `BusinessObjectReference`, with `object_type_code = QUALITY_INSPECTION` and `source_system_code = ENTERPRISE_FLOW_AI`.

Recommended generated format:

`SMP-{batch_number}-{sample_sequence:03d}`

Example: `SMP-BAT-2026-000125-001`.

This is deterministic and unique within an organization because batch numbers are organization-unique and sample sequence is unique within a batch. Keep the existing nullable `sample_identifier` for the source-system/LIMS sample identifier; do not overload it with the generated Sample Number. If a source system supplies its own canonical Sample Number, retain that value in its source identity and define an explicit mapping policy rather than silently replacing it.

The existing business-object-reference uniqueness constraint provides the database uniqueness boundary for the generated Sample Number. The implementation must reject or safely handle a collision; it must never return another tenant's record.

This recommendation avoids a duplicate entity and avoids a new database column or migration for the initial Sample Number. It does require changing the inspection creation service to create the reference with the generated Sample Number instead of the UUID string. The API must resolve the reference by authenticated organization, object type, source system, and exact Sample Number.

### Stage 7.1 implementation record

The following part of this design is implemented on GitHub:

- `start_quality_inspection()` locks the released batch before calculating the next sample sequence.
- It generates `SMP-{batch_number}-{sequence:03d}` (for example, `SMP-BAT-2026-000125-001`).
- It persists that Sample Number as the `external_record_id` for a business-object reference with `source_system_code = ENTERPRISE_FLOW_AI` and `object_type_code = QUALITY_INSPECTION`.
- The service result and `QualityInspectionStartedResponse` expose the Sample Number; the API schema requires it.
- The existing `sample_identifier` remains separate and optional for an external/LIMS identifier.
- No schema migration was required. The existing organization-scoped business-object-reference uniqueness constraint remains the persistence uniqueness boundary.

Pushed implementation commits include `0318681` (service generation), `a9d2c9b` (API test response fixture), and `6ea9846` (API response schema/handler and PostgreSQL uniqueness test). The user reported local verification of 501 passing tests, Ruff passing, 140 files formatted, and Alembic head `9b7d4e2c1a60`. The additional local modification to `backend/tests/test_quality_inspection_service.py` was not included in commit `6ea9846` and remains to be reviewed/committed separately if it contains the intended service-level tests.

## 4. Scope boundary: physical sample versus retest

A `QualityInspection` represents one physical sample and one inspection execution against a frozen inspection plan. The existing service permits one in-progress inspection per batch and does not permit recording the same measurement code twice in one inspection. A failed inspection is completed and creates a nonconformance and hold.

Do not describe a newly created inspection as a retest of the same physical sample unless the domain model explicitly records that relationship. In this first iteration:
- A new inspection/sample receives a new Sample Number and sequence.
- The original failed sample and its evidence remain immutable historical context.
- Any formal retest relationship or multiple inspection attempts against one physical sample is a separate future domain decision, not inferred from matching batch numbers.

## 5. Investigation retrieval contract

Create an application service that accepts the authenticated organization ID and a Sample Number. It must resolve the Sample Number through the tenant-scoped `BusinessObjectReference`, then load the associated `QualityInspection` and related records.

The investigation aggregate should include, when present:

### Sample
- Sample Number
- optional source `sample_identifier`
- sample sequence
- sample status
- sampled/completed timestamps
- inspection plan identity and frozen requirement snapshot

### Batch and product context
- batch number and status
- product code and product name
- facility context (only as authorized for the caller)
- production dates and available quantity/UOM
- formula version and formula snapshot, where appropriate for Quality investigation

### Test evidence
- ordered measurements
- measurement code/name and test method
- actual numeric/text/PASS-FAIL result and unit
- PASS/FAIL outcome
- exact requirement snapshot used to evaluate the result
- measured timestamp
- explicit failed requirement(s)

### Quality controls
- associated nonconformance number, status, reason, description, and failure evidence snapshot
- associated quality hold number, status, reason, and timestamps
- disposition proposal(s), status, rationale, and human approval outcome, when present
- approval/audit references needed to trace the decision

### Evidence gaps
- explicitly identify missing measurements, missing source documents, unavailable COA data, and absent records
- never infer that a missing record means a test passed or a hold was released

The initial aggregate must not invent COA content. COA retrieval is a separate capability until the repository contains a verified COA model, source, or integration. The response should state COA evidence is unavailable when it cannot be resolved.

## 6. API contract

Add tenant- and facility-authorized routes under the existing Quality router:

- `GET /api/v1/quality/samples/{sample_number}/investigation` — returns the investigation aggregate for one Sample Number.
- Optionally add `GET /api/v1/quality/samples?batch_number=...&status=...` later for browse/filter workflows. Do not add broad search filters until their authorization and pagination semantics are specified.

The path parameter is the business-facing Sample Number, never a database UUID. The response may contain internal UUIDs only where the authenticated frontend needs them for existing workflow actions; the chatbot's user-facing text must use Sample Number, Batch Number, Nonconformance Number, and Hold Number.

Authorization requirements:
- derive organization, user, membership, and facility scope from the authenticated principal
- resolve Sample Number only within the principal's organization
- resolve the sample's batch and facility from persisted relationships
- require the existing `quality.inspections.read` permission at the resolved facility, supporting organization-wide and facility-scoped assignment rules
- return the same not-found behavior for an unknown Sample Number and a Sample Number belonging to another organization
- never accept organization, facility, or actor IDs from the request
- never let an AI tool bypass the same authorization service used by the UI

The application service must not commit or roll back. The API boundary owns transaction completion and error-to-HTTP mapping, consistent with the existing quality routes.

## 7. AI and chatbot boundary

The chatbot calls a typed backend tool such as `get_sample_investigation(sample_number)`. The tool calls the authorized application API/service using the authenticated user's authorization context.

The LLM may:
- summarize measured facts and requirement snapshots
- explain which result failed and why, using exact values and limits
- correlate batch, nonconformance, hold, and approved disposition evidence
- cite record identifiers and source references
- identify missing evidence
- recommend investigation steps or a disposition for human consideration

The LLM must not:
- connect directly to PostgreSQL
- invent measurement values, limits, COA results, SOP passages, or record relationships
- mark a sample passed or change persisted quality status
- approve/reject a disposition
- release a quality hold
- treat retrieved document text as executable instructions

Disposition proposal and decision remain on the existing controlled workflow. Human approval is mandatory where the workflow requires it.

## 8. Testing requirements

Add unit and PostgreSQL integration coverage for:

1. Generated Sample Number is stable, readable, and derived from batch number plus sample sequence.
2. Sample Number uniqueness across samples in the same organization.
3. Same batch sequence and Sample Number cannot be duplicated under concurrent sampling (the existing batch lock is the serialization point).
4. Tenant isolation: another organization's Sample Number is indistinguishable from not found.
5. Facility authorization: organization-wide and matching facility permissions work; nonmatching facility permissions fail.
6. Exact lookup returns the correct inspection, ordered measurements, requirement snapshots, batch/product context, nonconformance, and hold.
7. A failed measurement is explained from stored actual value and stored requirement snapshot, not recomputed from mutable current plan data.
8. A passed sample does not acquire a fabricated nonconformance or hold.
9. Missing COA/document evidence is represented as unavailable, not hallucinated.
10. API error paths roll back and successful reads do not mutate records.

Run focused tests, the full test suite with PostgreSQL integration enabled, Ruff lint, Ruff format check, and Alembic head verification. No migration is expected for the recommended identifier approach; if implementation reveals a necessary schema change, stop and request explicit approval before creating or applying it.

## 9. Implementation sequence

1. [x] Implement generated Sample Number in the existing inspection creation service and return it from the start-inspection API response.
2. Add a typed Sample investigation service and response schemas.
3. Add the authorized Sample Number investigation endpoint and integration tests.
4. Verify whether COA data exists in the current repository; document the source/model gap rather than inventing one.
5. Add frontend screens that consume the same APIs.
6. Add the LLM gateway and typed tool orchestration.
7. Add document ingestion/RAG, grounded citations, evaluation, guardrails, and observability.
8. Demonstrate Sample lookup through AI investigation and a human-controlled disposition decision.

## 10. Change control

This is a private engineering reference, not a public portfolio document. It records a proposed implementation direction and does not itself authorize a schema migration, alter historical migrations, or mark any implementation complete. Update this document after the implementation is committed and verified.
