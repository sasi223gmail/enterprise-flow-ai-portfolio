# Quality Team Agent — 50-case deterministic frontend evaluation

This suite is one part of the portfolio's evaluation strategy. It validates deterministic frontend behavior against mocked API contracts. It is intentionally separate from live Entra/Gemini/retrieval evaluation and from operational business-impact measurement.

This evaluation suite contains exactly 50 deterministic Playwright browser cases:

| Suite | Cases | Scope |
|---|---:|---|
| Unified Quality Team Agent | 40 | General MQT questions, sample/batch/customer context, citations, abstention, error handling, read-only behavior |
| Sample Investigation | 10 | Sample identity, manufacturing traceability, inspection plan, measurements, nonconformance, hold, evidence gaps |
| **Total** | **50** | |

## Run

From the repository root, ensure the frontend dependencies and Playwright Chromium are installed:

```bash
cd /home/sasi/projects/enterprise-flow-ai-portfolio/frontend/e2e
npm install
npx playwright install chromium
npx playwright test --config=playwright.evaluation.config.ts
```

The evaluation config starts the Vite frontend automatically. The suite stubs the session, customer list, and quality API responses, so it does not require Entra sign-in, a running backend, Gemini credentials, or a database. These are deterministic frontend regression tests, not live AI retrieval tests.

The custom reporter writes a sanitized evaluation record to:

```
frontend/e2e/test-results/quality-agent-evaluation.json
```

Override the output path with `QUALITY_EVAL_OUTPUT`. Set `GIT_COMMIT_SHA` to the commit being evaluated.

## Business metrics integration

The generated JSON follows the existing offline business-metrics input contract. Since these browser tests use mocked APIs, the report measures frontend case pass rate and browser-observed test duration only. Retrieval success, evidence coverage, citation validity, and provider failure rate are intentionally unavailable for this mocked suite; it does not claim to measure real Gemini or retrieval quality.

Run the existing aggregator from the backend directory:

```bash
cd /home/sasi/projects/enterprise-flow-ai-portfolio/backend
uv run python scripts/report_quality_business_metrics.py ../frontend/e2e/test-results/quality-agent-evaluation.json
```

## Safety

The suite is deterministic and read-only. It does not contact production services, change quality records, run migrations, seed/reset data, approve/revoke documents, propose dispositions, or release holds.

The existing authenticated E2E acceptance suite remains separate. Run its live scenarios only against the guarded test database and designated test identity described in `README.md`. A future live evaluation should be separately labelled and should capture actual source IDs, citations, provider outcome, and end-to-end request timing.


## Separate live Entra/Gemini evaluation

A separate live suite is available through playwright.live.config.ts and QUALITY_LIVE_EVALUATION.md. It reuses the real Entra auth setup, makes real browser requests to the backend assistant endpoint, and records API and browser end-to-end latency separately. It does not change this 50-case mocked regression suite or its reporter. The live suite requires a guarded test database and already-approved retrieval evidence; it never approves documents or mutates quality records.
