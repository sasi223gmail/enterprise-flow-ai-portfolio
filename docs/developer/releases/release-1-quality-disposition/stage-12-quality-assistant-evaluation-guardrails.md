# Stage 12 — Quality Assistant Evaluation and Guardrails

**Release:** 1 — AI-Assisted Manufacturing Quality Disposition  
**Branch:** `feature/stage-12-quality-assistant-evaluation-guardrails`  
**Status:** Deterministic answer validation, adversarial tests, and golden evaluation fixtures committed; runtime validation pending  
**Depends on:** Stages 10 and 11

## 1. Outcome

Establish repeatable evidence-grounding, authorization, safety, and reliability checks for the Quality Team Assistant before the end-to-end demonstration is accepted.

## 2. Implemented deterministic checks

- Empty generated answers are rejected.
- Answers without source references are rejected.
- Unknown citation identifiers are rejected.
- First-person assistant claims that it approved, rejected, released, cleared, placed, or removed a business control are rejected.
- Rejected responses are replaced with a safe insufficient-verification message and an explicit evidence gap.
- Request trace ID, organization/facility scope, sample identifier, source IDs, provider/model, elapsed time, and validation outcome are logged. Raw document content, prompts, tokens, and secrets are not logged.

## 3. Evaluation dimensions and golden cases

Golden fixture file: `backend/tests/fixtures/quality_assistant_golden_cases.json`.

Cases cover:
- Failed measurement with an approved specification.
- Active quality hold.
- No approved document match.
- Revoked retrieval approval.
- Prompt injection embedded in document content.
- A matching document belonging to another facility.

Deterministic unit tests cover citation allow-list validation, missing/unknown citations, empty answers, and prohibited first-person business-action claims. Prompt-injection tests verify that the system instruction explicitly treats retrieved evidence as untrusted data.

Do not use an LLM judge as the sole acceptance gate. Security and business invariants must be asserted deterministically.

## 4. Security and operational boundaries

- Existing authenticated sample authorization remains the source of tenant/facility scope.
- Retrieval only returns the latest-approved chunk set; revoked sources are excluded.
- No general-purpose SQL, filesystem, shell, or arbitrary HTTP tool exists.
- The assistant cannot approve/reject a disposition or release a quality hold.
- Provider timeout and configuration errors are mapped to safe API errors.
- Query size, retrieval result count, embedding dimension, and provider timeout are bounded.
- No cross-request conversational memory is persisted.

## 5. Required remaining tests

- PostgreSQL integration tests for cross-tenant and cross-facility retrieval.
- Revocation and superseded-version exclusion against real database rows.
- Authenticated API tests including CSRF and permission failures.
- Live-provider smoke tests, separately labelled from deterministic fake-provider tests.
- Frontend test/build/lint and backend test/lint results from the actual branch head.
- Human review of golden-case outputs; fixtures alone do not demonstrate live model quality.

## 6. Stage gate

Do not claim production readiness from unit tests or a successful local demonstration. Live Gemini calls, database integration tests, deployment security, monitoring, and operational recovery must be reported separately when exercised.

## 7. Current implementation status

Stage 12 code and test fixtures are committed on this branch. Runtime execution has not been performed by this change process. Authorization integration coverage, full test execution, live-provider evaluation, and owner acceptance remain pending.
