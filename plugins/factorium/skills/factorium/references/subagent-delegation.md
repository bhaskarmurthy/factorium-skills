# Harness-Agnostic Subagent Delegation Protocol

Factorium supports parallel specialist subagents across harnesses while keeping `.factorium/` free of write conflicts.

## Core Safety Rule: Read-Only Fan-Out, Single-Writer Parent

- **Subagents are strictly read-only:** Delegate analysis, exploration, code review, and drift auditing to specialist subagents in parallel.
- **Parent provides diff & command output:** Because specialist subagents only have `[Read, Glob, Grep]` (no shell execution), the parent orchestrator must capture `git diff` and test/build outputs and include them directly in the subagent's prompt.
- **Parent is the single writer:** Only the parent orchestrator writes `.factorium/` files (`config.yaml`, `reverse-engineering-state.md`, `checklist.md`, `review-log.md`, `.factorium/reviews/`, FRDs, Blueprints). This prevents concurrent counter/state races. *(Exception: when the user explicitly authorizes parallel `git worktree` execution of independent leaf Work Orders, each worker writes only inside its isolated worktree's `src/` + `execution/WO-NNN/`, and the parent merges and updates shared `.factorium/` metadata.)*

## Delegation Matrix

| Parent Skill | Phase / Stage | Specialist Subagent | Parallelism |
|---|---|---|---|
| `factorium-reverse-engineer` | Stage 2 (Code Analysis) | `factorium-codebase-analyst` | 1 per area/subsystem (up to ~5–10) |
| `factorium-blueprints` | Design shaping & pre-WO spec review | `factorium-architect` | 1 per Container/Feature Blueprint |
| `factorium-execute` | Phase 1 (Explore analogous code) | `factorium-codebase-analyst` | 1 per subsystem if needed |
| `factorium-execute` | Phase 2 (Pre-code Plan-Checker gate) | `factorium-reviewer` | 1 per `implementation-plan.md` |
| `factorium-execute` | Phase 3 (6-dimension review) | `factorium-reviewer` | 1 per changed-path bucket |
| `factorium-drift` | Any of the 4 audit modes | `factorium-drift-auditor` | 1 per mode or changed subsystem |
| `factorium-requirements` | Pre-FRD shaping & FRD readiness review | `factorium-product-manager` | 1 per FRD/domain batch |

## Cross-Harness Portability & Single-Agent Fallback

- **Claude Code / Cursor:** Invoke the named agent definitions in `plugins/factorium/agents/*.md`.
- **Codex / Pi / OpenCode / Antigravity / other harnesses with subagent tools:** Pass the relevant `plugins/factorium/agents/<name>.md` instructions + scoped target paths as the subagent prompt.
- **Single-agent harnesses (no subagent spawning):** Run the exact same scoped passes sequentially in the main session, keeping each pass read-only before writing synthesized results.

## Model-Tier Guidance

- **Fast / light tiers:** Suitable for scoped read-only exploration (`factorium-codebase-analyst`).
- **Strong / inherited tiers:** Recommended for product shaping (`factorium-product-manager`), architectural shaping (`factorium-architect`), unbiased final verdicts (`factorium-reviewer`), drift/standards judgment (`factorium-drift-auditor`), and parent synthesis.
