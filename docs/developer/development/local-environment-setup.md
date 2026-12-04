# Local Development Environment Setup

This guide covers the one-time installation and configuration of the independent EnterpriseFlow AI Portfolio development environment, followed by the normal one-command startup workflow.

The Portfolio runs its own PostgreSQL 18 container, database, roles, and persistent Docker volume. It does not use the separate EnterpriseFlow AI Platform database or Keycloak container. Local API authentication is configured through Microsoft Entra ID; Keycloak is not part of this environment.

## 1. Prerequisites

Install or configure the following on Windows 11 with WSL2 / Ubuntu 24.04 (or an equivalent Linux development environment):

- Docker Desktop with the WSL2 backend and Docker CLI integration enabled for the Ubuntu distribution.
- Docker Compose v2 (the docker compose command).
- Git.
- Python 3.12.
- uv, the Python project and environment manager: https://docs.astral.sh/uv/
- OpenSSL, for generating local secrets.
- A Microsoft Entra app registration if you intend to exercise the OIDC login flow.

Start Docker Desktop's engine when needed. The Docker Desktop window does not have to remain visibly open, but the Docker engine must be running and reachable from Ubuntu.

In the Ubuntu terminal, use the default Docker context for the current WSL integration:

    docker context use default
    docker version
    docker compose version

Do not switch to the desktop-linux context in this Ubuntu setup; that context previously failed to initialize in this environment.

## 2. Get the repository

If the repository has not already been cloned:

    cd $HOME/projects
    git clone https://github.com/sasi223gmail/enterprise-flow-ai-portfolio.git
    cd $HOME/projects/enterprise-flow-ai-portfolio

If it is already cloned, use the existing directory:

    cd $HOME/projects/enterprise-flow-ai-portfolio
    git pull --ff-only origin main

## 3. Create the local environment file

The application reads its root-level .env file. Docker Compose also reads this file for the PostgreSQL administrator and application-role passwords.

Confirm that Git ignores it before entering secrets:

    cd $HOME/projects/enterprise-flow-ai-portfolio
    git check-ignore .env

The expected output is .env. Do not commit or share this file.

Generate three independent passwords. Run each command separately and copy each result directly into the corresponding entry in .env; do not put the generated values in shell history or documentation.

    openssl rand -hex 32
    openssl rand -hex 32
    openssl rand -hex 32

Create the file:

    vi $HOME/projects/enterprise-flow-ai-portfolio/.env

Add the following settings, replacing each placeholder with a locally generated secret or the values from your Microsoft Entra app registration:

    # Application
    ENVIRONMENT=development

    # Microsoft Entra ID — use values from the app registration
    ENTRA_TENANT_ID=<your-tenant-id>
    ENTRA_CLIENT_ID=<your-application-client-id>
    ENTRA_CLIENT_SECRET=<your-client-secret>
    ENTRA_REDIRECT_URI=http://localhost:8000/api/v1/auth/callback
    ENTRA_SCOPES=openid profile email
    OIDC_ENCRYPTION_KEY=<your-local-oidc-encryption-key>

    # Portfolio PostgreSQL connection
    DATABASE_HOST=127.0.0.1
    DATABASE_PORT=5433
    DATABASE_NAME=enterpriseflow_portfolio_db
    DATABASE_USER=ef_portfolio_app_user
    EF_APP_PASSWORD=<unique-application-role-password>

    # Alembic migration connection
    MIGRATION_USER=ef_portfolio_migration_user
    EF_MIGRATION_PASSWORD=<unique-migration-role-password>

    # PostgreSQL container bootstrap administrator
    EF_PORTFOLIO_POSTGRES_ADMIN_PASSWORD=<unique-local-postgres-admin-password>

    # Session policy defaults (optional; these are the application defaults)
    SESSION_IDLE_TIMEOUT_MINUTES=15
    SESSION_ABSOLUTE_TIMEOUT_HOURS=8

Keep the three database passwords distinct. The administrator password is used only to initialize and administer the local container. The API uses the application role. Schema migrations use the migration role.

For OIDC login, configure the Entra app registration's Web redirect URI to exactly:

    http://localhost:8000/api/v1/auth/callback

