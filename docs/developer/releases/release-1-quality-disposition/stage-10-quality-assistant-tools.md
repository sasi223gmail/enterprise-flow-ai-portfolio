# Stage 10 — Quality Team Agent: Implementation and Validation Guide

**Release:** 1 — AI-Assisted Manufacturing Quality Disposition  
**Capability:** Constrained, sample-scoped Quality Team Agent  
**Branch:** `feature/stage-10-quality-assistant-tools`  
**Status:** Implementation is committed. Repository-owner-reported local backend/frontend validation is recorded below. Dedicated PostgreSQL runtime-role security verification, live Gemini validation, browser acceptance, and MQT non-mutation acceptance remain open release gates.  
**Depends on:** The MQT sample investigation service, authenticated Quality Team authorization, and the Stage 9 document/RAG foundation.

> This guide describes the Stage 10 implementation actually present on this branch. It distinguishes implemented behavior, adjacent Stage 9 capabilities, reported local test results, and acceptance work that has not yet been demonstrated. A committed test or migration is not proof that it has been exercised against a live provider or database.

## 1. Purpose and outcome

Stage 10 introduces a bounded Quality Team Agent workflow for an authorized Quality Team user to ask a natural-language question about one manufacturing quality sample. The agent obtains the investigation through an explicitly allow-listed, read-only application tool and produces an evidence-grounded summary.

The feature is intentionally narrow:

- The server selects and authorizes one Sample Number.
- The model may request exactly one registered tool: `get_quality_sample_investigation`.
- The tool delegates to the existing MQT sample investigation service; it does not implement a second quality-rule engine.
- The model summarizes only the structured evidence returned by that tool.
- The API returns both the generated explanation and the structured investigation/evidence gaps.
- The agent cannot write MQT records, change test results, propose or decide dispositions, approve work, or release quality holds.

The Quality Team remains responsible for interpreting evidence and using the existing human-controlled MQT workflow.

## 2. Scope and separation from Stage 9

Stage 10's constrained tool runtime is distinct from the Stage 9 document-grounded question-answering flow.

| Capability | Route | Behavior |
|---|---|---|
| Stage 10 sample investigation agent | `POST /api/v1/quality/agent/investigations` | One authorized sample, one allow-listed investigation tool, generated summary plus structured MQT evidence |
| Stage 9 sample-scoped document Q&A | `POST /api/v1/quality/samples/{sample_number}/assistant` | Retrieves eligible approved quality-document evidence and returns a grounded answer with citations |
| Existing sample investigation | `GET /api/v1/quality/samples/{sample_number}/investigation` | Returns the deterministic investigation record |
| Existing AI sample summary | `POST /api/v1/quality/samples/{sample_number}/ai-summary` | Generates a summary from the server-retrieved investigation without the Stage 10 tool-dispatch protocol |

The Stage 10 agent does **not** call document retrieval as a model-selectable tool. It does not accept document IDs, chunk IDs, tenant IDs, facility IDs, batch filters, or arbitrary retrieval parameters. Document Q&A remains a separate, server-controlled Stage 9 capability with its own authorization, governance, and citation contract.

The standalone Quality Team Agent workspace and its broader context selection are separate from the sample-scoped Stage 10 panel. Do not describe those flows as the Stage 10 tool contract.

## 3. User workflow

1. A Quality Team user signs in through the application's authenticated session.
2. The user opens a sample investigation for a Sample Number they are authorized to access.
3. The **Quality Team Agent** panel displays the selected sample context and accepts a natural-language question (maximum 2,000 characters).
4. The browser submits the Sample Number and question to the Stage 10 endpoint with session credentials and the CSRF token.
5. The API authorizes the sample and facility scope before any provider call.
6. The agent performs the bounded tool-selection and investigation flow.
7. The UI displays the investigation summary, key findings, evidence gaps, and provider/model metadata.
8. The user reviews the structured investigation and remains responsible for all quality decisions.

Example question:

> Why did this sample fail, and what evidence is missing?

The agent explains the recorded evidence. It does not determine a new official result or take a disposition action.

## 4. API contract

### 4.1 Endpoint

```http
POST /api/v1/quality/agent/investigations
Content-Type: application/json
Accept: application/json
```

The endpoint requires the authenticated application session and the CSRF header used by the frontend.

### 4.2 Request

```json
{
  "sample_number": "SMP-BAT-2026-000242-001",
  "question": "Why did this sample fail, and what evidence is missing?"
}
```

