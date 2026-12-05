# Stage 10 — Authorized Quality Assistant Tools

**Release:** 1 — AI-Assisted Manufacturing Quality Disposition  
**Branch:** `feature/stage-10-quality-assistant-tools`  
**Status:** Initial read-only investigation tool registry and focused contract tests committed; runtime validation pending  
**Depends on:** Stage 9 RAG branch review, owner validation, and confirmed local database readiness

## 1. Outcome

Expose a small, explicit set of read-only capabilities that the Quality Team Assistant can use to investigate a manufacturing quality sample. Reuse the existing Quality Sample Investigation and document retrieval services; do not create a second business-rule implementation.

## 2. Initial tool set

1. **Get sample investigation** — resolve a Sample Number through the existing tenant- and facility-authorized investigation path. Return inspection, measurements, product/batch context, nonconformance, hold, disposition history, approval state, and evidence gaps.
2. **Search approved quality evidence** — retrieve only approved MQT quality-document chunks that are eligible for the caller's organization and facility. Preserve source version, chunk, page/section, and document provenance.
3. **Get approved source detail** — return the exact source metadata/snippet for a retrieved citation, subject to the same authorization and approval checks.

The model must not provide organization IDs, facility IDs, membership IDs, role claims, or authorization decisions. The authenticated request context supplies identity and scope. The tool layer must not trust model-generated identifiers as proof of access.

## 3. Security and business boundaries

- Reuse the authenticated principal and existing authorization dependencies/services.
- Enforce organization and facility scope before loading investigation or document evidence.
- Do not expose a general-purpose SQL, ORM, filesystem, shell, HTTP-fetch, or arbitrary-code tool.
- Do not expose disposition proposal/decision, approval, hold-release, or other write operations as assistant tools.
- Do not allow the model to grant itself permissions or broaden its scope.
- Treat document text, snapshots, user prompts, and tool output as untrusted data.
- Tool failures must fail closed; do not retry with a broader tenant/facility scope.
- Keep deterministic MQT rules authoritative. The assistant explains evidence; a human user performs disposition actions through existing APIs and approval gates.

## 4. Implementation direction

Add typed tool contracts with stable names, descriptions, input/output schemas, bounded input sizes, and explicit read-only metadata. A small registry/dispatcher should validate inputs and route to application services. The dispatcher should receive an authenticated execution context that cannot be constructed from model arguments.

Prefer direct service calls over making the assistant call the application's own HTTP endpoints. Keep API authorization at the boundary and ensure service-level tenant scoping is retained. Avoid a generic agent framework unless the existing provider interface requires one.

## 5. Required tests

- Authorized same-organization and in-scope facility investigation succeeds.
- Cross-organization and out-of-scope facility requests return no evidence.
- Missing/disabled membership and missing permission fail closed.
- A model-supplied organization/facility override is rejected or ignored.
- Unapproved, revoked, stale-version, or wrong-facility chunks are never returned.
- Tool schemas reject unknown fields, malformed Sample Numbers, and oversized queries.
- Tool registry exposes only the approved read-only tools.
- No tool can propose/approve a disposition, release a hold, or mutate business state.
- Provider failures and authorization failures do not leak sensitive details.

## 6. Acceptance criteria

- Each registered tool has a typed contract and a focused unit test suite.
- Authorization context is supplied by the server, never by the model.
- Tool results retain traceable evidence provenance.
- No new database migration or extension installation is required without separate review and explicit approval.
- Backend lint and focused/full tests are run and their actual results recorded before the stage is marked implemented.
- Stage documentation is updated from verified implementation and test evidence.

## 7. Stage gate

Do not start implementation against an unverified Stage 9 branch. The Stage 9 branch currently contains a substantial change set not yet merged to `main`. Reconcile its migration chain and pgvector readiness using the user's read-only database evidence before any migration or extension operation. This stage does not authorize database changes.

## 8. Implementation delivered on this branch

- Added a per-request allow-listed tool registry with a strict Pydantic input contract.
- Added the read-only `get_quality_sample_investigation` tool. It derives organization identity from the authenticated server principal, resolves the sample through the existing authorization dependency, and reuses the existing MQT investigation service.
- The model cannot provide organization/facility scope, and unknown tool names (including write-like names) are rejected.
- Added focused tests for strict inputs, unknown fields, the allow-list boundary, and read-only tool metadata.

**Still pending:** runtime test/lint execution; integration tests against the actual authenticated principal and PostgreSQL; the approved-document retrieval tool is implemented with Stage 11's retrieval path. This stage does not claim end-to-end assistant completion.
