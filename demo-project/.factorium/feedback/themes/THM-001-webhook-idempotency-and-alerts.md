---
id: THM-001
title: Duplicate payment receipts on webhook retries
status: planned
type: bug
priority: urgent
assignee: alex
labels:
  - bug
  - backend
feature_req: FRD-WHK
feedback_items:
  - FB-001
work_orders:
  - WO-002
created_at: "2026-11-19"
updated_at: "2026-11-20"
---

# THM-001: Duplicate payment receipts on webhook retries

## Problem Brief

Webhook retries trigger duplicate payment confirmation emails because `event_id` is not deduplicated transactionally.

## Reproduction & Root Cause

- **Affected area:** Payment Webhooks (`FRD-WHK`)
- **Conditions:** Any Stripe webhook retry after timeout.

## Quotes

> "Whenever Stripe retries a webhook after a slow response, our client receives two or three identical payment confirmation emails." — `FB-001`
