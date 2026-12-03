---
name: factorium-requirements
description: >
  Use when creating, refining, reviewing, splitting, merging, nesting, or migrating Product Overview
  documents and Feature Requirements Documents (FRDs) under `.factorium/requirements/`.
---

# Factorium Requirements

Requirements define **what** the product must do and **why** it exists, without prescribing how it is built internally.

## Before Authoring

1. Read [references/writing-rules.md](references/writing-rules.md).
2. Check `.factorium/rules/requirements-rules.md` (if present) for project-specific overrides.
3. For Jira or external backlog imports, read [references/jira-migration.md](references/jira-migration.md).

## Workflows

### 1. Product Overview (`.factorium/requirements/overview/`)
Maintain the 6 strategic documents: `01-business-problem.md`, `02-current-state.md`, `03-product-description.md`, `04-personas.md`, `05-success-metrics.md`, `06-technical-requirements.md`. Use [templates/overview-doc.md](templates/overview-doc.md).

### 2. Feature Requirements Documents (`.factorium/requirements/features/`)
- Create `<feature-slug>/_feature.md` (or `<feature-slug>/<sub-feature>.md` for sub-features) from [templates/feature-req.md](templates/feature-req.md).
- **1:1 Mirror Rule:** Every FRD must have a paired Feature Blueprint under `.factorium/blueprints/features/` (`blueprint:` ↔ `feature_req:` in YAML frontmatter). Create or update the paired stub immediately.
- Use stable IDs: `REQ-[PREFIX]-NNN` and atomic criteria `AC-[PREFIX]-NNN.N`.

### 3. Review & Quality Check
Audit documents for **Ambiguous**, **Conflict**, **Missing**, or **Duplicate** issues and pre-Blueprint FRD readiness against [references/writing-rules.md](references/writing-rules.md) (delegate to `factorium-product-manager` per [../factorium/references/subagent-delegation.md](../factorium/references/subagent-delegation.md) when supported, or run an isolated pass). Surface findings in `.factorium/reviews/` or inline review notes rather than silently inventing product decisions.

### 4. Split / Merge / Nest
Apply the Split/Merge/Nest rules in [references/writing-rules.md](references/writing-rules.md), updating paired Feature Blueprints and Work Order `requirements:` links, then run `python3 ../factorium/scripts/factorium.py validate`.

### 5. Scope & Design Challenge
Before locking new `REQ-*`s or when asked to challenge/critique scope or UX flow, run the 4-check lens in [references/scope-and-design-challenge.md](references/scope-and-design-challenge.md) (optionally delegating to `factorium-product-manager` for Hold/Reduce/Expand, non-goals, and empty/error states) and confirm decisions before authoring the FRD.
