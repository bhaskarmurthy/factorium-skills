---
id: TC-003
title: Recurring Invoice Scheduler Execution
type: integration
status: ready
requirements:
  - FRD-INV-REC
acceptance_criteria:
  - AC-INV-REC-001.1
blueprints:
  - BP-FEAT-INV-REC
work_orders:
  - WO-004
test_links:
  - path: tests/recurring.test.ts
    lines: "1-10"
    note: "Generates finalized invoice at next_run_at and advances schedule"
last_run: null
updated_at: "2026-12-01"
---

# TC-003: Recurring Invoice Scheduler Execution

## Assertions
- Generates a finalized invoice when `next_run_at` is reached and advances `next_run_at` by one interval (`AC-INV-REC-001.1`).