The Entra tenant ID, client ID, and client secret must correspond to that registration. Keep all secrets private. If you are only starting the API without testing Entra login, authentication may remain unconfigured; protected login flows will not be usable until valid Entra values are supplied.

## 4. Install Python dependencies

    cd $HOME/projects/enterprise-flow-ai-portfolio/backend
    uv sync --dev

This creates or updates the backend virtual environment and installs the application dependencies plus the development tools declared by backend/pyproject.toml, including pytest and Ruff.

## 5. Validate and initialize the independent PostgreSQL service

From the repository root:

    cd $HOME/projects/enterprise-flow-ai-portfolio
    docker compose config --quiet
    sh -n docker/postgres/init/01-create-roles.sh
    docker compose up -d
    docker compose ps

Wait until the container reports healthy:

    for i in $(seq 1 30); do
      STATUS=$(docker inspect --format='{{.State.Health.Status}}' enterprise-flow-ai-portfolio-postgres 2>/dev/null || true)
      if [ "$STATUS" = "healthy" ]; then
        echo "Portfolio PostgreSQL is healthy."
        break
      fi
      echo "Waiting for Portfolio PostgreSQL... ($i/30)"
      sleep 2
    done

    if [ "$STATUS" != "healthy" ]; then
      echo "ERROR: Portfolio PostgreSQL did not become healthy."
      docker compose logs --tail=100 postgres
      exit 1
    fi

The first initialization of the named volume creates the database and the two login roles:

- ef_portfolio_app_user — used by the API at runtime.
- ef_portfolio_migration_user — used for database migrations.

The initialization scripts in docker/postgres/init/ are run by the official PostgreSQL image only when the database data directory is first initialized. Editing those scripts later does not rerun them against an existing volume. Do not delete the volume to force initialization; preserve existing database data. Apply any future role or permission changes through a separately reviewed procedure.

The service is exposed only on the local host at 127.0.0.1:5433. Its persistent data is stored in the Docker volume enterprise_flow_ai_portfolio_postgres_data.

## 6. Verify database connectivity

From the backend directory, test the API's configured application-role connection:

    cd $HOME/projects/enterprise-flow-ai-portfolio/backend
    uv run python -c "from sqlalchemy import URL, create_engine, text; from enterprise_flow_ai_api.core.config import get_settings; s=get_settings(); u=URL.create('postgresql+psycopg', username=s.database_user, password=s.database_password.get_secret_value(), host=s.database_host, port=s.database_port, database=s.database_name); e=create_engine(u); c=e.connect(); print('DATABASE CONNECTED:', c.execute(text('SELECT current_database(), current_user')).one()); c.close(); e.dispose()"

Expected identity:

    ('enterpriseflow_portfolio_db', 'ef_portfolio_app_user')

This verifies connectivity and credentials; it does not create application schemas or tables.

## 7. Connect with DBeaver (optional)

Create a PostgreSQL connection for the application role:

| Setting | Value |
|---|---|
| Connection name | EnterpriseFlow AI Portfolio |
| Host | localhost |
| Port | 5433 |
| Database | enterpriseflow_portfolio_db |
| Username | ef_portfolio_app_user |
| Password | Value of EF_APP_PASSWORD |
| SSL | Disabled for local development |

For migration inspection or migration execution, create a separate connection using username ef_portfolio_migration_user and the value of EF_MIGRATION_PASSWORD. Do not use the PostgreSQL administrator account for normal application access.

## 8. Start the FastAPI application

After PostgreSQL is healthy and the connection check succeeds:

    cd $HOME/projects/enterprise-flow-ai-portfolio/backend
    uv run uvicorn enterprise_flow_ai_api.main:app --reload

Open the API documentation at:

