---
id: BP-COMP-AUTH
category: component
title: Auth and Sessions
feature_req: null
updated_at: "2026-11-12"
code_links: []
---

# Auth and Sessions

## Capability Summary

Provides JWT session validation and workspace-scoped RBAC for operator requests entering `@API Server`.

## Architecture Diagram

```mermaid
flowchart LR
  Controller --> Auth["#AuthenticationService"]
  Auth --> Store["#SessionTokenStore"]
```

## Core Components

```component
name: AuthenticationService
container: API Server
responsibilities:
	- Validating bearer tokens and resolving `AuthContext`
	- Enforcing workspace role checks before service execution
```

```component
name: SessionTokenStore
container: API Server
responsibilities:
	- Storing and revoking refresh tokens in Postgres
```

`#AuthenticationService` delegates token revocation lookups to `#SessionTokenStore` and attaches `AuthContext` to every authenticated request.

## System Contracts

### Key Contracts

- Unauthenticated requests fail fast with `UnauthorizedError` (HTTP `401`).

### Integration Contracts

- Exposes `requireWorkspaceRole(ctx, role)` middleware for feature controllers.

## Architecture Decision Records

### ADR-001: Short-Lived JWT Access Tokens

**Context:** Operators need fast API responses with revocable sessions.
**Decision:** Issue 15-minute JWTs paired with Postgres-backed refresh tokens.
**Consequences:** Stateless request validation with bounded revocation window.
