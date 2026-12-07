---
name: factorium
description: >
  Use when working in a repository with a `.factorium/` Software Factory workspace, initializing a new
  local-first product specification, starting or resuming a Greenfield onboarding interview, or routing
  between Requirements, Blueprints, Work Orders, Execution, Tests, Feedback, Knowledge Base, Reverse
  Engineering, or Drift Detection.
---

# Factorium — Local-First Software Factory

Factorium is a portable, zero-hosting SDLC workspace stored in `.factorium/` inside any git repository. It connects **Requirements**, **Blueprints**, **Work Orders**, **Execution Harness**, **Feedback & Themes**, and **Knowledge Base** in one markdown-native knowledge graph.

## Session Startup Protocol (Non-Gated)

At the start of every Factorium-related conversation, resolve the workspace directory first (`--dir`, `FACTORIUM_DIR`, a repo-root `.factorium.yaml` with `dir: <path>`, or `.factorium/`), then inspect workspace signals (source files, `package.json`/`pyproject.toml`/`go.mod`/`Cargo.toml`, `README.md`, git history) alongside `<workspace>/config.yaml`, `<workspace>/onboarding-state.md`, and `<workspace>/reverse-engineering-state.md`:

1. **No `.factorium/` yet:**
   - Offer to initialize `.factorium/` via `scripts/init-project.sh` (or `python3 scripts/factorium.py init`).
   - Recommend the detected path (advisory only):
     - **Existing code detected** → suggest **Brownfield** (`../factorium-reverse-engineer/SKILL.md`), or **Full** vs **Scoped** mapping.
     - **Empty / idea-stage repo** → suggest **Greenfield** ([references/onboarding-interview.md](references/onboarding-interview.md)).
2. **Paused or in-progress flow exists (`onboarding-state.md` or `reverse-engineering-state.md`):**
   - Offer to resume from `## Next Resume Point` — **or** handle whatever new request the user brought immediately. Unfinished onboarding never blocks other work.
3. **`.factorium/` is active:**
   - Read `.factorium/AGENT-GUIDE.md`, `.factorium/config.yaml` (`stores.work.provider`, defaulting to `local`), and `.factorium/rules/` for project overrides.
   - For work-item/execution/feedback operations, load the matching store guide: [references/stores/local.md](references/stores/local.md), [references/stores/github-issues.md](references/stores/github-issues.md), or [references/stores/linear.md](references/stores/linear.md).
   - **No lifecycle gating:** Either Greenfield (e.g., filling missing *why* after reverse engineering, refreshing strategy, or scoping a new vertical) or Brownfield (mapping a newly added subsystem) can be triggered at any time.

## Routing Table

| User Intent | Skill | Entry File |
|---|---|---|
| Author, review, split/merge/nest Requirements, or migrate from Jira | `factorium-requirements` | [../factorium-requirements/SKILL.md](../factorium-requirements/SKILL.md) |
| Author or update C4 Container, Component, or Feature Blueprints | `factorium-blueprints` | [../factorium-blueprints/SKILL.md](../factorium-blueprints/SKILL.md) |
| Extract Work Orders, plan phases, check duplicates, manage statuses | `factorium-work-orders` | [../factorium-work-orders/SKILL.md](../factorium-work-orders/SKILL.md) |
| Execute one or more Work Orders end-to-end with checklist & review | `factorium-execute` | [../factorium-execute/SKILL.md](../factorium-execute/SKILL.md) |
| Author, run, or audit `TC-*` tests, `test_links`, and `AC-*` coverage | `factorium-tests` | [../factorium-tests/SKILL.md](../factorium-tests/SKILL.md) |
| Triage Feedback `FB-*`, groom Themes `THM-*`, link to Work Orders | `factorium-feedback` | [../factorium-feedback/SKILL.md](../factorium-feedback/SKILL.md) |
| Curate Meeting Transcripts, Research, Release Notes, Topics, Standards | `factorium-knowledge-base` | [../factorium-knowledge-base/SKILL.md](../factorium-knowledge-base/SKILL.md) |
| Reverse-engineer an existing codebase (full or scoped) into `.factorium/` | `factorium-reverse-engineer` | [../factorium-reverse-engineer/SKILL.md](../factorium-reverse-engineer/SKILL.md) |
| Check Code Drift, Req↔BP Sync, Cross-BP Refs, Architecture Standards | `factorium-drift` | [../factorium-drift/SKILL.md](../factorium-drift/SKILL.md) |

## Standing Rules

- **Plan Mode:** When asked to plan before editing, inspect `.factorium/` and code read-only, present options/trade-offs, and confirm before writing.
- **References:** Check [references/rules-and-overrides.md](references/rules-and-overrides.md), [references/schema-and-graph.md](references/schema-and-graph.md), [references/host-handoff.md](references/host-handoff.md), and [references/subagent-delegation.md](references/subagent-delegation.md) on demand.
- **CLI Path Resolution:** References to `../factorium/scripts/factorium.py` in sibling skills are relative to the installed skill directory (`<SKILL_DIR>/../factorium/scripts/factorium.py` or `$CLAUDE_PLUGIN_ROOT/skills/factorium/scripts/factorium.py`), not the project `cwd`.
- **Verify Every Structural Edit:** Run `python3 path/to/factorium/scripts/factorium.py validate` after structural edits.
- **Commit Discipline:** Never commit, push, or open a PR unless requested.
