---
name: factorium-blueprints
description: >
  Use when creating, updating, or reviewing C4 Container Blueprints, Component Blueprints, or Feature
  Blueprints under `.factorium/blueprints/`, including component/model blocks, ADRs, and `code_links`.
---

# Factorium Blueprints

Blueprints define **how** the system is structured and behaves to satisfy Requirements. They connect product intent to concrete runtime components, data contracts, and repository `code_links`.

## Before Authoring

1. Read [references/writing-rules.md](references/writing-rules.md).
2. Check `.factorium/rules/blueprints-rules.md` (if present) for project-specific overrides.
3. For Feature Blueprints, always read the paired FRD under `.factorium/requirements/features/` first.

## C4 Blueprint Categories

| Category | Folder | Purpose | Template |
|---|---|---|---|
| **Container** | `.factorium/blueprints/containers/` | Deployable/runnable unit (API, Web App, Worker, DB, CI) | [templates/container-blueprint.md](templates/container-blueprint.md) |
| **Component** | `.factorium/blueprints/components/` | Reusable, feature-agnostic capability across containers | [templates/component-blueprint.md](templates/component-blueprint.md) |
| **Feature** | `.factorium/blueprints/features/` | 1:1 mirror of an FRD; composes Component Blueprints + feature glue | [templates/feature-blueprint.md](templates/feature-blueprint.md) |

## Authoring Workflow

1. Choose the right category and load its template.
2. Define runtime nodes using ```` ```component ```` blocks (`name`, `container`, `responsibilities`) and canonical data schemas using ```` ```model ```` blocks (`name`, `store`, `description`, `fields`, `constraints`).
3. Use `#ComponentName` for runtime components, `` `ElementName` `` for data/contracts, and `@Entity` for documents/records.
4. Connect components with 2–4 sentence **relationship paragraphs** stating direction, data flow, and *why*.
5. Record non-obvious trade-offs as `### ADR-NNN: Title` (**Context**, **Decision**, **Consequences**).
6. Populate `code_links:` in YAML frontmatter (`path`, `lines`, `note`) once code exists, and run `python3 ../factorium/scripts/factorium.py validate`.

## Tech Spec Shaping & Review (`factorium-architect`)

- **Before authoring complex Blueprints:** Delegate a read-only shaping pass to `factorium-architect` (per [../factorium/references/subagent-delegation.md](../factorium/references/subagent-delegation.md)) to compare architectural options, `#Component` / `model` boundaries, and ADR candidates before writing.
- **Before extracting Work Orders:** Run `factorium-architect` on the target Blueprint(s) to stress-test `AC-*` coverage, failure modes, idempotency, security boundaries, and buildability until **`SPEC_READY`**.
