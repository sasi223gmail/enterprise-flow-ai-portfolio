# Frontend Installation and Microsoft Entra Identity Configuration

This guide installs and runs the React + TypeScript Sample Investigation frontend and explains how Microsoft Entra OIDC `issuer` and `subject` claims are linked to an existing EnterpriseFlow user.

The frontend is a development client for the FastAPI backend. It does not authenticate directly with Microsoft, store access tokens, or connect to PostgreSQL. The backend owns the OIDC authorization-code flow, validates the ID token, resolves the external identity, and issues the HttpOnly application session cookie.

## 1. Prerequisites

Complete the backend and PostgreSQL setup in [Local Development Environment Setup](local-environment-setup.md) first.

Install:

- Node.js 22 LTS or another Node release supported by the Vite version in `frontend/package.json`.
- npm (included with Node.js).
- The repository dependencies and a working FastAPI + PostgreSQL environment.

Check the installed versions:

```bash
node --version
npm --version
```

Run the commands below from the WSL Ubuntu terminal, not Windows PowerShell, when the repository is stored in the WSL filesystem.

## 2. Install frontend dependencies

```bash
cd /home/sasi/projects/enterprise-flow-ai-portfolio/frontend
npm ci
```

Use `npm ci` to install the exact dependency tree recorded in `package-lock.json`. It does not modify the lockfile.

## 3. Configure the frontend callback destination

The root `.env` file is read by the backend. Confirm these local development settings are present:

```dotenv
ENVIRONMENT=development
FRONTEND_APP_URL=http://localhost:5173/
ENTRA_REDIRECT_URI=http://localhost:8000/api/v1/auth/callback
```

The two URLs serve different purposes:

- `ENTRA_REDIRECT_URI` is the backend callback registered in Microsoft Entra. It must exactly match the Web redirect URI in the app registration.
- `FRONTEND_APP_URL` is where the backend redirects the browser after it has completed authentication and created the application session.

Do not register the Vite URL as the Entra redirect URI. The browser starts login through the backend at `/api/v1/auth/login`; Microsoft returns to the FastAPI callback.

The frontend's Vite configuration proxies requests beginning with `/api` to `http://localhost:8000`. The frontend therefore uses relative API paths and does not need a frontend environment variable containing an Entra secret or client credential.

## 4. Start the backend

In a first Ubuntu terminal, start PostgreSQL and FastAPI using the backend startup procedure in [Local Development Environment Setup](local-environment-setup.md).

Confirm the API is available:

```bash
curl -i http://localhost:8000/health
```

Keep the backend terminal running.

## 5. Start the frontend

Open a second Ubuntu terminal:

```bash
cd /home/sasi/projects/enterprise-flow-ai-portfolio/frontend
npm run dev
```

Open:

- Frontend: http://localhost:5173/
- Backend OpenAPI: http://localhost:8000/docs

The frontend development server listens on `localhost:5173`. Its `/api` proxy forwards API calls to FastAPI on port 8000.

To stop the frontend, press Ctrl+C in its terminal.

## 6. Verify frontend quality checks

From the frontend directory:

```bash
npm run test
npm run lint
npm run build
```

- `test` runs the Vitest unit and component tests.
- `lint` runs ESLint.
- `build` runs the TypeScript build and creates the production frontend bundle in `frontend/dist/`.

## 7. Microsoft Entra OIDC: issuer and subject

EnterpriseFlow identifies an external login using the pair `(issuer, subject)`. These values come from the validated ID token returned by Microsoft Entra. They are not values to invent or derive from a user's email address.

### Issuer (`iss`)

For this application's tenant-specific Microsoft Entra v2.0 authority, the expected issuer is:

```text
https://login.microsoftonline.com/<ENTRA_TENANT_ID>/v2.0
```

Replace `<ENTRA_TENANT_ID>` with the tenant GUID used in the root `.env` setting `ENTRA_TENANT_ID`.

The backend retrieves the tenant's OpenID Connect discovery document at:

```text
https://login.microsoftonline.com/<ENTRA_TENANT_ID>/v2.0/.well-known/openid-configuration
```

