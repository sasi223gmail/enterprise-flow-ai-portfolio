# Stage 10 — Authorized Quality Team Agent Tools

**Release:** 1 — AI-Assisted Manufacturing Quality Disposition  
**Branch:** `feature/stage-10-quality-assistant-tools`  
**Status:** Stage 10 implementation committed; reported local backend and frontend validation passed. Live Gemini validation, browser acceptance, and dedicated PostgreSQL security round-trip verification remain separate release gates.  
**Depends on:** MQT sample investigation service and authenticated Quality Team authorization from the merged Stage 9 foundation

## 1. Outcome

Expose a small, explicit set of read-only capabilities that the Quality Team Agent can use to investigate a manufacturing quality sample. Reuse the existing Quality Sample Investigation and document retrieval services; do not create a second business-rule implementation.

## 2. Initial tool set

Stage 10 intentionally exposes only one model-callable tool:

1. **Get sample investigation** — resolve a Sample Number through the existing tenant- and facility-authorized investigation path. Return inspection, measurements, product/batch context, nonconformance, hold, disposition history, approval state, and evidence gaps.

Approved quality-document retrieval is deliberately **not** exposed as a model-callable tool. Stage 11 performs retrieval in server-controlled orchestration after authorizing the sample and deriving its facility from persisted records. Citation metadata is assembled by the application. This reduces model autonomy and prevents the model from selecting tenant/facility scope or invoking arbitrary retrieval paths.

## 3. Security and business boundaries

- Reuse the authenticated principal and existing authorization dependencies/services.
- Enforce organization and facility scope before loading investigation or document evidence.
- Do not expose a general-purpose SQL, ORM, filesystem, shell, HTTP-fetch, or arbitrary-code tool.
- Do not expose disposition proposal/decision, approval, hold-release, or other write operations as agent tools.
- Do not allow the model to grant itself permissions or broaden its scope.
- Treat document text, snapshots, user prompts, and tool output as untrusted data.
- Tool failures must fail closed; do not retry with a broader tenant/facility scope.
- Keep deterministic MQT rules authoritative. The agent explains evidence; a human user performs disposition actions through existing APIs and approval gates.

## 4. Runtime design

Add typed tool contracts with stable names, descriptions, input/output schemas, bounded input sizes, and explicit read-only metadata. A small registry/dispatcher should validate inputs and route to application services. The dispatcher should receive an authenticated execution context that cannot be constructed from model arguments.

Prefer direct service calls over making the agent call the application's own HTTP endpoints. Keep API authorization at the boundary and ensure service-level tenant scoping is retained. Avoid a generic agent framework unless the existing provider interface requires one.

## 5. Required tests

- Authorized same-organization and in-scope facility investigation succeeds.
- Cross-organization and out-of-scope facility requests return no evidence.
- Missing/disabled membership and missing permission fail closed.
- A model-supplied organization/facility override is rejected or ignored.
- Unapproved, revoked, stale-version, or wrong-facility chunks are never returned.
- Tool schemas reject unknown fields, malformed Sample Numbers, and oversized queries.
- Tool registry exposes only the approved read-only tools.
- No tool can propose/approve a disposition, release a hold, or mutate business state.
- Provider failures and authorization failures do not leak sensitive details.\n- Model tool requests and final summaries must conform to strict JSON contracts; malformed responses fail closed.

## 6. Acceptance criteria

- Each registered tool has a typed contract and a focused unit test suite.
- Authorization context is supplied by the server, never by the model.
- Tool results retain the structured operational evidence and source snapshots returned by the existing investigation service. Evidence gaps are copied from the authoritative tool result, not invented by the model.\n- The final model summary is explicitly constrained to the supplied evidence; it does not replace deterministic quality status or human decisions.
- No new database migration or extension installation is required without separate review and explicit approval.
- Backend lint and focused/full tests are run and their actual results recorded before the stage is marked implemented.
- Stage documentation is updated from verified implementation and test evidence.

## 7. Stage gate

Do not start implementation against an unverified Stage 9 branch. The Stage 9 branch currently contains a substantial change set not yet merged to `main`. Reconcile its migration chain and pgvector readiness using the user's read-only database evidence before any migration or extension operation. This stage does not authorize database changes.

## 8. Implementation delivered on this branch

- Added `quality_agent_runtime.py`, a provider-neutral, constrained model/tool execution flow using the existing AI gateway.
- Added authenticated `POST /api/v1/quality/agent/investigations`.
- The runtime exposes exactly one model-callable operation: `get_quality_sample_investigation`.
- Added strict JSON/Pydantic validation for the model's tool request and final summary. Unknown tool names, extra arguments, invalid JSON, and attempts to change the server-selected Sample Number fail closed.
- The endpoint authorizes the Sample Number against the authenticated Quality Team principal before making a provider call. The registry rechecks `quality.inspections.read` and facility scope before retrieving the investigation.
- The registry returns JSON-safe structured sample, batch, product, facility, inspection-plan, measurement, nonconformance, hold, disposition, approval-history, and evidence-gap data.
- The model receives only the authorized structured investigation result for summary generation. The API returns that structured evidence alongside the summary and findings; evidence gaps are taken from the tool result.
- Authorization, missing-sample, provider-configuration, provider-timeout, and malformed-model-response failures are mapped to safe API errors. The endpoint never commits business data and releases the read transaction before the final provider call.
- No arbitrary SQL, database, HTTP, shell, disposition, approval, or hold-release tools are registered.
- Added runtime, API, registry-contract, and PostgreSQL cross-organization retrieval test coverage.
- Removed the Stage 10-only COA batch-validation additions. COA-specific batch retrieval and authorization remain deferred to Release 6.

**Validation status (reported by repository owner):** The local branch was synchronized with GitHub at commit `7563bbc8078184b0371e143f905de40289958fe8` when validation was performed. Reported results: focused backend Stage 10/RLS command — 16 passed; full backend suite — 773 passed; `uv run ruff check .` — all checks passed; frontend Vitest — 49 passed across 3 test files; frontend ESLint — passed; frontend TypeScript/production build — passed. These are owner-reported local results, not GitHub Actions results. The focused command included `tests/integration/test_document_rls_migration_postgres.py`, but the output did not establish whether its PostgreSQL-specific test executed or was skipped. A dedicated PostgreSQL RLS/privilege round-trip under the runtime role, live Gemini provider validation, browser acceptance, and MQT non-mutation acceptance remain unverified.


## 9. Database security dependency

The database security implementation for organization RLS, append-only retrieval
decisions, runtime/migration role review, and transaction-local tenant context
is documented in
`stage-9-implementation-and-validation.md`, section 14. It is implemented
on this branch through migration
`7c4e9a1d2f60_add_document_rls_and_append_only_decisions.py`, the shared
tenant-context helper, and PostgreSQL integration tests. The migration has
not been applied by this GitHub change. Run it only against the dedicated
test database after reviewing the migration heads and role configuration.
Reported local validation is recorded in Section 8 above. The migration has not been applied by this GitHub documentation update; any database migration or security round-trip must be performed only against the explicitly approved dedicated test database.
