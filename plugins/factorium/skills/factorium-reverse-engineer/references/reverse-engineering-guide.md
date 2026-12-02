# Reverse Engineering Guide

## Checkpoint State (`.factorium/reverse-engineering-state.md`)

Always initialize and maintain `.factorium/reverse-engineering-state.md` from [../templates/reverse-engineering-state.md](../templates/reverse-engineering-state.md).
- Update `current_stage`, `updated_at`, and the **Area Coverage Matrix** after every stage and after each area transitions `pending` → `analyzed` → `authored` (or `deferred`).
- If the user interrupts the session, set `status: paused` and record the exact `## Next Resume Point`.

## Scoped / Incremental Brownfield Rules

1. **Preserve existing `.factorium/` docs:** Treat existing user-authored FRDs and Blueprints as authoritative. Extend rather than overwriting; if observed code contradicts an existing FRD/Blueprint, log the conflict in `.factorium/reviews/reverse-engineering-questions.md` instead of mutating it.
2. **Scoped runs:** Survey the high-level repo structure so Container Blueprints are accurate, mark only the user's selected `target_paths` as `pending`, and mark all other subsystems `deferred`.
3. **Resuming deferred areas:** In a later session, promote chosen `deferred` rows to `pending` → `analyzed` → `authored`, linking into existing Component/Container Blueprints.

## 4-State Doc-vs-Code Reconciliation Rubric

When legacy PRDs, specs, or docs exist (e.g., in `.factorium/knowledge-base/` or repo root), classify every claim:

| Classification | Meaning | Action |
|---|---|---|
| `AGREES` | Observed code matches the stated spec | Cite both code and doc in the FRD/Blueprint |
| `CONFLICTS` | Observed code contradicts the stated spec | Log conflict in `.factorium/reviews/`; never silently overwrite |
| `UNDOCUMENTED` | Behavior exists in code but is absent from docs | Document from observed code with confidence level |
| `UNBUILT` | Planned in docs but not yet implemented in code | Note as planned/unbuilt; do **not** flag as code drift |

## Evidence & Confidence Rules
- Every claim about existing behavior must cite `path/to/file:start-end`.
- Assign confidence:
  - **High:** Directly observed in implementation + tests.
  - **Medium:** Observed in code without tests or via indirect wiring.
  - **Low / Gap:** Inferred or missing — record the gap explicitly in `.factorium/reviews/` instead of fabricating behavior.

## Capability-First Hierarchy & Authoring Guardrails
- **Cooperative gate:** In Cooperative mode, **nothing is written to `requirements/` or `blueprints/` until Checkpoint 2 (Proposed Feature Hierarchy) is confirmed**.
- **Organize by capability:** Group FRDs under `.factorium/requirements/features/` by what **users can do** (e.g., `auth`, `tasks`), not by `src/controllers/` or `src/utils/`.
- **Parents before children:** Author parent FRDs before child FRDs so `parent:` links resolve cleanly, and immediately pair each FRD with its Feature Blueprint + `code_links`.
- **Multi-repo control plane:** When reverse-engineering multiple repositories into one unified `.factorium/`, register each repo under `repositories:` in `config.yaml`, tag every Blueprint `code_links` entry with `repo: <id>`, and cite `repo_id:path/to/file:start-end` in evidence notes.
- **Post-run review warning:** Treat a reverse-engineered `.factorium/` workspace as a strong starting point, not a finished specification — review and resolve logged conflicts and open questions before extracting Work Orders on top of it.
