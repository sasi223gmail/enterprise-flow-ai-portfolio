# Developer Documentation

This directory contains public engineering documentation for EnterpriseFlow AI. It is intended for third-party developers, technical reviewers, and readers who want to understand the implementation beyond the portfolio overview.

## Start developing

- [Third-Party Developer Quick Start](development/third-party-developer-quickstart.md) — prerequisites, cloning `main`, local configuration, backend/frontend startup, authentication expectations, tests, contribution workflow, and security boundaries.
- [Local environment setup](development/local-environment-setup.md) — Docker, PostgreSQL, Python, environment configuration, and backend startup.
- [Frontend setup](development/frontend-setup.md) — React/TypeScript development and Microsoft Entra sign-in integration.
- [Contribution guidelines](../../CONTRIBUTING.md) — fork/branch/pull-request workflow and engineering expectations.

## Architecture

- [Architecture overview](architecture/README.md) — application boundaries, implemented backend capabilities, security model, and Release 1 scope.

## Engineering records

- [MQT Sample Investigation design](engineering/mqt-sample-investigation-design.md) — Sample Number identity, investigation evidence contract, authorization boundaries, and implementation stages.
- [Stage 9 — MQT Quality-Document RAG Requirements](releases/release-1-quality-disposition/stage-9-rag-quality-requirements.md) — approved RAG scope and technology, document/chunk lifecycle, human retrieval governance, authorization, retrieval safety, and MQT requirements.
- [Stage 9 — Implementation, Architecture, and Validation Guide](releases/release-1-quality-disposition/stage-9-implementation-and-validation.md) — implementation details, architecture, source/test inventory, validation commands, and engineering gates.
- [Stage 9 — Customer Specifications and MQT Quality Assistant Workspace](releases/release-1-quality-disposition/stage-9-customer-specs-and-assistant-workspace.md) — synthetic customer IDs/names, customer-specific specification governance, conflict handling, and standalone Quality Assistant workspace requirements.
- [Stage 9 — Completion and Production Readiness Gates](releases/release-1-quality-disposition/stage-9-completion-and-production-readiness.md) — completion gates, validation evidence, database non-mutation and governance checks, and release approval checklist.
- [Release 7 — Production Database Architecture and Deployment Strategy](releases/release-7-production-database-architecture-and-deployment/README.md) — Azure PostgreSQL target architecture, Development/Staging/Production isolation, Alembic governance, security, reference-data deployment, CI/CD, backup/recovery, and production readiness gates. Planning only; no deployment is authorized.

## Portfolio and leadership overview

- [Governed AI Retrieval for Manufacturing Quality](../stage-9-mqt-quality-rag-overview.md) — concise business and architecture overview for recruiters, engineering managers, and technical leadership.

## Collaboration

- [Human–AI engineering workflow](collaboration/human-ai-engineering-workflow.md) — project ownership, AI collaborator responsibilities, approval gates, verification discipline, and learning approach.

## Documentation integrity

These documents describe design intent and implementation at recorded points in repository history. Historical test counts and validation statements are not current verification claims. Re-run checks against the exact commit being evaluated. Keep credentials, private keys, customer records, and confidential third-party material out of the repository.
