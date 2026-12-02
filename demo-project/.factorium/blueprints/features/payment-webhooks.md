---
id: BP-FEAT-WHK
category: feature
title: Payment Webhooks
feature_req: FRD-WHK
updated_at: "2026-11-20"
code_links:
  - path: src/webhooks/stripe.ts
    lines: 1-51
    note: StripeWebhookController and WebhookProcessorService
---

# Payment Webhooks

## Feature Summary

Implements `@Payment Webhooks Requirements` (`FRD-WHK`) by verifying Stripe HMAC signatures, deduplicating `event_id` in Postgres, updating `Invoice` status, and triggering `#NotificationRouter`.

## Architecture Diagram

```mermaid
flowchart LR
  Stripe --> Ctrl["#StripeWebhookController"]
  Ctrl --> Proc["#WebhookProcessorService"]
  Proc --> Inv["#InvoiceService"]
  Proc --> Notif["#NotificationRouter"]
```

## Component Blueprint Composition

Composes `#InvoiceService` (`@Invoicing`) for marking invoices `paid` and `#NotificationRouter` (`@Notification Delivery`) for sending payment receipts with `idempotency_key`.

## Feature-Specific Components

```component
name: StripeWebhookController
container: API Server
responsibilities:
	- Verifying `Stripe-Signature` HMAC-SHA256 against raw body bytes
	- Returning HTTP `401` on invalid signature
```

```component
name: WebhookProcessorService
container: API Server
responsibilities:
	- Inserting `ProcessedWebhookEvent` (`event_id`) transactionally
	- Skipping duplicate events and returning HTTP `200`
	- Marking `Invoice` `paid` and calling `#NotificationRouter`
```

## System Contracts

### Key Contracts

- `ProcessedWebhookEvent.event_id` has a unique constraint checked inside the same transaction as `Invoice` update.

### Integration Contracts

- Calls `#NotificationRouter` with `idempotency_key: "whk-paid-" + event.id`.

## Architecture Decision Records

### ADR-001: Transactional Outbox / Idempotency Table

**Context:** Stripe retries webhooks up to 72 hours on timeouts.
**Decision:** Record `ProcessedWebhookEvent` in Postgres in the same transaction that marks the invoice `paid`.
**Consequences:** Guarantees exactly-once state transition and notification dispatch.
