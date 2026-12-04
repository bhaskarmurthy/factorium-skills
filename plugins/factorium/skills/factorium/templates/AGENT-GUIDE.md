# Agent Operating Guide

**Project:** {{PROJECT_NAME}} (`{{PROJECT_SLUG}}`)
**Initialized:** {{CREATED_AT}}
**Source of Truth:** `.factorium/`

## How to Work in This Repository

1. **Read before acting:** Check `.factorium/config.yaml` and `.factorium/rules/` for project-specific writing rules and overrides before creating or editing any record.
2. **Respect module boundaries:**
   - `.factorium/knowledge-base/` — Research, meeting transcripts, release notes, topic decisions, and architecture standards.
   - `.factorium/requirements/` — *What* and *why* (Product Overview + Feature Requirements Documents with `REQ-*` and `AC-*`).
   - `.factorium/blueprints/` — *How* (C4 Containers, Components, and Feature Blueprints with `component`/`model` blocks and `code_links`).
   - `.factorium/work-orders/` — Bounded delivery tasks (`WO-NNN`) and execution artifacts under `.factorium/work-orders/execution/WO-NNN/` (or in the configured `stores.work.provider` tracker: `#123` / `ENG-123`).
   - `.factorium/feedback/` — Customer inbox (`FB-NNN`) and grouped themes (`THM-NNN`) (or in the configured tracker).
   - `.factorium/reviews/` — Drift detection and architecture standards review reports.
3. **Verify writes:** Run `python3 <path-to-factorium.py> validate` after structural edits to keep the knowledge graph consistent.
4. **Commit discipline:** Only commit, push, or open PRs when explicitly requested by the user or repository workflow.
