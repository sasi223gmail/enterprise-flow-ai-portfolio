# Release 7 — Production Database Architecture and Deployment Strategy

**Product:** EnterpriseFlow AI  
**Status:** Proposed architecture and implementation plan  
**Hosting:** Azure Database for PostgreSQL Flexible Server  
**Environments:** Development, Staging, Production  
**Initial production data:** Approved reference and configuration data only  
**Implementation authorization:** Not approved  
**Infrastructure provisioning:** Not authorized  
**Database migrations:** Not authorized  
**Production deployment:** Not authorized  
**Delivery dates and cost estimates:** Not committed

## 1. Purpose

Release 7 defines the target database architecture and controlled deployment approach for moving EnterpriseFlow AI from its local PostgreSQL development environment toward Azure-hosted Development, Staging, and Production environments.

This is a planning and design record. It does not authorize Azure resource creation, database provisioning, migration execution, data import, application deployment, or changes to existing migration files.

Objectives:

- Establish isolated and supportable database environments.
- Preserve Alembic as the source of truth for application schema evolution.
- Apply least-privilege database access and tenant-isolation controls.
- Deploy only approved reference/configuration data to the initial production database.
- Automate repeatable infrastructure and database releases through GitHub Actions.
- Define backup, recovery, monitoring, validation, and production approval gates.

## 2. Confirmed architecture decisions

| Decision | Approved direction |
|---|---|
| Cloud platform | Microsoft Azure |
| Managed PostgreSQL | Azure Database for PostgreSQL Flexible Server |
| Environments | Development, Staging, Production |
| Initial production data | Schema plus approved reference/configuration data |
| Schema deployment | Existing Alembic migration system |
| Infrastructure as code | Azure Bicep |
| GitHub-to-Azure authentication | Workload identity federation (OIDC) |
| Application database identity | Managed identity / Microsoft Entra authentication, subject to hosting compatibility |
| Database network exposure | Private connectivity preferred |
| Production data migration | No local operational/demo data copy |

### 2.1 Environment isolation

The target design uses a separate Azure Database for PostgreSQL Flexible Server for each environment. Each environment has its own database, network access policy, identities, credentials/secrets, configuration, backup policy, and deployment approval boundary.

A single PostgreSQL server with three schemas is not sufficient environment isolation.

Separate Azure subscriptions or resource groups should be evaluated for Production isolation, cost management, policy assignment, and operational ownership. The final subscription/resource-group layout is an infrastructure design decision to complete before provisioning.

## 3. Target architecture

GitHub is the source of versioned application code, Alembic migration history, Bicep templates, reference-data scripts, automated tests, and deployment workflows.

GitHub Actions validates a release, authenticates to Azure using OIDC, and deploys to the selected environment. Database migrations run as a dedicated deployment job using a migration identity. The application connects using a separate runtime identity.

| Environment | Purpose | Data policy | Availability direction |
|---|---|---|---|
| Development | Developer integration and feature validation | Synthetic and disposable test data | Cost-optimized; HA may be disabled |
| Staging | Production-like release and acceptance validation | Sanitized fixtures and approved test reference data | Production-like configuration where practical |
| Production | Live business operations | Approved production reference/configuration data initially; operational data created through the application | HA and recovery controls required |

Compute tiers, storage sizing, backup redundancy, region, availability zone, and network topology remain open until workload, regional availability, and cost are assessed. Different server sizes are acceptable, provided PostgreSQL compatibility and required extension support are verified.

## 4. Azure PostgreSQL design

Azure Database for PostgreSQL Flexible Server is the selected managed database service.

### 4.1 Version and extension compatibility

PostgreSQL 18 is the current local development major version and the target compatibility baseline. Before selecting the Azure server version, verify that PostgreSQL 18 is available in the selected Azure region and that all required extensions and configuration parameters are supported.

The database readiness assessment must verify:

- Required PostgreSQL extensions and supported versions.
- pgvector availability and supported version.
- Required server parameters.
- Collation, encoding, timezone, and connection behavior.
- Alembic migration compatibility.
- Application driver and connection-pool compatibility.

The RAG design uses pgvector and Gemini embeddings (gemini-embedding-2). The vector extension must be explicitly enabled/installed and verified in each target database before any RAG schema or retrieval workload is enabled. Embedding model configuration and API access are application/service concerns and must be kept separate from database credentials.

### 4.2 Network security

Private database connectivity is the preferred production direction. The final choice between Flexible Server private VNet integration and an appropriate Private Link architecture must be made alongside the application hosting and network design.

Controls include:

- No unrestricted public database access.
- Explicitly approved application and administrative network paths.
- TLS for database connections.
- Separate network rules per environment.
- Restricted administrative access and auditable break-glass procedures.
- No database connection strings or credentials committed to Git.

