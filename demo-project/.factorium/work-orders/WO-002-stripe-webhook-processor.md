---
id: WO-002
title: Implement Idempotent Stripe Webhook Processor
status: in_review
priority: urgent
type: build
phase: 1
assignee: alex
parent: null
blocked_by:
  - WO-001
labels:
  - backend
  - security
requirements:
  - FRD-WHK
blueprints:
  - BP-FEAT-WHK
  - BP-COMP-NOTIF
knowledge_base:
  - knowledge-base/topics/idempotent-webhooks.md
feedback:
  - FB-001
themes:
  - THM-001
pull_requests:
  - url: https://github.com/example/ledgerpulse/pull/19
    state: open
created_at: "2026-11-20"
updated_at: "2026-11-28"
---

# WO-002: Implement Idempotent Stripe Webhook Processor

## Summary

Verify Stripe HMAC signatures on raw request bytes and process `payment_intent.succeeded` events transactionally with `ProcessedWebhookEvent` deduplication.

## In Scope

- `StripeWebhookController` raw-body signature verification.
- `WebhookProcessorService` transactional `event_id` deduplication, invoice `paid` transition, and idempotent receipt dispatch.

## Out of Scope

- Recurring billing dunning webhooks (Phase 2).

## Related Requirements

### REQ-WHK-001: Verify and Process Payment Succeeded Events
**User Story:** As a platform engineer, I want inbound payment webhooks verified and processed idempotently, so that retries never double-notify clients or corrupt invoice state.
**Acceptance Criteria:**
- **AC-WHK-001.1:** When a webhook arrives with an invalid signature, the system shall reject it with HTTP `401` and log no state changes.
- **AC-WHK-001.2:** When a valid `payment_intent.succeeded` event arrives for the first time, the system shall mark the matching invoice `paid` and send one confirmation notification.
- **AC-WHK-001.3:** When a duplicate `event_id` arrives, the system shall return HTTP `200` without re-sending notifications or mutating invoice state.

## Relevant Blueprint References

- `Payment Webhooks` (`BP-FEAT-WHK`), `Feature-Specific Components`: Defines `#StripeWebhookController` and `#WebhookProcessorService`.
- `Notification Delivery` (`BP-COMP-NOTIF`), `System Contracts`: Requires deterministic `idempotency_key` on all sends.