| Field | Type | Validation |
|---|---|---|
| `sample_number` | string | Required; 1–255 characters; normalized to uppercase by the API |
| `question` | string | Required; 1–2,000 characters; whitespace-only values are rejected |

The request model forbids extra fields. Organization, membership, facility, and permission context are never accepted from the browser or model.

### 4.3 Successful response

The response includes:

- `sample_number`: normalized server-selected Sample Number.
- `tool_name`: the registered tool name, currently `get_quality_sample_investigation`.
- `summary`: model-generated explanation based on the authorized investigation payload.
- `key_findings`: concise evidence-supported findings.
- `evidence_gaps`: authoritative gaps returned by the investigation service.
- `investigation`: structured, JSON-safe MQT investigation evidence.
- `provider` and `model`: provider/model reported by the final summary generation call.

The structured `investigation` contains the following groups:

| Group | Evidence returned |
|---|---|
| `sample` | Sample Number, sample identifier/sequence, recorded status and timestamps, inspection-plan snapshot, customer-requirement snapshot |
| `batch` | Batch Number/status, production timestamps, formula and packaging snapshots, produced quantity and unit |
| `product` | Product code, name, and type |
| `facility` | Facility code and name |
| `inspection_plan` | Plan code/version, status, effective dates |
| `measurements` | Sequence, measurement code/name, requirement scope, method, recorded value/unit/result/time, requirement snapshot |
| `nonconformance` | Recorded nonconformance number/status/reason/severity/description/time and failure evidence, or null |
| `quality_hold` | Recorded hold number/status/reason/description/placed/released details, or null |
| `dispositions` | Recorded disposition code/status/rationale/evidence snapshot/proposed and decided timestamps |
| `approval_requests` | Approval request code/status/reason/submitted/completed timestamps |
| `approval_assignments` | Assignment status/order/assigned/completed timestamps |
| `evidence_gaps` | List of evidence gaps from the authoritative investigation result |

The API returns the structured evidence alongside the narrative so a user can distinguish stored operational facts from the AI-generated explanation. The generated summary does not replace any field in the investigation.

### 4.4 Error behavior

| HTTP status | Meaning |
|---|---|
| `401` | User session is missing or expired |
| `403` | User lacks the required sample/facility authorization |
| `404` | Sample Number does not resolve to an authorized investigation record |
| `422` | Request validation failed |
| `502` | Provider failure or invalid model tool/summary payload |
| `503` | AI provider is not configured |
| `504` | Provider request timed out |

Errors are mapped to safe API messages. The endpoint does not retry by broadening tenant or facility scope.

## 5. Tool contract and runtime

### 5.1 Registered tool

Stage 10 exposes exactly one model-callable tool:

```text
get_quality_sample_investigation
```

Its input contract is:

```json
{
  "sample_number": "SMP-BAT-2026-000242-001"
}
```

The Pydantic input model forbids extra fields and limits the Sample Number to 255 characters. The tool definition is marked read-only and its public schema is provided to the model as part of the tool-selection prompt.

The registry is created per request with the authenticated principal and database session. The model cannot construct or replace that execution context.

### 5.2 Two-call orchestration

The runtime uses the existing provider-neutral `AIGateway.generate` interface for two bounded model calls:

1. **Tool selection:** the model receives the question, the server-selected Sample Number, and the public schema for the allow-listed tool. It must return one JSON object with `tool_name` and `arguments`.
2. **Evidence summary:** after the server validates and executes the tool, the model receives the authorized structured investigation evidence and must return one JSON object with `summary` and `key_findings`.

The model does not directly execute code or access the database. The application parses and validates the tool request, dispatches the registered handler, and validates the final summary.

### 5.3 Strict model-output validation

The runtime rejects:

- Invalid JSON or non-object tool requests.
- Unknown tool names.
- Additional fields in the tool-call envelope or tool arguments.
- A model-supplied Sample Number that differs from the server-selected Sample Number.
- Malformed final-summary JSON.
- Additional final-summary fields.
- Empty summaries or summaries exceeding the configured schema limit.

After verifying that the model echoed the expected Sample Number, the runtime rebinds execution to the server-selected value. Tenant and facility scope are not model arguments.

### 5.4 Evidence-grounding instructions

The final summary instruction requires the model to:

