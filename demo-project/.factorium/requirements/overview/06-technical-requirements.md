---
id: OVR-06
type: overview
title: Technical Requirements
status: active
updated_at: "2026-11-10"
---

# Technical Requirements

- PostgreSQL for transactional invoice and idempotency-key storage.
- HMAC-SHA256 signature verification on all inbound payment webhooks.
- All monetary amounts stored as integer minor units (cents) with ISO-4217 currency codes.
