# Release 1 Quality Team Assistant — Stage 9–13 Resume Checklist

**Purpose:** Branch map, implementation status, and safe validation sequence.

## 1. Branch and PR map

| Stage | Branch | PR |
|---|---|---|
| 9 — MQT quality RAG | `feature/stage-9-rag-mqt-quality` | [#2](https://github.com/sasi223gmail/enterprise-flow-ai-portfolio/pull/2) |
| 10 — Authorized tools | `feature/stage-10-quality-assistant-tools` | [#3](https://github.com/sasi223gmail/enterprise-flow-ai-portfolio/pull/3) |
| 11 — Orchestration and UI | `feature/stage-11-quality-assistant-orchestration` | [#4](https://github.com/sasi223gmail/enterprise-flow-ai-portfolio/pull/4) |
| 12 — Evaluation and guardrails | `feature/stage-12-quality-assistant-evaluation-guardrails` | [#5](https://github.com/sasi223gmail/enterprise-flow-ai-portfolio/pull/5) |
| 13 — End-to-end demo | `feature/stage-13-quality-assistant-e2e-demo` | [#6](https://github.com/sasi223gmail/enterprise-flow-ai-portfolio/pull/6) |

The branches are cumulative and the PRs remain drafts. Review, test, and merge strictly in order. After each merge, inspect the next PR's diff against the updated `main`; if GitHub squash-merges or rebases, refresh the next branch onto the new `main` before merging to avoid duplicate prior-stage changes.

## 2. Code now present

### Stage 10
- Strict read-only tool registry.
- Authenticated Sample Number investigation tool using existing MQT authorization and investigation services.
- Tool schemas and tests for unknown tools, extra fields, and bounded input.

### Stage 11
- Approved MQT vector retrieval with latest approval-decision enforcement.
- Exact source version/chunk/page/section provenance.
- Organization and sample-facility scope filtering.
- Authenticated `POST /api/v1/quality/assistant/investigations` endpoint.
- Bounded orchestration using provider-neutral Gemini embeddings and text generation.
- Structured citations and evidence gaps.
- React Quality Team Assistant panel, API client, and component test.

### Stage 12
- Deterministic validation for empty/uncited answers, unknown citations, and first-person claims of business actions.
- Safe fallback response for failed validation.
- Trace-oriented structured log metadata without raw evidence/prompts/secrets.
- Golden evaluation fixtures and adversarial prompt-injection tests.

### Stage 13
- Read-only `backend/scripts/smoke_test_quality_assistant_demo.py` to verify an existing failed sample, active hold, assistant response, and approved-document citation.
- Runbook for the human disposition and approval steps.

## 3. Important validation caveats

- GitHub code and documentation have been committed, but this change process did not execute backend tests, frontend tests, Ruff, TypeScript build, or live Gemini calls. Treat all runtime behavior as **unverified until run locally**.
- The new RAG retrieval query has not yet been exercised against PostgreSQL with real approved/revoked chunk sets. Verify the SQL joins and authorization boundaries in the dedicated integration-test database.
- The new UI has a component test, but the full App test suite/build has not been run.
- The Stage 9 migration/pgvector readiness statements must be reconciled against current read-only database evidence before migrations or extension changes.
- The assistant does not execute disposition, approval, or hold-release operations. Those are human steps through existing quality APIs and deterministic services.

## 4. Suggested validation order

1. Review and validate Stage 9 PR #2. Do not apply migrations or install pgvector without separate explicit approval.
2. On Stage 10, run backend tests/lint and inspect tool authorization tests.
3. On Stage 11, run backend tests/lint, frontend tests/lint/build, then test the assistant with one synthetic failed sample and one approved MQT quality document.
4. On Stage 12, run deterministic guardrail tests and PostgreSQL tests for revoked/cross-facility/cross-tenant retrieval.
5. On Stage 13, run the smoke script against a synthetic failed sample and verify the human disposition approval and hold release separately.
6. Update each stage document with exact commands, test counts, commit SHA, environment, and failures before marking it complete.

## 5. Demo smoke-test environment

Set these environment variables in Ubuntu Bash from the backend directory. Do not commit or paste cookie values into source control.

```bash
export EF_DEMO_API_BASE_URL="http://localhost:8000"
export EF_DEMO_SESSION_COOKIE="<ef_session cookie>"
export EF_DEMO_CSRF_TOKEN="<ef_csrf token>"
export EF_DEMO_SAMPLE_NUMBER="SMP-BAT-2026-000125-001"
export EF_DEMO_REQUIRE_DOCUMENT_SOURCE="1"
uv run python scripts/smoke_test_quality_assistant_demo.py
```

The sample identifier is an example from repository seed conventions; confirm it exists before running. The script is read-only and requires a pre-existing FAILED inspection, nonconformance, ACTIVE hold, and approved embedded MQT quality-document chunk.

## 6. Product boundaries

- RAG remains MQT quality-document-only.
- Embeddings remain `gemini-embedding-2`, exactly 768 dimensions.
- Retrieval requires explicit approval of the exact source document version/chunk set.
- The server derives tenant and facility authorization from the authenticated sample lookup.
- No arbitrary SQL, filesystem, shell, or open-ended HTTP tool is exposed.
- No AI-only disposition, approval, or hold release.
- Deterministic MQT business rules and authorized human decisions remain authoritative.
- No production-readiness claim from a local smoke test.
