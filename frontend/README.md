# EnterpriseFlow AI Frontend

The EnterpriseFlow AI frontend is the React and TypeScript user experience for the manufacturing quality application. It communicates with the FastAPI backend through versioned REST endpoints and relies on backend-managed authentication, authorization, and business rules.

## User experience

The frontend supports the Release 1 quality workflow, including:

- Quality sample and production-batch investigation.
- Inspection and measurement evidence review.
- Nonconformance and quality-hold context.
- AI-assisted investigation through the Quality Team Agent.
- Evidence citations and explicit insufficient-evidence responses.
- Human disposition review and controlled workflow actions.

The frontend presents business capabilities; it is not the authority for permissions, quality calculations, document governance, or disposition decisions. Those controls are enforced by backend services.

## Technology

- React
- TypeScript
- Vite
- Vitest for frontend tests
- ESLint for static checks

## Run locally

From the repository root:

```bash
cd frontend
npm install
npm run dev
```

The Vite development server runs on the configured local port and proxies API requests to the backend. Follow the [frontend and Microsoft Entra setup guide](../docs/developer/development/frontend-setup.md) for environment and sign-in configuration.

## Validation

From the `frontend/` directory:

```bash
npm run test
npm run lint
npm run build
```

Use the repository's current package scripts as the source of truth if these commands change.

## Related documentation

- [Release 1 business solution](../docs/developer/releases/release-1-quality-disposition/README.md)
- [Quality Team Agent roadmap](../docs/developer/releases/release-1-quality-disposition/quality-team-agent-requirements-and-roadmap.md)
- [Frontend setup and authentication](../docs/developer/development/frontend-setup.md)
- [System architecture](../docs/developer/architecture/README.md)
