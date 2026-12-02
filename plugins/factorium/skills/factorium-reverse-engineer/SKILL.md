---
name: factorium-reverse-engineer
description: >
  Use when reverse-engineering an existing codebase (full repo or scoped subsystem) into `.factorium/`
  Requirements and C4 Blueprints with `code_links`, resuming a paused reverse-engineering run, or
  reconciling existing specs/PRDs against observed code.
---

# Factorium Reverse Engineering (Brownfield)

Reconstruct or extend an accurate `.factorium/` knowledge graph from an existing repository, reconciling stated intent (any docs in `.factorium/knowledge-base/` or legacy specs) against observed code.

## Non-Gated & Resumable Execution

- **No lifecycle prerequisite:** Works on uninitialized repos (run `python3 ../factorium/scripts/factorium.py init` first), partially mapped repos, or active `.factorium/` workspaces adding a new subsystem. Never silently overwrite existing user-authored FRDs or Blueprints.
- **Resume first:** Check `.factorium/reverse-engineering-state.md` on entry. If present, resume from `## Next Resume Point` (or promote `deferred` areas when asked).
- **Interrupt cleanly:** Save `.factorium/reverse-engineering-state.md` after every stage and each analyzed/authored area. If the user pauses or switches tasks, set `status: paused` and hand off immediately.

## Mode & Scope Selection (Ask Once on New Run)

1. **Mode:**
   - **Cooperative (Recommended):** Pauses at two checkpoints — (1) Survey Scope & Area Matrix and (2) Proposed Capability Hierarchy — before writing FRDs/Blueprints.
   - **Autonomous:** Runs end-to-end and logs every open question or doc-vs-code conflict in `.factorium/reviews/reverse-engineering-questions.md`.
2. **Scope:**
   - **Full Repo:** Map all application areas.
   - **Scoped / Just-in-Time:** Map Containers + 1–2 chosen paths/subsystems now; mark remaining areas `deferred` in `.factorium/reverse-engineering-state.md` for future sessions.

## 5-Stage Workflow

Read [references/reverse-engineering-guide.md](references/reverse-engineering-guide.md) and execute:
1. **System Survey:** Enumerate entry points, services, datastores, and existing docs → populate `.factorium/reverse-engineering-state.md`. *(Cooperative checkpoint 1)*
2. **Area-by-Area Code Analysis:** Inspect target areas with `file:line` evidence and confidence (`high | medium | low`), recording gaps instead of guessing. Fan out in parallel using `factorium-codebase-analyst` (1 read-only subagent per area, single-writer parent updates `.factorium/`, or run sequentially if single-agent; see [../factorium/references/subagent-delegation.md](../factorium/references/subagent-delegation.md)).
3. **Reconcile Intent vs. Code:** Classify existing doc claims as `AGREES`, `CONFLICTS`, or `UNDOCUMENTED`.
4. **Propose Capability Hierarchy:** Group features by **user-facing capability** (not folder layout). *(Cooperative checkpoint 2)*
5. **Author & Validate:** Write/extend FRDs (parents before children) and Container/Component/Feature Blueprints with `code_links:`, then run `python3 ../factorium/scripts/factorium.py validate --check-code-links`.

## Post-Run Optional Handoffs
- Fill non-code business *why* (`01-business-problem.md`, `04-personas.md`, `05-success-metrics.md`) via `../factorium/references/onboarding-interview.md` (`scope: refresh_overview`).
- Import active Jira/Linear tickets via `../factorium-requirements/references/jira-migration.md`.
- Add a host instruction pointer via `../factorium/references/host-handoff.md`.
