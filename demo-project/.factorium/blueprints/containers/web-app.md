---
id: BP-CONT-WEB
category: container
title: Web App
feature_req: null
updated_at: "2026-11-12"
code_links: []
---

# Web App

## Container Summary

The **Web App** is a TypeScript React SPA serving finance operators for invoice authoring, status tracking, and recurring schedule configuration.

## Architecture Diagram

```mermaid
flowchart LR
  Browser --> WebApp["Web App"]
  WebApp --> API["API Server"]
```

## Infrastructure

- Static SPA bundle served via CDN, communicating with `@API Server` (`BP-CONT-API`) over HTTPS JSON.

## Entry Points and Boundaries

- `/invoices`, `/invoices/:id`, `/schedules`, `/settings/webhooks`.

## System Contracts

### Key Contracts

- Formats `amount_cents` using `Intl.NumberFormat` with the invoice's ISO-4217 currency.

### Integration Contracts

- Consumes REST endpoints from `BP-CONT-API`.

### Integration Boundaries

- Never holds Stripe signing secrets or direct database credentials.

## Architecture Decision Records

### ADR-001: Client-Side Currency Formatting

**Context:** Users operate in USD, CAD, and EUR.
**Decision:** Format minor-unit integers in the browser using `Intl.NumberFormat` while keeping canonical math on the server.
**Consequences:** Consistent locale rendering without backend formatting coupling.
