---
name: factorium-work-orders
description: >
  Use when creating, extracting from Blueprints, planning phases, reviewing current phase health,
  checking for duplicate Work Orders, or updating statuses/labels/dependencies under `.factorium/work-orders/`
  or a configured GitHub Issues / Linear work store.
---

# Factorium Work Orders

Work Orders (`WO-NNN` locally, or `#123` / `ENG-123` in tracker mode) are bounded, executable implementation tasks grounded in Requirements and Blueprints.

## Before Authoring

1. Read [references/writing-rules.md](references/writing-rules.md) and check `stores.work.provider` in `.factorium/config.yaml`.
2. Load the matching store guide: [local](../factorium/references/stores/local.md), [github](../factorium/references/stores/github-issues.md), or [linear](../factorium/references/stores/linear.md).
3. Check `.factorium/rules/work-orders-rules.md` (if present) for project-specific overrides (e.g., mandatory E2E test specs).
4. **Local mode only:** generate the next sequential ID via `python3 ../factorium/scripts/factorium.py next-id WO --bump`. In `github` / `linear` mode, the tracker assigns native IDs when you run `factorium.py work create work-order ...`.

## Core Workflows

1. **Extract Work Orders:** Read target Feature Blueprints, their referenced Component/Container Blueprints, and paired FRDs. Create properly scoped Work Orders (using [templates/work-order.md](templates/work-order.md) for body sections) with explicit `In Scope` / `Out of Scope` boundaries and verbatim `Related Requirements` — either as `.factorium/work-orders/WO-NNN-<slug>.md` (`local`) or via `factorium.py work create work-order` (tracker).
2. **Phase Planning:** Inspect phases (`factorium.py status` or `.factorium/work-orders/phases.yaml`) and unphased Work Orders. Propose phase assignments ordered by `blocked_by` dependencies and risk, explaining the sequencing rationale before writing (`factorium.py work phase` / `work update`).
3. **Review Current Phase:** Run `factorium.py list work-orders` to summarize `completed`, `in_review`, `in_progress`, `ready`, and `blocked` Work Orders in the current phase, flagging stalled blockers or missing Blueprint/Requirement links.
4. **Duplication Check:** Compare proposed or existing Work Orders against existing Work Orders (`factorium.py list work-orders`) and `.factorium/requirements/features/` to detect overlapping scope before creation.
5. **Validate:** Run `python3 ../factorium/scripts/factorium.py validate` after any change (catches invalid statuses, broken links, and dependency cycles).
