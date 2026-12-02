---
id: BP-FEAT-INV-REC
category: feature
title: Recurring Invoices
feature_req: FRD-INV-REC
updated_at: "2026-11-18"
code_links: []
---

# Recurring Invoices

## Feature Summary

Implements `@Recurring Invoices Requirements` (`FRD-INV-REC`) by polling due `BillingSchedule` records and delegating invoice creation and finalization to `#InvoiceService` (`@Invoicing`).

## Architecture Diagram

```mermaid
flowchart LR
  Cron["#RecurringScheduleWorker"] --> Svc["#InvoiceService"]
```

## Component Blueprint Composition

Reuses `#InvoiceService` and `#NotificationRouter` from `@Invoicing` (`BP-FEAT-INV`) and `@Notification Delivery` (`BP-COMP-NOTIF`).

## Feature-Specific Components

```component
name: RecurringScheduleWorker
container: API Server
responsibilities:
	- Querying due `BillingSchedule` rows with `SELECT FOR UPDATE SKIP LOCKED`
	- Calling `#InvoiceService` and advancing `next_run_at`
```

## System Contracts

### Key Contracts

- Uses row-level locking so concurrent workers never generate two invoices for the same schedule period.

### Integration Contracts

- Passes `BillingSchedule` line items into `CreateInvoiceRequest`.

## Architecture Decision Records

### ADR-001: Database Row Locking Over Distributed Redis Lock

**Context:** Multiple worker replicas poll schedules.
**Decision:** Use Postgres `SKIP LOCKED` inside the schedule advancement transaction.
**Consequences:** Zero extra infrastructure and atomic `next_run_at` updates.
