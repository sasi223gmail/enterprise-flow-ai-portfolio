# Quality Team Agent — Browser Evaluation and Acceptance

This isolated Playwright package contains three distinct forms of browser validation for the manufacturing quality solution. They are deliberately separated because they answer different questions:

| Evaluation | What it validates | What it does not establish |
|---|---|---|
| Deterministic 50-case frontend evaluation | 40 Unified Quality Team Agent + 10 Sample Investigation cases using mocked API responses | Live Gemini quality, retrieval accuracy, customer acceptance, or ROI |
| Authenticated browser acceptance | Selected end-to-end workflows against the guarded local test environment | Production readiness or customer deployment |
| Live Entra/Gemini evaluation | Real authenticated browser requests through the backend, provider, and governed retrieval path | Customer outcomes; citation structure alone does not prove semantic relevance |

The suite supports the portfolio's FDE measurement story: validate user-facing behavior, separately observe the real AI path, and avoid conflating test pass rates with business outcomes.

## Safety and authentication contract

- Uses the local application at http://localhost:5173 and the populated enterpriseflow_portfolio_test_db.
- The auth.setup.ts project reuses a valid saved Entra browser session when available. If no valid session exists, it opens the Microsoft Entra sign-in flow and saves the authenticated browser state locally.
- The standalone smoke tests replace the session endpoint with a deterministic test fixture after the Entra setup project has completed. Those tests do not perform a second Entra login.
- No credentials or browser-state files are committed. The saved state is ignored by Git.
- Defaults to Stage 10 sample SMP-BAT-2026-000310-001; override with PLAYWRIGHT_SAMPLE_NUMBER.
- The live scenario tests use SMP-BAT-2026-000310-001 (NS-DARK-70) and SMP-BAT-2026-000318-001 (NS-CHIPS).
- Most UI and HTTP error permutations are deterministic browser/API stubs. TC-49 and TC-50 exercise the live Quality Team Agent API and Gemini provider.
- The suite is read-only. It does not seed/reset data, run migrations, approve/revoke governance, change dispositions, release holds, or mutate batches.
- Never run against production or the application database.

## Prerequisites

The normal backend configuration defaults to enterpriseflow_portfolio_db. Do not use that default for E2E acceptance tests. Start a dedicated API process using the guarded launcher below; it explicitly overrides DATABASE_NAME with the configured DATABASE_TESTDB_NAME, validates the target, and refuses to start if the application password is missing or the portfolio database is selected. It does not run migrations or seed data.

The Stage 10 frontend scenario dataset must already exist in the test database. Verify it using:

~~~bash
cd /home/sasi/projects/enterprise-flow-ai-portfolio/backend
psql -h 127.0.0.1 -p 5433 -U postgres -d enterpriseflow_portfolio_test_db \
  -f scripts/sql/verify_stage10_frontend_scenarios.sql
~~~

In terminal 1, start the test-database API:

~~~bash
cd /home/sasi/projects/enterprise-flow-ai-portfolio/backend
bash scripts/run_stage9_test_api.sh
~~~

In terminal 2, start the Vite frontend:

~~~bash
cd /home/sasi/projects/enterprise-flow-ai-portfolio/frontend
npm run dev -- --host 127.0.0.1
~~~

The Playwright base URL remains http://localhost:5173; Vite proxies API requests to the test-database API on port 8000. Stop any existing API process using port 8000 before starting this launcher. Do not run the portfolio API and test API on the same port.

## Install and run

~~~bash
cd /home/sasi/projects/enterprise-flow-ai-portfolio/frontend/e2e
npm install
npx playwright install chromium
npm test
~~~

The first run opens a browser for Microsoft Entra sign-in if there is no valid saved session. Complete sign-in using the designated test identity. Playwright writes session state to playwright/.auth/user.json; this file is excluded by the local .gitignore.

To run only deterministic browser tests and avoid live Gemini calls:

~~~bash
npx playwright test tests/customer-quality-assistant.smoke.spec.ts
npx playwright test tests/quality-assistant.spec.ts --grep-invert "TC-49|TC-50"
~~~

To run only the two live Stage 10 scenarios:

~~~bash
npx playwright test tests/quality-assistant.spec.ts --grep "TC-49|TC-50"
~~~

Optional settings:

~~~bash
PLAYWRIGHT_BASE_URL=http://localhost:5173
PLAYWRIGHT_SAMPLE_NUMBER=SMP-BAT-2026-000310-001
~~~

TC-49 validates an evidence-grounded answer using the approved four-requirement NS-DARK-70 specification. TC-50 validates abstention for NS-CHIPS because its approved specification has zero structured requirement rows. The tests intentionally do not hard-code generated answer wording.

## Separate 50-case frontend regression evaluation

The deterministic evaluation suite is separate from the authenticated acceptance suite. It stubs the session, customer lookup, and quality API boundaries, so it does not require Entra sign-in, a backend process, Gemini credentials, or a database.

See [QUALITY_EVALUATION.md](QUALITY_EVALUATION.md) for the 40/10 split, generated JSON report, and business-metrics integration. Run it from this directory:

~~~bash
npx playwright test --config=playwright.evaluation.config.ts
~~~

## Test interpretation

A deterministic case passing means its defined frontend/API-contract assertions passed against the fixtures. It does not mean the live assistant retrieved the right evidence or that a user completed an investigation faster.

The live evaluation is separately configured and documented in [QUALITY_LIVE_EVALUATION.md](QUALITY_LIVE_EVALUATION.md). It uses the real Entra auth setup, browser, backend assistant endpoint, Gemini provider, and governed retrieval path. Run it only against the guarded test environment with curated approved evidence.
