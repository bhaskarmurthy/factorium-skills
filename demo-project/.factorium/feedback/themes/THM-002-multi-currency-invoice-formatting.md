---
id: THM-002
title: Multi-currency formatting in invoice PDFs
status: planned
type: bug
priority: high
assignee: maya
labels:
  - bug
feature_req: FRD-INV
feedback_items:
  - FB-002
work_orders:
  - WO-003
created_at: "2026-11-20"
updated_at: "2026-11-22"
---

# THM-002: Multi-currency formatting in invoice PDFs

## Problem Brief

PDF rendering must format minor-unit integers using the invoice's ISO-4217 currency code.

## Quotes

> "Our €1,250.00 invoice rendered as `125000` on the PDF summary line." — `FB-002`
