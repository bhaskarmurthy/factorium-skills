---
id: KB-TOP-001
category: topics
title: Idempotent Webhook Processing
date: "2026-11-14"
updated_at: "2026-11-14"
---

# Topic: Idempotent Webhook Processing

**Status:** Aligned

## Current Alignment

Store `ProcessedWebhookEvent(event_id)` in Postgres inside the same DB transaction as the invoice status transition, and pass `idempotency_key` to `#NotificationRouter`.
