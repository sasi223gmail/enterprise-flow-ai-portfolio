# EnterpriseFlow AI Frontend
### Business workflow experience for the Quality Team Agent

The React and TypeScript frontend is the user-facing layer of the manufacturing quality solution. It gives quality users a focused workspace to investigate operational records, review evidence, interact with the Quality Team Agent, and participate in controlled human workflows.

The frontend is intentionally not the authority for permissions, quality calculations, document governance, or disposition decisions. Those responsibilities remain in backend services.

## User and business capabilities

- Sample and production-batch investigation.
- Inspection plans, measurements, and recorded quality outcomes.
- Nonconformance and quality-hold context.
- Unified Quality Team Agent question-and-answer experience.
- Evidence citations, retrieved-source provenance, and insufficient-evidence responses.
- Customer and product context for applicable specifications.
- Human disposition review and controlled workflow actions.

## FDE integration boundary

The frontend demonstrates how an enterprise user experience integrates with a versioned API and backend-managed identity:

- Uses the FastAPI REST API under /api/v1.
- Uses backend-managed Microsoft Entra sessions; it does not store access tokens in browser application state.
- Sends business identifiers as lookup context, not as proof of authorization.
- Displays evidence and workflow state returned by the backend.
- Leaves authorization and consequential business rules to server-side services.

## Technology

- React
- TypeScript
- Vite
- Vitest for component and API tests
- ESLint for static checks
- Playwright for browser regression and authenticated evaluation

## Run locally

From the repository root:

~~~bash
cd frontend
npm install
npm run dev
~~~

Follow the [frontend and Microsoft Entra setup guide](../docs/developer/development/frontend-setup.md) for environment and sign-in configuration.

## Validation and evaluation

From frontend/:

~~~bash
npm run test
npm run lint
npm run build
~~~

The separate Playwright package under frontend/e2e/ includes:
- A 50-case deterministic frontend evaluation: 40 Unified Quality Team Agent cases and 10 Sample Investigation cases. API responses are mocked; this is not live AI quality measurement.
- Authenticated browser acceptance and a separate live Entra/Gemini evaluation against the guarded test environment.

See the [browser evaluation guide](e2e/README.md), [deterministic evaluation](e2e/QUALITY_EVALUATION.md), and [live evaluation](e2e/QUALITY_LIVE_EVALUATION.md).

## Related documentation

- [Release 1 business solution](../docs/developer/releases/release-1-quality-disposition/README.md)
- [Quality Team Agent roadmap](../docs/developer/releases/release-1-quality-disposition/quality-team-agent-requirements-and-roadmap.md)
- [System architecture](../docs/developer/architecture/README.md)
- [Frontend setup and authentication](../docs/developer/development/frontend-setup.md)
