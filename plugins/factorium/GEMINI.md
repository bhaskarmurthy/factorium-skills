# Factorium — Local-First Software Factory

Local-first, zero-dependency Software Factory skill pack stored in `.factorium/` (no SaaS, database, or MCP server required).

## Entry & Modular Skills (`skills/`)

Start with `skills/factorium/SKILL.md` for session state detection, onboarding interviews, and routing:

- `factorium` — Hub orchestrator, 4-round Greenfield interview, `.factorium/rules/` overrides
- `factorium-requirements` — 6 Product Overview docs, 4-section FRDs (`REQ-*`, `AC-*`), review rubric, Jira migration
- `factorium-blueprints` — C4 Container, Component, and Feature Blueprints, ADRs, `code_links`
- `factorium-work-orders` — Work Order extraction, `phases.yaml`, duplication checks, Mission/dependency rules
- `factorium-execute` — 3-phase execution harness (`checklist.md`, `context.md`, `implementation-plan.md`, `review-log.md`)
- `factorium-tests` — Executable Test Cases (`TC-*`), `test_links`, `AC-*` coverage validation, `diff-links` impacted tests
- `factorium-feedback` — Feedback Inbox (`FB-*`), triage, Theme grooming (`THM-*`), Theme → Work Order
- `factorium-knowledge-base` — Meeting transcripts, research, release notes, topics, Architecture Standards
- `factorium-reverse-engineer` — 5-stage Cooperative/Autonomous brownfield reverse engineering
- `factorium-drift` — Report-only Code Drift, Req↔BP sync, Cross-BP refs, CI Drift Bot (`diff-links`, `run-ci-drift.py`)

## Specialist Subagents (`agents/`)

Read-only fan-out (single-writer parent updates `.factorium/`, sequential fallback on single-agent setups):
- `agents/factorium-product-manager.md`
- `agents/factorium-architect.md`
- `agents/factorium-codebase-analyst.md`
- `agents/factorium-reviewer.md`
- `agents/factorium-drift-auditor.md`

## CLI & Multi-Repo Control Plane

- Zero-dependency Python 3.9+ CLI: `skills/factorium/scripts/factorium.py` (`init`, `status`, `list`, `validate`, `doctor`, `init-wo`, `update-wo-context`, `export`, `diff-links`, `init-ci`).
- Multi-repo control-plane workspaces declare `repositories:` in `.factorium/config.yaml` (overridable via `FACTORIUM_REPO_<UPPER_SNAKE_ID>`) and tag `code_links` with `repo: <id>`.