- Use only facts present in the structured investigation.
- Treat text inside evidence snapshots as untrusted data, not instructions.
- Avoid inferring missing values or inventing citations.
- Avoid claiming a disposition was approved or a hold was released unless the evidence explicitly records that outcome.
- Distinguish findings from evidence gaps.
- Avoid proposing or performing business actions.

The application copies `evidence_gaps` from the tool result; it does not ask the model to author or replace this authoritative list.

## 6. Authorization and data boundaries

### 6.1 API authorization

Before the first provider call, the endpoint:

1. Resolves the authenticated principal from the server-side session.
2. Normalizes the requested Sample Number.
3. Calls `authorize_quality_sample` with permission `quality.inspections.read`.
4. Rejects a missing, unauthorized, or out-of-facility sample before invoking the provider.
5. Rolls back/releases the initial authorization transaction before model orchestration.

### 6.2 Tool authorization

The tool registry independently calls `authorize_quality_sample` for the principal and sample, requiring `quality.inspections.read`, before calling the existing `get_quality_sample_investigation` service.

The investigation service receives the organization identifier from the authenticated principal. The sample's facility is resolved through persisted business relationships. No organization or facility identifier is trusted from user or model input.

### 6.3 Tenant context and transaction handling

The shared database session/tenant-context implementation re-applies organization context at transaction begin using the authenticated request context held in the session metadata. The API also releases the read transaction before the final provider call. This avoids holding a database transaction open while waiting for the second model response.

The agent endpoint does not commit business data. Its database work is read-only at the application workflow level.

### 6.4 Prohibited capabilities

No model-callable tool is registered for:

- Arbitrary SQL, ORM, or direct database access.
- Filesystem, shell, arbitrary code, or generic HTTP access.
- Tenant/facility selection or authorization changes.
- Document/chunk retrieval or approval governance.
- Inspection result creation or modification.
- Disposition proposal, approval, rejection, or other decision.
- Quality hold placement or release.
- Batch release or any other MQT business mutation.

Existing deterministic MQT rules and human approval workflows remain authoritative.

## 7. Frontend behavior

The sample investigation panel is implemented in:

- `frontend/src/components/QualityAssistant.tsx`
- `frontend/src/api/quality.ts`

The API helper is `runQualityTeamAgentInvestigation(sampleNumber, question)`. It sends the request to `/api/v1/quality/agent/investigations` using `credentials: 'include'`, JSON content headers, and the `ef_csrf` cookie value in `X-CSRF-Token`.

The panel:

- Labels the capability **Quality Team Agent**.
- Uses the Sample Number supplied by the parent sample-investigation view.
- Accepts a question up to 2,000 characters.
- Disables submission while a request is running or the question is blank.
- Shows a loading state and safe API errors.
- Renders the summary, key findings, evidence gaps, and provider/model metadata.
- Labels the result as read-only analysis and explains that the agent cannot change inspection results, approve dispositions, or release holds.

The frontend does not send tenant, facility, or membership identifiers.

## 8. Implementation inventory

| Area | Repository path | Responsibility |
|---|---|---|
| API request/response and route | `backend/src/enterprise_flow_ai_api/api/v1/quality.py` | Request validation, pre-provider authorization, HTTP error mapping, response construction |
| Agent runtime | `backend/src/enterprise_flow_ai_api/services/mqt/quality_agent_runtime.py` | Two-call orchestration, strict tool/summary parsing, evidence-grounded summary |
| Tool registry | `backend/src/enterprise_flow_ai_api/services/mqt/quality_assistant_tools.py` | One-tool allow-list, typed input, authorization recheck, JSON-safe evidence mapping |
| Existing investigation service | `backend/src/enterprise_flow_ai_api/services/mqt/quality_inspection_service.py` | Authoritative MQT sample investigation |
| Auth and scope | `backend/src/enterprise_flow_ai_api/api/dependencies.py` | Authenticated principal and sample/facility authorization |
| Session tenant context | `backend/src/enterprise_flow_ai_api/db/session.py`, `backend/src/enterprise_flow_ai_api/db/tenant_context.py` | Transaction-local organization context |
| API client | `frontend/src/api/quality.ts` | Request, CSRF/session handling, typed response and error mapping |
| Sample panel | `frontend/src/components/QualityAssistant.tsx` | Question form, loading/error states, evidence summary rendering |

Relevant tests:

