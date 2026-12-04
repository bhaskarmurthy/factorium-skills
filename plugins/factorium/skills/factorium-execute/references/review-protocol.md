# Review Protocol

## Pre-Code Plan-Checker Gate (Before Phase 2 Implementation)

Before editing product code, verify `implementation-plan.md` against the Work Order, linked `AC-*`s, and all linked + transitively referenced Blueprints (`factorium-reviewer` in read-only mode or an isolated review pass):
- Every linked `AC-*` maps to concrete implementation steps and test scenarios.
- Every `#Component` boundary, `model` invariant, and `System Contract` is honored.
- No out-of-scope edits are planned.
- If `PLAN_CHANGES_REQUESTED`, revise `implementation-plan.md` and re-check until `PLAN_APPROVED` before writing code.

---

Run an isolated review pass against the diff from merge-base to HEAD before marking a Work Order `in_review`.

## Delegation
- When the host harness supports subagents, spawn a dedicated review subagent (splitting large diffs into coherent subsystem buckets).
- When running single-agent, perform a dedicated read-only review pass checking every dimension below without assuming implementation intent.

## 6 Review Dimensions

1. **Requirements Alignment** — Every linked `AC-*` is satisfied or explicitly out of scope.
2. **Blueprint Alignment** — Components, contracts, data flow, and boundaries match linked and referenced Blueprints.
3. **Architecture & Conventions** — Placement, naming, layering, error handling, logging, and code reuse match repo conventions.
4. **Tests & Build Health** — Unit, integration, E2E, lint, typecheck, and build commands run and pass (note any unrelated baseline failures explicitly).
5. **User-Facing Verification** — Exploratory checks, CLI output, or browser/UI verification for externally observable behavior.
6. **Security, Privacy & Data Safety** — Authn/authz, input validation, secrets handling, PII, migrations, and destructive operations.

## Recording & Verdicts

- Append a new `## Round N` section to `review-log.md` locally or record an immutable round comment via `factorium.py work review <ID>` (never overwrite prior rounds).
- Tag each finding as **Blocking** or **Advisory**, naming the file/area and review dimension.
- Verdict is either **`APPROVED`** (zero blocking findings) or **`CHANGES_REQUESTED`** (fix blocking findings, then run a fresh review round).
- If a finding requires a product or policy judgment call, stop looping and ask the user.
