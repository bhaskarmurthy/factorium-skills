---
id: WO-004
title: Implement Recurring Invoice Schedule Worker
status: blocked
priority: medium
type: build
phase: 2
assignee: ""
parent: null
blocked_by:
  - WO-003
labels:
  - backend
requirements:
  - FRD-INV-REC
blueprints:
  - BP-FEAT-INV-REC
  - BP-FEAT-INV
knowledge_base: []
feedback: []
themes: []
pull_requests: []
created_at: "2026-11-25"
updated_at: "2026-11-25"
---

# WO-004: Implement Recurring Invoice Schedule Worker

## Summary

Poll due `BillingSchedule` records with `SKIP LOCKED` and trigger `#InvoiceService` to generate and send recurring invoices.

## In Scope

- `#RecurringScheduleWorker` polling loop and atomic `next_run_at` advancement.

## Out of Scope

- Dunning retry emails for failed charges.

## Related Requirements

### REQ-INV-REC-001: Scheduled Invoice Generation
**User Story:** As a finance operator, I want recurring schedules to generate and send invoices automatically, so that retainer billing requires no manual work.
**Acceptance Criteria:**
- **AC-INV-REC-001.1:** When a billing schedule's `next_run_at` is reached, the system shall generate a new finalized invoice using the schedule's line items and advance `next_run_at` by one interval.

## Relevant Blueprint References

- `Recurring Invoices` (`BP-FEAT-INV-REC`), `ADR-001`: Use Postgres `SKIP LOCKED` for concurrency safety.
