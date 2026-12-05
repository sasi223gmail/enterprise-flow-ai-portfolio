# Stage 9 browser acceptance tests

Isolated Playwright package for the Stage 9 MQT Quality Assistant. It does not change the main frontend package or lockfile.

## Safety contract

- Uses the local app at `http://localhost:5173` and the populated `enterpriseflow_portfolio_test_db`.
- Sign in interactively with the designated test Entra identity. No credentials or browser-state files are committed.
- Defaults to sample `SMP-BAT-2026-000242-001`; override with `PLAYWRIGHT_SAMPLE_NUMBER`.
- Most assistant response/error permutations are deterministic browser/API stubs. TC-48, TC-49 and TC-50 exercise the live backend/Gemini path.
- No seed/reset/migration/governance approval/revocation/disposition/hold/batch mutation is performed.
- Never run against production or the application database.

## Prerequisites

Start the backend against `enterpriseflow_portfolio_test_db` and the Vite frontend in separate terminals. Verify the backend database target before testing.

## Install and run

```bash
cd /home/sasi/projects/enterprise-flow-ai-portfolio/frontend/e2e
npm install
npx playwright install chromium
npm test
```

The first run opens a browser for Microsoft Entra sign-in. Complete sign-in using the designated test identity. Playwright writes session state to `playwright/.auth/user.json`; this file is excluded by the local `.gitignore`.

Optional settings:

```bash
PLAYWRIGHT_BASE_URL=http://localhost:5173
PLAYWRIGHT_SAMPLE_NUMBER=SMP-BAT-2026-000242-001
```

The three live Gemini cases may incur provider usage. Other assistant response/error permutations are intercepted at the browser boundary.

## Test interpretation

There are 50 named browser cases. TC-48 compares the read-only investigation API response before and after an actual assistant request. It complements, but does not replace, independent database-level before/after verification. Existing PostgreSQL integration tests remain authoritative for authorization and governance lifecycle behavior.

HTML report:

```bash
npm run test:report
```
