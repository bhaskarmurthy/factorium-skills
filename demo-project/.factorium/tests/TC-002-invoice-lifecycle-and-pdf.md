---
id: TC-002
title: Invoice Lifecycle, PDF Rendering & Email Dispatch
type: integration
status: passing
requirements:
  - FRD-INV
acceptance_criteria:
  - AC-INV-001.1
  - AC-INV-001.2
  - AC-INV-002.1
  - AC-INV-002.2
blueprints:
  - BP-FEAT-INV
  - BP-COMP-NOTIF
work_orders:
  - WO-001
  - WO-003
test_links:
  - path: tests/invoicing.test.ts
    lines: "1-14"
    note: "Draft minor-unit totals, sequential numbering, PDF rendering, and email dispatch"
last_run: "2026-12-01"
updated_at: "2026-12-01"
---

# TC-002: Invoice Lifecycle, PDF Rendering & Email Dispatch

## Assertions
- Stores line amounts in integer minor units (`AC-INV-001.1`).
- Assigns sequential `invoice_number` and transitions to `open` (`AC-INV-001.2`).
- Renders currency-formatted PDF and emails billing contact (`AC-INV-002.1`, `AC-INV-002.2`).
