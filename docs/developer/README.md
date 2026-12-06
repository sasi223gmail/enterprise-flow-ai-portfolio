# Developer Documentation

This directory contains the public engineering documentation for EnterpriseFlow AI. It is intended for developers, technical reviewers, and readers who want to understand the implementation beyond the portfolio overview.

## Architecture

- [Architecture overview](architecture/README.md) — application boundaries, implemented backend capabilities, security model, and current Release 1 scope.

## Development

- [Local environment setup](development/local-environment-setup.md) — Docker, PostgreSQL, Python, environment configuration, and backend startup.
- [Frontend setup](development/frontend-setup.md) — React/TypeScript development and Microsoft Entra sign-in integration.

## Engineering records

- [MQT Sample Investigation design](engineering/mqt-sample-investigation-design.md) — Sample Number identity, investigation evidence contract, authorization boundaries, and implementation stages.
- [Stage 9 — MQT Quality-Document RAG Requirements](releases/release-1-quality-disposition/stage-9-rag-quality-requirements.md) — approved RAG scope and technology, document/chunk lifecycle, human retrieval governance, authorization, retrieval safety, and the MQT product-test, sample, and COA requirements.
- [Stage 9 — Implementation, Architecture, and Validation Guide](releases/release-1-quality-disposition/stage-9-implementation-and-validation.md) — current implementation status, end-to-end architecture, source/test file inventory, validation commands, open engineering work, and definition of done.
- [Stage 9 — Customer Specifications and MQT Quality Assistant Workspace](releases/release-1-quality-disposition/stage-9-customer-specs-and-assistant-workspace.md) — synthetic customer IDs/names, customer-specific specification governance, conflict handling, and the separate standalone MQT Quality Assistant page requirements.
- [Stage 9 — Completion and Production Readiness Gates](releases/release-1-quality-disposition/stage-9-completion-and-production-readiness.md) — developer-facing completion gates, current validation evidence, database non-mutation and governance checks, production migration rationale, and release approval checklist.

## Portfolio and leadership overview

- [Stage 9 — Governed AI Retrieval for Manufacturing Quality](../stage-9-mqt-quality-rag-overview.md) — concise business and architecture overview for recruiters, engineering managers, and technical leadership.

## Collaboration

- [Human–AI engineering workflow](collaboration/human-ai-engineering-workflow.md) — project ownership, AI collaborator responsibilities, approval gates, verification discipline, and learning approach.

## Documentation integrity

These documents describe design intent and implementation at recorded points in the repository history. Historical test counts are not current verification claims. Re-run checks against the exact commit being evaluated, and keep credentials, private keys, customer records, and confidential third-party material out of the repository.
