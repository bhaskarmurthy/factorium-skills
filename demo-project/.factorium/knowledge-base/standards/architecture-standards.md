---
id: KB-STD-001
category: standards
title: Architecture Standards
date: "2026-11-10"
updated_at: "2026-11-10"
---

# Architecture Standards

1. **Controllers delegate business logic to services:** HTTP controllers must only validate input, check auth context, and call a `*Service` component.
2. **All monetary values use integer minor units:** Never store or pass floating-point dollar amounts in models or API contracts.
3. **External webhooks verify signatures before parsing:** Signature verification must run on raw request bytes prior to JSON deserialization or DB access.
4. **Transactional notifications require an `idempotency_key`:** Every call to `#NotificationRouter` must supply a deterministic `idempotency_key`.
