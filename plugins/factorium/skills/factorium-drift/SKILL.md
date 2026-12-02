---
name: factorium-drift
description: >
  Use when checking for Code Drift against Blueprints/Requirements (`git diff` vs `code_links`),
  syncing Requirements and Blueprints, checking cross-Blueprint `#Component` references, or
  reviewing Blueprints against `.factorium/knowledge-base/standards/architecture-standards.md`.
---

# Factorium Drift & Architecture Review

Keep `.factorium/` truthful as code, requirements, and architecture evolve. **Drift checks are report-only:** write findings to `.factorium/reviews/drift-YYYY-MM-DD.md` instead of silently rewriting documents or code.

## Four Audit Modes

Read [references/drift-and-standards.md](references/drift-and-standards.md) for the exact rubric for each mode. When multiple modes or subsystems are audited, fan out in parallel using read-only `factorium-drift-auditor` subagents (single-writer parent merges findings into `.factorium/reviews/`; sequential fallback if single-agent; see [../factorium/references/subagent-delegation.md](../factorium/references/subagent-delegation.md)):

1. **Detect Code Drift:** Compare recent changes (`git diff` or specified files) against Blueprint `code_links:` and linked FRDs. Flag only **contradictions** (not unbuilt planned features). Suggest `code_links:` updates when line ranges shifted.
2. **Sync Requirements & Blueprints:** Compare each FRD (`REQ-*` / `AC-*`) against its paired Feature Blueprint (`BP-FEAT-*`) to surface missing, contradicting, or obsolete coverage.
3. **Check Blueprint References:** When a Component or Container Blueprint changes, find all Blueprints referencing its `#ComponentName`s and check for broken contracts or stale assumptions.
4. **Enforce Architecture Standards:** Compare changed Blueprints against `.factorium/knowledge-base/standards/architecture-standards.md`. Cite the exact violated rule, consequence, and concrete next step.

## Self-Hosted CI & Git Hook Automation

- Run `python3 ../factorium/scripts/factorium.py diff-links --json` to map changed files to impacted Blueprints/FRDs and spot uncovered code.
- Run `python3 ../factorium/scripts/factorium.py init-ci --target all` to install the GitHub Actions workflow (`.github/workflows/factorium-drift.yml` with `/driftbot` support) and `.factorium/hooks/pre-push`. See [references/ci-automation.md](references/ci-automation.md).
