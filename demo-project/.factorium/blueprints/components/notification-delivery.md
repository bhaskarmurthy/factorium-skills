---
id: BP-COMP-NOTIF
category: component
title: Notification Delivery
feature_req: null
updated_at: "2026-11-12"
code_links: []
---

# Notification Delivery

## Capability Summary

Dispatches transactional emails (invoice PDFs and payment receipts) with idempotency guards and retry backoff.

## Architecture Diagram

```mermaid
flowchart LR
  Caller --> Router["#NotificationRouter"]
  Router --> Email["#EmailDeliveryService"]
```

## Core Components

```component
name: NotificationRouter
container: API Server
responsibilities:
	- Selecting templates from `NotificationPayload`
	- Enforcing `idempotency_key` deduplication before dispatch
```

```component
name: EmailDeliveryService
container: API Server
responsibilities:
	- Sending MIME emails with PDF attachments via SMTP/provider adapter
```

`#NotificationRouter` checks the `idempotency_key` before invoking `#EmailDeliveryService`, ensuring retries never send duplicate emails.

## System Contracts

### Key Contracts

- Duplicate `idempotency_key` calls succeed as no-ops.

### Integration Contracts

- Consumes `NotificationPayload` with `recipient_email`, `template`, `idempotency_key`, and optional `attachments`.

## Architecture Decision Records

### ADR-001: Idempotency Key Required on All Transactional Sends

**Context:** Retried webhook jobs previously risked sending duplicate payment receipts.
**Decision:** Require a deterministic `idempotency_key` on every `NotificationPayload`.
**Consequences:** Eliminates duplicate emails across worker retries.