It checks that the discovery document's `issuer` exactly matches the expected tenant-specific issuer. It then validates the ID token's `iss` claim against that discovered issuer. Do not use `common`, `organizations`, a display name, or an issuer copied from a different tenant for this single-tenant configuration.

### Subject (`sub`)

The subject is the opaque `sub` claim in the validated ID token. It identifies the authenticated subject within the OIDC issuer/client context.

Important distinctions:

- `sub` is not the user's email address.
- `sub` is not the user's UPN or display name.
- `sub` is not the Microsoft Entra directory object ID (`oid`).
- Do not calculate, normalize, or manually substitute one of those values for `sub`.

The application requires a pre-provisioned identity link. A successful Microsoft login alone does not automatically create an EnterpriseFlow user or grant organization membership.

### Where the pair is configured

The mapping is stored in PostgreSQL table `identity.user_identity_links`:

| Column | Value |
|---|---|
| `user_id` | Existing EnterpriseFlow `identity.users.id` for the person |
| `provider` | The provider code used by the identity-provisioning process |
| `issuer` | Exact tenant-specific `iss` value |
| `subject` | Exact `sub` value from the ID token |
| `email` | Optional email attribute for reference |
| `email_verified` | Whether the provider asserted the email as verified |

The database enforces uniqueness on `(issuer, subject)`. Link the pair to the intended existing user, who must also have exactly one active organization membership for this login flow. The user, membership, and organization must all be active.

Create or update this mapping through the project's approved identity provisioning/administration process. Do not insert a guessed subject, use an email address as the subject, or create a second mapping for the same issuer/subject pair. Do not make manual production database changes.

### How to obtain the correct subject

Use the `sub` claim from an ID token issued to this exact Entra app registration and tenant. Obtain it through a controlled local development identity-provisioning/debugging procedure that reads the validated ID-token claims. Treat the ID token as a credential: never paste it into chat, tickets, source control, logs, or an untrusted online decoder.

The backend already validates the token signature, issuer, audience, expiry, issued-at time, nonce, and presence of `sub` before it attempts to resolve the local identity. If no matching `(issuer, subject)` link exists—or if the identity does not resolve to exactly one active membership—the callback returns HTTP 403 with a generic access-not-configured message.

### Troubleshooting

- **Microsoft returns an Entra redirect/registration error:** check that the app registration has the exact Web redirect URI `http://localhost:8000/api/v1/auth/callback`.
- **Backend reports identity provider not configured:** check that `ENTRA_TENANT_ID`, `ENTRA_CLIENT_ID`, `ENTRA_CLIENT_SECRET`, and `OIDC_ENCRYPTION_KEY` are present in the root `.env`. Do not share their values.
- **Login reaches EnterpriseFlow but returns 403:** verify that the exact ID-token `iss` and `sub` pair is linked to the intended active EnterpriseFlow user, and that the user has exactly one active organization membership.
- **Issuer validation fails:** verify the tenant ID and that the discovery document's issuer is exactly `https://login.microsoftonline.com/<ENTRA_TENANT_ID>/v2.0`.
- **Login succeeds but the frontend does not show the session:** verify `FRONTEND_APP_URL=http://localhost:5173/`, that both servers are running, and that the browser is using `localhost` consistently rather than mixing `localhost` and `127.0.0.1`.

Never troubleshoot by disabling issuer, audience, signature, nonce, or subject validation.

## 8. Authentication flow summary

1. The user selects **Sign in with Microsoft** in the frontend.
2. The browser navigates to the FastAPI login endpoint.
3. FastAPI creates a short-lived OIDC transaction and redirects to the tenant-specific Microsoft Entra authorization endpoint.
4. Entra redirects the authorization response to the registered FastAPI callback.
5. FastAPI exchanges the authorization code using PKCE, validates the ID token, and reads `iss` and `sub`.
6. FastAPI resolves the exact identity-link pair to an existing active EnterpriseFlow user and active organization membership.
7. FastAPI creates the application session and sets the HttpOnly session cookie, then redirects to the Vite frontend.
8. The frontend calls `GET /api/v1/auth/session` to display safe user and organization information.

The frontend never receives or stores the Entra client secret or ID token. The session cookie is managed by the backend.