[http://localhost:8000/docs](http://localhost:8000/docs)

The API runs in the foreground. Press Ctrl+C in that terminal to stop the API process.

## 9. Verify API liveness and readiness

The API exposes separate endpoints for process liveness and database readiness. With FastAPI running, open a second Ubuntu terminal and run:

    curl -i http://localhost:8000/health
    curl -i http://localhost:8000/health/ready

Expected liveness response (HTTP 200):

    {
      "status": "healthy",
      "service": "EnterpriseFlow AI API",
      "version": "0.1.0"
    }

GET /health reports that the API process is responding. It does not require a database connection.

Expected readiness response when PostgreSQL is reachable (HTTP 200):

    {
      "status": "ready",
      "database": "available"
    }

GET /health/ready obtains a database session using the API's runtime application role and executes SELECT 1. It returns HTTP 503 with a generic database-unavailable message if the query fails. Database exception details are not returned to the client.

Readiness confirms that the API can connect to PostgreSQL and execute a simple query. It does not verify that every application schema, migration, or downstream dependency is complete.

If readiness returns HTTP 503, check docker compose ps, PostgreSQL logs, and the database connection settings in the local .env file. Do not expose or paste secret values when troubleshooting.

## 10. Normal startup after a Windows or WSL restart

After Windows restarts, start Docker Desktop and wait until its Docker engine is running. Open the Ubuntu terminal and change nothing in Docker contexts or database volumes. After the one-time setup above, use the following single command block from any working directory to start the Portfolio PostgreSQL container, wait for database health, verify the API's database credentials, and launch FastAPI:

    cd $HOME/projects/enterprise-flow-ai-portfolio && \
    docker context use default && \
    docker compose up -d && \
    STATUS="" && \
    for i in $(seq 1 30); do \
      STATUS=$(docker inspect --format='{{.State.Health.Status}}' enterprise-flow-ai-portfolio-postgres 2>/dev/null || true); \
      if [ "$STATUS" = "healthy" ]; then echo "Portfolio PostgreSQL is healthy."; break; fi; \
      echo "Waiting for PostgreSQL... ($i/30)"; sleep 2; \
    done && \
    if [ "$STATUS" != "healthy" ]; then echo "ERROR: PostgreSQL did not become healthy."; docker compose logs --tail=100 postgres; exit 1; fi && \
    docker compose ps && \
    cd $HOME/projects/enterprise-flow-ai-portfolio/backend && \
    uv run python -c "from sqlalchemy import URL, create_engine, text; from enterprise_flow_ai_api.core.config import get_settings; s=get_settings(); u=URL.create('postgresql+psycopg', username=s.database_user, password=s.database_password.get_secret_value(), host=s.database_host, port=s.database_port, database=s.database_name); e=create_engine(u); c=e.connect(); print('DATABASE CONNECTED:', c.execute(text('SELECT current_database(), current_user')).one()); c.close(); e.dispose()" && \
    uv run uvicorn enterprise_flow_ai_api.main:app --reload

The last command starts FastAPI in the foreground. Leave this terminal open while developing. Docker Compose keeps PostgreSQL running independently.

## 11. Stop and restart

- Stop FastAPI with Ctrl+C in its terminal.
- Stop the Portfolio database without deleting its data:

      cd $HOME/projects/enterprise-flow-ai-portfolio
      docker compose stop

- Start the database again with docker compose up -d, or use the normal one-command startup block above.
- Check service status with docker compose ps.
- Review database startup logs with docker compose logs --tail=100 postgres.

**Data safety:** Do not run docker compose down -v or remove the enterprise_flow_ai_portfolio_postgres_data volume unless you intentionally want to permanently delete the local Portfolio database. The Platform project's containers and volumes are separate and should not be stopped or modified as part of this Portfolio workflow.

## Database migration status

Starting PostgreSQL does not create the application's domain schemas or tables. Database migration generation, review, and application are separate engineering steps. Do not run alembic upgrade head until the migration has been generated, reviewed, and explicitly approved for application.


## Frontend installation and startup

The React + TypeScript frontend is maintained in the repository's `frontend/` directory. Complete the backend and database setup in this guide, then follow the dedicated [Frontend Installation and Microsoft Entra Identity Configuration](frontend-setup.md) guide.

Quick start after Node.js and npm are installed:

```bash
cd $HOME/projects/enterprise-flow-ai-portfolio/frontend
npm ci
npm run dev
```

The frontend is available at http://localhost:5173/. Keep the FastAPI backend running at http://localhost:8000/ in a separate terminal. The Vite development server proxies `/api` requests to FastAPI.

The frontend guide also documents the distinction between the Entra callback URI and frontend post-login destination, and how the validated OIDC `issuer` and `subject` claims are linked to an existing EnterpriseFlow user.
