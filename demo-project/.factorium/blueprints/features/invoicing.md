---
id: BP-FEAT-INV
category: feature
title: Invoicing
feature_req: FRD-INV
updated_at: "2026-11-15"
code_links:
  - path: src/invoicing/service.ts
    lines: 1-65
    note: InvoiceService draft creation and finalization
---

# Invoicing

## Feature Summary

Implements `@Invoicing Requirements` (`FRD-INV`) by orchestrating draft persistence, sequential numbering, PDF rendering, and email delivery via `@Notification Delivery` (`BP-COMP-NOTIF`).

## Architecture Diagram

```mermaid
flowchart LR
  Ctrl["#InvoiceApiController"] --> Auth["#AuthenticationService"]
  Ctrl --> Svc["#InvoiceService"]
  Svc --> PDF["#InvoicePdfRenderer"]
  Svc --> Notif["#NotificationRouter"]
```

## Component Blueprint Composition

Composes `#AuthenticationService` (`@Auth and Sessions`) for operator authorization and `#NotificationRouter` (`@Notification Delivery`) for idempotent PDF email dispatch.

## Feature-Specific Components

```component
name: InvoiceApiController
container: API Server
responsibilities:
	- Validating `CreateInvoiceRequest` and delegating to `#InvoiceService`
```

```component
name: InvoiceService
container: API Server
responsibilities:
	- Persisting `Invoice` drafts and assigning sequential `invoice_number` on finalization
	- Calling `#InvoicePdfRenderer` and `#NotificationRouter`
```

```component
name: InvoicePdfRenderer
container: API Server
responsibilities:
	- Rendering PDF bytes from finalized `Invoice` line items
```

```model
name: Invoice
store: Postgres
description: Canonical invoice record with minor-unit totals and lifecycle status.
fields:
	- id: UUID (required)
	- invoice_number: string (nullable until finalized)
	- status: draft | open | paid | void (required)
	- currency: string (ISO-4217, required)
	- total_cents: integer (required)
constraints:
	- unique `invoice_number` when non-null
	- `total_cents` equals sum of line items
```

## System Contracts

### Key Contracts

- Finalization is atomic: `invoice_number` assignment and status transition to `open` occur in one DB transaction.

### Integration Contracts

- Emits `InvoiceFinalized` with `idempotency_key: "inv-finalized-" + invoice.id`.

## Architecture Decision Records

### ADR-001: Render PDF Before Enqueueing Email

**Context:** Email dispatch needs a reliable PDF attachment.
**Decision:** Render PDF synchronously during finalization (or pre-send step) and pass bytes/reference to `#NotificationRouter`.
**Consequences:** Prevents sending broken emails without attachments.