## 5. Identity, roles, and database permissions

EnterpriseFlow's Microsoft Entra user sign-in and PostgreSQL's Entra/managed-identity database authentication are separate integrations.

The user session authenticates a person to EnterpriseFlow. The application workload identity authenticates the running service to PostgreSQL. The deployment/migration identity authenticates the controlled migration job. These identities must not be conflated.

### 5.1 Proposed identities

| Identity | Intended use |
|---|---|
| Development runtime identity | Connect to Development using runtime permissions |
| Staging runtime identity | Connect to Staging using runtime permissions |
| Production runtime identity | Connect to Production using runtime permissions |
| Development migration identity | Apply approved Development migrations |
| Staging migration identity | Apply approved Staging migrations |
| Production migration identity | Apply approved Production migrations after approval |
| Database administrator identity | Controlled administrative operations |

Actual Entra principals, role names, ownership, and grants must be defined during implementation. These are logical identities, not already-created accounts.

### 5.2 Least-privilege requirements

- Application runtime identities must not be PostgreSQL superusers.
- Runtime identities must not own schemas or have general DDL/migration privileges.
- Migration identities receive only the privileges needed for approved migrations.
- Administrative access is separate from application access.
- Development, Staging, and Production identities must not be reused across environments.
- Credentials that cannot use managed identity must be stored in an approved secret store such as Azure Key Vault and rotated.
- GitHub Actions should use OIDC federation rather than long-lived Azure client secrets.

### 5.3 Tenant and facility isolation

Production readiness must include verification of PostgreSQL row-level security (RLS), tenant isolation, facility authorization, grants, and audit protections.

The application must not rely solely on UI filtering or model-generated decisions to enforce data access. Authorization must be enforced by trusted application services and database controls as designed.

RLS policy behavior must be tested using the actual restricted runtime identity, including negative tests for cross-organization and unauthorized facility access. Administrative and migration roles must be reviewed separately because privileged roles may bypass RLS depending on their attributes and policy configuration.

## 6. Schema deployment and Alembic governance

Alembic remains the authoritative mechanism for application schema evolution. Production tables and constraints must not be created manually through the Azure portal or ad hoc SQL outside a reviewed migration process.

The intended migration command is:

    uv run alembic upgrade head

This is documented as the deployment operation only. It must not be run against any Azure database until the migration inventory, environment configuration, backup/recovery checks, and release approval are complete.

### 6.1 Migration release controls

Before a migration can be promoted:

1. Confirm the source commit and migration files are reviewed and merged into the release branch.
2. Inspect alembic heads, alembic history, and the target database's current revision.
3. Confirm the migration graph has the intended head(s); resolve unintended multiple heads before deployment.
4. Review upgrade and downgrade behavior, locking, data transformations, extension dependencies, and expected execution time.
5. Test the migration against a disposable PostgreSQL database matching the target major version and relevant extensions.
6. Apply to Development and run validation.
7. Promote the same reviewed artifact to Staging and run integration/acceptance tests.
8. Obtain explicit Production approval and verify a current recoverable backup.
9. Apply to Production using the production migration identity.
10. Verify the resulting Alembic revision, schema, grants, RLS policies, and application readiness.

Use expand-and-contract changes for risky schema evolution. Application rollback and database rollback are not interchangeable. Prefer a forward-fix or compatible application rollback where possible; use point-in-time restore only under a documented recovery decision because restore creates a separate server and requires connection/network configuration review.

### 6.2 Existing migration inventory

The initial readiness assessment must inspect the actual current repository and all migration branches. Known items requiring explicit review include:

- The original initial schema migration 71c6c122b6fc_create_initial_application_schema.py, which must remain untouched.
- Employee profile migration 8a1ebe2f3624.
- Stage 9 database security/RLS migration 7c4e9a1d2f60, previously identified as unapplied and requiring explicit review before any application.
- pgvector and RAG-related schema/extension prerequisites.
- Any migration branches, merge revisions, or unapplied migrations present at the selected release commit.

These identifiers are an inventory starting point, not a declaration that they form the current production-ready migration chain. The exact Alembic graph and head must be verified against the commit selected for Release 7 implementation.

No migration file is to be edited or applied as part of this planning release.

## 7. Initial production data strategy

The initial Production deployment includes the approved schema and controlled reference/configuration data only.

### 7.1 Data permitted for initial bootstrap

Subject to business-owner approval:

- Production organization/bootstrap configuration.
- Approved facility records.
- Approved role definitions and permission mappings.
- Approved product and customer reference records.
- Approved quality plans and effective-dated quality specifications.
- Required platform configuration.

