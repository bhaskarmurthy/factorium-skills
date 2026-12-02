---
id: WO-003
title: Build Invoice PDF Renderer and Email Dispatch
status: in_progress
priority: high
type: build
phase: 1
assignee: maya
parent: null
blocked_by:
  - WO-001
labels:
  - backend
  - frontend
requirements:
  - FRD-INV
blueprints:
  - BP-FEAT-INV
  - BP-COMP-NOTIF
knowledge_base: []
feedback:
  - FB-002
themes:
  - THM-002
pull_requests: []
created_at: "2026-11-22"
updated_at: "2026-11-28"
---

# WO-003: Build Invoice PDF Renderer and Email Dispatch

## Summary

Render finalized invoices as multi-currency PDFs and dispatch them via `#NotificationRouter`.

## In Scope

- `#InvoicePdfRenderer` currency-aware formatting.
- Wiring `#InvoiceService` finalization to `#NotificationRouter`.

## Out of Scope

- Custom PDF branding themes.

## Related Requirements

### REQ-INV-002: Deliver Invoice PDF and Email
**User Story:** As a finance operator, I want finalized invoices emailed with a PDF attachment, so that clients can pay promptly.
**Acceptance Criteria:**
- **AC-INV-002.1:** When an invoice is finalized, the system shall render a PDF displaying line items formatted in the invoice's ISO-4217 currency.
- **AC-INV-002.2:** When PDF rendering succeeds, the system shall dispatch an email containing the PDF to the client's billing address.

## Relevant Blueprint References

- `Invoicing` (`BP-FEAT-INV`), `ADR-001`: Render PDF synchronously before enqueueing email.
- `Notification Delivery` (`BP-COMP-NOTIF`), `Core Components`: `#NotificationRouter` attachment handling.
