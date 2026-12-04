---
name: factorium-execute
description: >
  Use when implementing one or more Work Orders (`WO-NNN`, `#123`, `ENG-123`) from `.factorium/work-orders/`
  or a configured tracker end-to-end with context gathering, implementation planning, a 3-phase execution
  checklist, and delegated review.
---

# Factorium Work Order Execution

Execute Work Orders reliably and traceably using the configured Work Store (`stores.work.provider` in `.factorium/config.yaml`: `local` files under `execution/WO-NNN/` or tracker artifacts via `factorium.py`).

## Mandatory Checklist Rule

**Every item in the checklist (`checklist.md` locally, or `work artifact get|set <id> checklist` in tracker mode) must end as `[x]` (done) or `[SKIP]` with an explicit skip reason. Unchecked `- [ ]` items are execution failures.** Update the checklist incrementally as each step finishes.

## Single Work Order Workflow

### Phase 1: Context Gathering
1. **Resume or initialize:** Check existing execution artifacts (`factorium.py work artifact get <ID> checklist` or `.factorium/work-orders/execution/WO-NNN/`). If missing, run:
   ```bash
   python3 ../factorium/scripts/factorium.py init-wo <ID>
   ```
   Never overwrite existing execution artifacts without explicit user approval.
2. **Verify eligibility:** Read the Work Order (`factorium.py work get <ID>` or `.factorium/work-orders/WO-NNN-*.md`). Confirm it is not a Mission parent and all `blocked_by` dependencies are `completed`.
3. **Read all linked context:**
   - Linked FRDs under `.factorium/requirements/features/` (extract exact `AC-*` criteria).
   - Linked Blueprints under `.factorium/blueprints/`.
   - **Transitive traversal:** Follow every `@Entity` and `#Component` reference inside linked Blueprints to locate and read all referenced Component/Container Blueprints.
4. **Explore analogous repository code** before inventing new patterns (delegate to `factorium-codebase-analyst` for large subsystems per [../factorium/references/subagent-delegation.md](../factorium/references/subagent-delegation.md)).
5. **Update context:**
   ```bash
   python3 ../factorium/scripts/factorium.py update-wo-context <ID> \
     --status in_progress \
     --requirement "Title|FRD-ID" --blueprint "Title|BP-ID" --referenced-blueprint "Title|BP-COMP-ID"
   ```
6. Mark Phase 1 certification `[x]`.

### Phase 2: Planning & Implementation
1. **Write the implementation plan first** (`implementation-plan.md` locally or `factorium.py work artifact set <ID> plan`) using [references/writing-implementation-plans.md](references/writing-implementation-plans.md). **Do not create or modify implementation files until the plan is saved.**
2. **Plan-Checker Gate:** Run `factorium-reviewer` (or an isolated check per [references/review-protocol.md](references/review-protocol.md)) on the plan against linked `AC-*`s and Blueprints until `PLAN_APPROVED`.
3. Update the Work Order status to `in_progress` (`factorium.py work update <ID> --status in_progress` or frontmatter locally).
4. Implement only the Work Order's `In Scope` deliverables, following blueprint contracts and local conventions.
5. Add or update unit, integration, and E2E tests as planned.
6. Mark Phase 2 certification `[x]`.

### Phase 3: Review & Verification
1. Run the 6-dimension review in [references/review-protocol.md](references/review-protocol.md) using `factorium-reviewer` subagents (1 per changed-path bucket when supported, or a clean isolated review pass otherwise).
2. Record each round (`factorium.py work review <ID> --file ...` or append to `review-log.md` locally). If `CHANGES_REQUESTED`, fix blocking findings and run a new round.
3. Once `APPROVED` and all tests/builds pass, mark Phase 3 and Final Completion checks `[x]`, update the Work Order status to `in_review`, and run `python3 ../factorium/scripts/factorium.py validate`.
4. **Pattern Reflection (Skill Suggestion):** If execution or `review-log.md` uncovered a recurring repo convention or blocking pitfall, propose (never silently create) saving it as a custom skill under `.factorium/rules/custom-skills/<slug>.md` (see [../factorium/references/rules-and-overrides.md](../factorium/references/rules-and-overrides.md)).
5. Commit, push, or open a PR only when the user or repo workflow asks for it.

## Multiple Work Orders (Sequential Queue)

When given a list/range/phase of Work Orders:
1. Order by `blocked_by` dependencies → `phase` → `WO-NNN` number.
2. Execute sequentially by default, one Work Order at a time with its own `execution/WO-NNN/` directory.
3. **Optional Parallel Git Worktrees:** Only when the user explicitly authorizes parallel execution for independent leaf Work Orders (no shared `blocked_by` edges and disjoint code modules), run each worker in an isolated `git worktree` touching only its `src/` changes + `execution/WO-NNN/`; the parent merges branches, updates shared `.factorium/` metadata as single writer, and runs `factorium.py validate`.
4. Stop the queue on any permanent failure and report completed, failed, and remaining Work Orders.
