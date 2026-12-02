---
id: FRD-WHK
type: feature
prefix: WHK
title: Payment Webhooks
parent: null
blueprint: BP-FEAT-WHK
status: active
updated_at: "2026-11-20"
---

# Payment Webhooks

## Overview

Payment Webhooks ingests signed Stripe payment events, verifies authenticity, reconciles invoice status, and triggers exactly-once payment confirmation notifications.

## Terminology

- **Idempotency Key:** The provider's unique `event_id` persisted to prevent duplicate processing.

## Requirements

### REQ-WHK-001: Verify and Process Payment Succeeded Events

**User Story:** As a platform engineer, I want inbound payment webhooks verified and processed idempotently, so that retries never double-notify clients or corrupt invoice state.

**Acceptance Criteria:**

- **AC-WHK-001.1:** When a webhook arrives with an invalid signature, the system shall reject it with HTTP `401` and log no state changes.
- **AC-WHK-001.2:** When a valid `payment_intent.succeeded` event arrives for the first time, the system shall mark the matching invoice `paid` and send one confirmation notification.
- **AC-WHK-001.3:** When a duplicate `event_id` arrives, the system shall return HTTP `200` without re-sending notifications or mutating invoice state.

## Feature Behavior & Rules

Signature verification executes before JSON payload parsing or database writes.
