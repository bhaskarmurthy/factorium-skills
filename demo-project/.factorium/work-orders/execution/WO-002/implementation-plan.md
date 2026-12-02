# Implementation Plan: WO-002

**Work Order:** WO-002 — Implement Idempotent Stripe Webhook Processor
**Created At (UTC):** 2026-11-25T14:00:00Z

## Summary

Add `StripeWebhookController` for raw-body HMAC verification and `WebhookProcessorService` for transactional `ProcessedWebhookEvent` deduplication, invoice payment reconciliation, and idempotent notification dispatch.

## Code Reuse And Package Structure

- Reuse `#InvoiceService` (`src/invoicing/service.ts`) and `#NotificationRouter` (`src/notifications/router.ts`).
- Create `src/webhooks/stripe.ts` and `tests/webhooks/stripe.test.ts`.

## Components And Flow

`#StripeWebhookController` verifies `Stripe-Signature` on raw bytes, returning `401` on failure. Valid payloads pass to `#WebhookProcessorService`, which inserts `ProcessedWebhookEvent(event_id)` and updates `Invoice.status = 'paid'` in one Postgres transaction, then calls `#NotificationRouter` with `idempotency_key: "whk-paid-" + event.id`.

## Steps

1. **Migration** — Add `processed_webhook_events` table with unique `event_id`.
2. **Controller & Service** — Implement `StripeWebhookController` and `WebhookProcessorService` in `src/webhooks/stripe.ts`.
3. **Tests** — Add integration tests covering invalid signature (`401`), first delivery (`paid` + 1 email), and duplicate `event_id` (`200` no-op).

## Testing

- `npm test -- tests/webhooks/stripe.test.ts`
