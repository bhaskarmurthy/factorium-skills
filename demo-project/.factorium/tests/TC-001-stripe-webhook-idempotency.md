---
id: TC-001
title: Stripe Webhook Signature & Idempotency
type: integration
status: passing
requirements:
  - FRD-WHK
acceptance_criteria:
  - AC-WHK-001.1
  - AC-WHK-001.2
  - AC-WHK-001.3
blueprints:
  - BP-FEAT-WHK
work_orders:
  - WO-002
test_links:
  - path: tests/webhooks.test.ts
    lines: "1-18"
    note: "Signature verification, payment_intent.succeeded, and duplicate event_id tests"
last_run: "2026-12-01"
updated_at: "2026-12-01"
---

# TC-001: Stripe Webhook Signature & Idempotency

## Assertions
- Rejects invalid signatures with HTTP `401` (`AC-WHK-001.1`).
- Marks invoice `paid` and sends one receipt on first valid event (`AC-WHK-001.2`).
- Returns HTTP `200` with no duplicate side effects on replay (`AC-WHK-001.3`).
