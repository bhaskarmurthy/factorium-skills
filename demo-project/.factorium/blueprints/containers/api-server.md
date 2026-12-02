---
id: BP-CONT-API
category: container
title: API Server
feature_req: null
updated_at: "2026-11-12"
code_links:
  - path: src/api/server.ts
    lines: 1-45
    note: Fastify HTTP server bootstrap and middleware registration
---

# API Server

## Container Summary

The **API Server** is a stateless Node.js/TypeScript HTTP service exposing REST endpoints for invoice management and inbound Stripe webhook ingestion, backed by PostgreSQL.

## Architecture Diagram

```mermaid
flowchart LR
  WebApp["Web App"] --> API["API Server"]
  Stripe["Stripe Webhooks"] --> API
  API --> DB["Postgres"]
  API --> Queue["Job Queue"]
```

## Infrastructure

- Node.js 22 LTS + Fastify, deployed as horizontally scaled containers.
- PostgreSQL 16 primary datastore with transactional migrations.

## Entry Points and Boundaries

- `POST /v1/invoices`, `POST /v1/invoices/:id/finalize` (authenticated via `#AuthenticationService`).
- `POST /v1/webhooks/stripe` (unauthenticated externally; verified via HMAC-SHA256 signature).

## System Contracts

### Key Contracts

- All monetary values cross API boundaries as integer minor units (`amount_cents`) plus ISO-4217 `currency`.

### Integration Contracts

- Emits `InvoiceFinalized` and `InvoicePaid` domain events to the job queue.

### Integration Boundaries

- Webhook endpoint must verify raw request bytes before JSON parsing.

## Architecture Decision Records

### ADR-001: Store Monetary Amounts in Integer Minor Units

**Context:** Floating-point rounding caused penny discrepancies in multi-currency invoices.
**Decision:** Persist and transmit all monetary amounts as integer minor units with explicit currency codes.
**Consequences:** Eliminates rounding drift; UI formats display strings from minor units.