Employee profiles and membership assignments must be populated through an approved production onboarding process. Do not copy development identities, test users, or synthetic employee profiles into Production.

### 7.2 Data excluded from initial bootstrap

Do not copy local development or Northstar demo operational data into Production, including:

- Demo production batches and samples.
- Inspection measurements and outcomes.
- Nonconformances, dispositions, and quality holds.
- Synthetic customer requirements or demo specifications.
- Test audit history.
- Demo documents, chunks, embeddings, or retrieval history.

Production operational data must be created through approved application workflows or a separately reviewed data migration with an identified business owner and reconciliation plan.

### 7.3 Reference-data deployment

Reference-data scripts must be deterministic, idempotent, environment-aware, and safe to rerun. They must not embed environment credentials or assume local UUIDs. They should use stable business keys, validate organization/facility relationships, report inserted/updated/skipped records, and fail on conflicting or ambiguous data.

Separate the data sets into:

1. Platform/bootstrap configuration.
2. Organization-specific reference/configuration data.
3. Operational business data, which is not part of initial bootstrap.

Any actual customer-specific specification or confidential customer content requires explicit source, owner, effective-date, and data-use approval.

## 8. Infrastructure as code

Azure Bicep is the proposed infrastructure-as-code standard.

Proposed repository structure:

    infrastructure/
    ├── azure/
    │   ├── modules/
    │   │   ├── postgres.bicep
    │   │   ├── networking.bicep
    │   │   ├── key-vault.bicep
    │   │   ├── monitoring.bicep
    │   │   └── identities.bicep
    │   ├── environments/
    │   │   ├── dev.bicepparam
    │   │   ├── staging.bicepparam
    │   │   └── production.bicepparam
    │   └── main.bicep
    └── database/
        ├── validation/
        ├── reference-data/
        └── runbooks/

This is a proposed layout, not a claim that these files currently exist. Bicep templates must support repeatable deployments, environment-specific parameters, safe resource updates, and validation/what-if review before any resource deployment.

## 9. GitHub Actions deployment pipeline

GitHub Actions will orchestrate the database and application release. Azure authentication should use workload identity federation (OIDC), with environment-scoped permissions and protected deployment environments.

| Workflow | Responsibility |
|---|---|
| Existing CI workflow | Backend/frontend tests, lint, build |
| Database migration validation | Alembic graph checks and disposable PostgreSQL migration tests |
| Development deployment | Infrastructure validation/deployment, migrations, reference fixtures, smoke tests |
| Staging deployment | Promote reviewed artifact, migrations, application integration and acceptance tests |
| Production deployment | Protected approval, backup readiness, migration plan, migration, deployment and smoke tests |

Avoid overlapping workflows that duplicate existing CI. Reuse established repository checks and add only the environment deployment workflows needed.

Production deployment must require a protected GitHub Environment approval. The migration job must be separate from the application runtime and must use the production migration identity. A release should record the source commit, migration revision before/after, workflow run, approver, deployment outcome, and smoke-test results.

## 10. Backup, recovery, and disaster recovery

Production must have automated backups, point-in-time recovery, monitoring, and tested restore procedures before live business data is accepted.

Initial policy direction:

- Configure up to 35 days of backup retention, subject to service/region capability and cost.
- Evaluate zone-redundant backup storage where supported and appropriate.
- Enable zone-redundant high availability for Production if supported in the selected region and justified by availability requirements.
- Define backup redundancy and retention separately for Development and Staging.
- Perform periodic restore drills into an isolated recovery environment.
- Protect critical resources against accidental deletion.
- Document the steps to restore, validate, reconfigure connectivity, and redirect applications.

A point-in-time restore creates a new server. Recovery procedures must therefore include network rules/private connectivity, server parameters, Entra/database role configuration, secrets/identity mapping, monitoring, and application connection updates.

RPO (maximum tolerable data loss) and RTO (maximum tolerable recovery time) are business decisions and remain open. They must be agreed before final production sizing and HA/backup configuration.

## 11. Monitoring and operational readiness

Production monitoring must cover:

- Server availability and connection failures.
- CPU, memory, storage capacity, IOPS/throughput where available.
- Active connections and connection saturation.
- Query latency and slow queries.
- Deadlocks, lock waits, and migration execution.
- Backup status and restore-test outcomes.
- Authentication failures and administrative activity.
- Application readiness and database dependency health.

Logs and metrics must not expose passwords, connection strings, access tokens, customer confidential data, or sensitive query parameters. Define alert ownership, escalation, retention, and operational runbooks before production launch.

## 12. Production acceptance criteria

Production database readiness is not complete until all applicable checks pass:

