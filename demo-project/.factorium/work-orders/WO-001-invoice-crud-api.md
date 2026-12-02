---
id: WO-001
title: Implement Invoice CRUD and Finalization API
status: completed
priority: high
type: build
phase: 1
assignee: alex
parent: null
blocked_by: []
labels:
  - backend
requirements:
  - FRD-INV
blueprints:
  - BP-FEAT-INV
  - BP-CONT-API
knowledge_base:
  - knowledge-base/standards/architecture-standards.md
feedback: []
themes: []
pull_requests:
  - url: https://github.com/example/ledgerpulse/pull/12
    state: merged
created_at: "2026-11-12"
updated_at: "2026-11-16"
---

# WO-001: Implement Invoice CRUD and Finalization API

## Summary

Implement draft invoice creation and atomic finalization with sequential numbering and minor-unit totals.

## In Scope

- `InvoiceApiController` endpoints for create draft and finalize.
- `InvoiceService` transactional `invoice_number` assignment and minor-unit total calculation.

## Out of Scope

- PDF rendering and email dispatch (covered in `WO-003`).

## Related Requirements

### REQ-INV-001: Create and Finalize Invoice
**User Story:** As a finance operator, I want to create draft invoices and finalize them, so that clients receive accurate, sequentially numbered bills.
**Acceptance Criteria:**
- **AC-INV-001.1:** When the operator saves a draft invoice with at least one line item, the system shall store line amounts in integer minor units and compute the total.
- **AC-INV-001.2:** When the operator finalizes a draft invoice, the system shall assign a unique sequential `invoice_number` and transition status to `open`.

## Relevant Blueprint References

- `Invoicing` (`BP-FEAT-INV`), `Feature-Specific Components`: Defines `#InvoiceApiController`, `#InvoiceService`, and the `Invoice` model.
- `API Server` (`BP-CONT-API`), `System Contracts`: Enforces integer minor units for all monetary values.