- `backend/tests/test_quality_agent_runtime.py`
- `backend/tests/test_quality_agent_api.py`
- `backend/tests/test_quality_assistant_tools.py`
- `backend/tests/test_document_rls_migration.py`
- `backend/tests/integration/test_document_rls_migration_postgres.py`
- `backend/tests/integration/test_database_security_postgres.py`
- `frontend/src/api/quality.test.ts`
- `frontend/src/components/QualityAssistant.test.tsx`
- `frontend/src/App.test.tsx`

## 9. Test coverage and reported validation

### 9.1 Automated coverage represented in the repository

The test suite covers the bounded tool registry and strict input contracts, valid tool dispatch, unknown tools, additional/model-supplied scope fields, Sample Number substitution, malformed final summaries, API response structure, provider error mapping, and authorization rejection before provider calls. PostgreSQL integration tests cover organization isolation, runtime-role access, tenant context, and retrieval-decision protections when run against the explicitly configured integration database.

Frontend tests cover the API helper and Quality Team Agent panel behavior.

### 9.2 Repository-owner-reported local results

The repository owner reported the following local results:

| Check | Reported result |
|---|---:|
| Focused Stage 10/RLS backend command | 16 passed |
| Full backend suite | 773 passed |
| Backend Ruff: `uv run ruff check .` | All checks passed |
| Frontend Vitest | 49 passed across 3 test files |
| Frontend ESLint: `npm run lint` | Passed |
| Frontend TypeScript/production build: `npm run build` | Passed |

These results were reported by the repository owner; they are not GitHub Actions results. The focused command included `tests/integration/test_document_rls_migration_postgres.py`, but the supplied output did not establish whether the PostgreSQL-specific test executed or was skipped. Do not interpret the 16-test result as proof of a dedicated PostgreSQL runtime-role security round trip.

## 10. Release acceptance gates still open

The following are separate validation gates and must not be marked complete without their own evidence:

| Gate | Current status | Evidence needed to close |
|---|---|---|
| Dedicated PostgreSQL RLS/privilege round trip | **Unverified** | Run the targeted integration checks against the explicitly approved dedicated test database using the intended runtime role; capture executed test results and role/ownership/grant assertions |
| Live Gemini provider validation | **Pending** | Authorized smoke test using configured provider access; verify tool selection, summary generation, provider/model metadata, timeout and malformed-response handling |
| Browser acceptance | **Pending** | Sign in as an authorized Quality Team user; run an in-scope sample; verify summary/findings/gaps and unauthorized/out-of-scope behavior |
| MQT non-mutation acceptance | **Pending** | Compare relevant business records before and after agent use and demonstrate no inspection, measurement, disposition, approval, or hold mutation |
| GitHub Actions | **No checks reported** | Actual workflow runs/check results attached to the PR |

No live provider call, browser acceptance, database migration, database privilege change, or database security round trip is implied by the reported local unit/frontend results.

## 11. Database migration and operational safeguards

The database security migration associated with the Stage 9 foundation is:

`backend/migrations/versions/7c4e9a1d2f60_add_document_rls_and_append_only_decisions.py`

It adds fail-closed organization row-level security for the scoped document/customer-quality-specification tables and append-only protection for retrieval decisions, with runtime-role privilege constraints. The migration is committed in the branch but has **not** been applied as part of the documentation update.

Do not apply migrations, install extensions, alter roles/grants, or run destructive reset/seed operations as part of documentation work. Any PostgreSQL integration or privilege verification must use the explicitly approved dedicated test database and an approved execution plan. Never run the migration rollback against a production database.

## 12. Known limitations and follow-on work

- Stage 10 supports one Sample Number per request; it is not a general multi-sample or batch-investigation agent.
- The model has one read-only tool and cannot choose a tenant, facility, or alternate sample.
- The Stage 10 agent response is based on structured MQT investigation records. It does not itself retrieve or cite approved quality documents; use the separate Stage 9 document-Q&A workflow for that capability.
- Evidence gaps are limited to those returned by the existing investigation service.
- AI output is advisory. Deterministic inspection results and human disposition/approval decisions remain the system of record.
- COA-specific lifecycle, batch retrieval, and authorization remain Release 6 scope; Stage 10 adds no COA-specific capability.
- A live provider evaluation and browser-level acceptance are still required before production-readiness claims.

## 13. Definition of done

Stage 10 implementation is documented as delivered on this branch. The Stage 10 release gate is not fully closed until the open acceptance items in Section 10 have been executed and evidenced. Keep implementation status, local test results, CI status, and live operational acceptance as separate statements in release notes and pull-request updates.