- [ ] Azure region, PostgreSQL version, extensions, and required parameters are verified.
- [ ] Development, Staging, and Production are isolated.
- [ ] Private connectivity and TLS are configured and tested.
- [ ] Application and migration identities are separate and least-privileged.
- [ ] Alembic migration graph and current revision are reconciled.
- [ ] All migrations are tested against a compatible disposable PostgreSQL instance.
- [ ] Required schemas and extensions are present after migration.
- [ ] RLS, tenant isolation, facility authorization, and audit protections pass positive and negative tests.
- [ ] Reference-data deployment is repeatable and reconciled.
- [ ] No local demo operational data is present in Production.
- [ ] Application runtime cannot perform schema migrations or unrestricted administrative operations.
- [ ] Backup retention, point-in-time recovery, and restore procedure are verified.
- [ ] RPO and RTO are approved.
- [ ] Monitoring, alerting, and operational ownership are documented.
- [ ] Staging acceptance is complete.
- [ ] Production deployment has explicit approval and a recorded release result.

## 13. Implementation milestones

| Milestone | Scope | Exit criteria |
|---|---|---|
| M1 — Database readiness assessment | Migration inventory, schema/extension review, RLS/grant review, reference-data audit | Reviewed technical baseline and blockers |
| M2 — Azure infrastructure design | Region, subscriptions/resource groups, network, server sizing, Bicep modules | Infrastructure design approved; templates validated |
| M3 — Database identity and security | Entra/managed identity, runtime/migration roles, grants, RLS | Security model and tests approved |
| M4 — Migration automation | CI migration validation and gated DEV/STG/PROD workflows | Disposable DB, DEV and STG validation pass |
| M5 — Reference-data deployment | Bootstrap and organization reference-data scripts | Idempotency and reconciliation tests pass |
| M6 — Production readiness | Backup/restore, monitoring, recovery runbooks, acceptance | Explicit production release approval |

## 14. Open decisions and blockers

| Decision | Current direction / blocker |
|---|---|
| Azure region | Central US is a candidate; confirm business residency, service availability, and zone support |
| Subscription/resource-group layout | Decide whether Production requires a separate subscription |
| PostgreSQL major version | PostgreSQL 18 target; verify regional availability and extension support |
| Compute and storage sizing | Requires workload and cost assessment |
| Production HA | Recommended, subject to regional availability and cost |
| Network pattern | Private VNet integration versus Private Link; coordinate with application hosting |
| Application hosting | Decide separately; Azure Container Apps and App Service are candidates |
| RPO / RTO | Business owner decision required |
| Backup redundancy | Select based on recovery and residency requirements |
| Reference-data ownership | Identify who approves organization, facility, product, customer, and quality reference records |
| Migration readiness | Reconcile current Alembic graph, heads, and unapplied security/RAG changes |

## 15. Explicit exclusions and approval gates

Release 7 does not authorize:

- Creating or modifying Azure resources.
- Provisioning any PostgreSQL server or database.
- Running Alembic against Azure or local databases.
- Editing, squashing, deleting, or applying existing migration files.
- Applying the Stage 9 RLS/security migration.
- Importing local demo or operational data into Production.
- Creating production identities, secrets, or credentials.
- Deploying the application or enabling production traffic.
- Enabling production document ingestion or RAG processing.

Each implementation milestone requires its own review and approval. Production deployment requires a separate explicit release authorization after Staging acceptance.

## 16. Reference documentation

Use current Microsoft documentation during implementation to validate service availability, supported versions, authentication, networking, extensions, and recovery behavior:

- [Azure Database for PostgreSQL Flexible Server overview](https://learn.microsoft.com/azure/postgresql/flexible-server/overview)
- [Azure Database for PostgreSQL networking](https://learn.microsoft.com/azure/postgresql/flexible-server/concepts-networking)
- [Microsoft Entra authentication for PostgreSQL](https://learn.microsoft.com/azure/postgresql/flexible-server/concepts-azure-ad-authentication)
- [Managed identities with Azure Database for PostgreSQL](https://learn.microsoft.com/azure/postgresql/flexible-server/how-to-connect-with-managed-identity)
- [Backup and restore in Azure Database for PostgreSQL](https://learn.microsoft.com/azure/postgresql/flexible-server/concepts-backup-restore)
- [PostgreSQL extensions in Flexible Server](https://learn.microsoft.com/azure/postgresql/flexible-server/concepts-extensions)

Documentation and service capabilities can change. Verify the selected region, SKU, PostgreSQL major version, extensions, and network features at implementation time.

---

**Release 7 status:** Architecture decisions recorded; implementation planning not yet started. No infrastructure, database, migration, or deployment action is authorized by this document.
