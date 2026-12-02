---
name: factorium-work-orders
description: >
  Use when creating, extracting from Blueprints, planning phases, reviewing current phase health,
  checking for duplicate Work Orders, or updating statuses/labels/dependencies under `.factorium/work-orders/`.
---

# Factorium Work Orders

Work Orders (`WO-NNN`) are bounded, executable implementation tasks grounded in Requirements and Blueprints.

## Before Authoring

1. Read [references/writing-rules.md](references/writing-rules.md).
2. Check `.factorium/rules/work-orders-rules.md` (if present) for project-specific overrides (e.g., mandatory E2E test specs).
3. Generate the next sequential ID safely:
   ```bash
   python3 ../factorium/scripts/factorium.py next-id WO --bump
   ```

## Core Workflows

1. **Extract Work Orders:** Read target Feature Blueprints, their referenced Component/Container Blueprints, and paired FRDs. Propose properly scoped `WO-NNN-<slug>.md` files from [templates/work-order.md](templates/work-order.md) with explicit `In Scope` / `Out of Scope` boundaries and verbatim `Related Requirements`.
2. **Phase Planning:** Inspect `.factorium/work-orders/phases.yaml` and unphased Work Orders. Propose phase assignments ordered by `blocked_by` dependencies and risk, explaining the sequencing rationale before writing.
3. **Review Current Phase:** Summarize `completed`, `in_review`, `in_progress`, `ready`, and `blocked` Work Orders in the current phase, flagging stalled blockers or missing Blueprint/Requirement links.
4. **Duplication Check:** Compare proposed or existing Work Orders against `.factorium/work-orders/` and `.factorium/requirements/features/` to detect overlapping scope before creation.
5. **Validate:** Run `python3 ../factorium/scripts/factorium.py validate` after any change (catches invalid statuses, broken links, and dependency cycles).
