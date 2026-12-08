# Stage 10 Quality Team Agent browser acceptance tests

Isolated Playwright package for the Stage 10 MQT Quality Team Agent. It does not change the main frontend package or lockfile.

## Safety and authentication contract

- Uses the local application at `http://localhost:5173` and the populated `enterpriseflow_portfolio_test_db`.
- The `auth.setup.ts` project reuses a valid saved Entra browser session when available. If no valid session exists, it opens the Microsoft Entra sign-in flow and saves the authenticated browser state locally.
- The standalone smoke tests replace the session endpoint with a deterministic test fixture after the Entra setup project has completed. Those tests do not perform a second Entra login.
- No credentials or browser-state files are committed. The saved state is ignored by Git.
- Defaults to Stage 10 sample `SMP-BAT-2026-000310-001`; override with `PLAYWRIGHT_SAMPLE_NUMBER`.
- The live scenario tests use `SMP-BAT-2026-000310-001` (NS-DARK-70) and `SMP-BAT-2026-000318-001` (NS-CHIPS).
- Most UI and HTTP error permutations are deterministic browser/API stubs. TC-49 and TC-50 exercise the live Quality Team Agent API and Gemini provider.
- The suite is read-only. It does not seed/reset data, run migrations, approve/revoke governance, change dispositions, release holds, or mutate batches.
- Never run against production or the application database.

## Prerequisites

The normal backend configuration defaults to `enterpriseflow_portfolio_db`. Do not use that default for E2E acceptance tests. Start a dedicated API process using the guarded launcher below; it explicitly overrides `DATABASE_NAME` with the configured `DATABASE_TESTDB_NAME`, validates the target, and refuses to start if the application password is missing or the portfolio database is selected. It does not run migrations or seed data.

The Stage 10 frontend scenario dataset must already exist in the test database. Verify it using:

```bash
cd /home/sasi/projects/enterprise-flow-ai-portfolio/backend
psql -h 127.0.0.1 -p 5433 -U postgres -d enterpriseflow_portfolio_test_db \
  -f scripts/sql/verify_stage10_frontend_scenarios.sql
```

In terminal 1, start the test-database API:

```bash
cd /home/sasi/projects/enterprise-flow-ai-portfolio/backend
bash scripts/run_stage9_test_api.sh
```

In terminal 2, start the Vite frontend:

```bash
cd /home/sasi/projects/enterprise-flow-ai-portfolio/frontend
npm run dev -- --host 127.0.0.1
```

The Playwright base URL remains `http://localhost:5173`; Vite proxies API requests to the test-database API on port 8000. Stop any existing API process using port 8000 before starting this launcher. Do not run the portfolio API and test API on the same port.

## Install and run

```bash
cd /home/sasi/projects/enterprise-flow-ai-portfolio/frontend/e2e
npm install
npx playwright install chromium
npm test
```

The first run opens a browser for Microsoft Entra sign-in if there is no valid saved session. Complete sign-in using the designated test identity. Playwright writes session state to `playwright/.auth/user.json`; this file is excluded by the local `.gitignore`.

To run only deterministic browser tests and avoid live Gemini calls:

```bash
npx playwright test tests/customer-quality-assistant.smoke.spec.ts
npx playwright test tests/quality-assistant.spec.ts --grep-invert "TC-49|TC-50"
```

To run only the two live Stage 10 scenarios:

```bash
npx playwright test tests/quality-assistant.spec.ts --grep "TC-49|TC-50"
```

Optional settings:

```bash
PLAYWRIGHT_BASE_URL=http://localhost:5173
PLAYWRIGHT_SAMPLE_NUMBER=SMP-BAT-2026-000310-001
```

TC-49 validates an evidence-grounded answer using the approved four-requirement NS-DARK-70 specification. TC-50 validates abstention for NS-CHIPS because its approved specification has zero structured requirement rows. The tests intentionally do not hard-code generated answer wording.

## Separate 50-case frontend regression evaluation

The new deterministic evaluation suite is separate from the authenticated acceptance suite described above. It contains 40 Unified Quality Team Agent cases and 10 Sample Investigation cases. It stubs the frontend API boundary and does not require Entra sign-in, a backend process, Gemini credentials, or a database.

See [QUALITY_EVALUATION.md](QUALITY_EVALUATION.md) for the test split, command, generated JSON report, and business-metrics integration.

Run it from this directory:

```bash
npx playwright test --config=playwright.evaluation.config.ts
```

## Test interpretation

The suite contains 50 named sample-investigation acceptance cases, two standalone-workspace tests, and three customer-quality-assistant smoke tests. The separate auth-setup project may reuse a saved Entra session or require interactive Entra sign-in. TC-49 and TC-50 call the real backend/Gemini path; the other assistant response and error permutations use deterministic browser/API stubs.

HTML report:

```bash
npm run test:report
```
