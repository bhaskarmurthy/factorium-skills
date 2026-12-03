---
name: factorium
description: Local-first, zero-dependency Software Factory skill pack for Requirements, C4 Blueprints, Work Orders, Execution Harness, Feedback/Themes, Knowledge Base, Reverse Engineering, and Drift Audits.
version: 1.0.0
---

# Factorium

Start with `skills/factorium/SKILL.md` for session state detection, onboarding interviews, and routing to modular skills under `skills/`.

## Included Skills (`skills/`)

- `factorium`: Hub orchestrator, 4-round Greenfield interview, `.factorium/rules/` overrides
- `factorium-requirements`: 6 Overview docs, 4-section FRDs (`REQ-*`, `AC-*`), review rubric, Jira migration
- `factorium-blueprints`: C4 Container, Component, and Feature Blueprints, ADRs, `code_links`
- `factorium-work-orders`: Work Order extraction, `phases.yaml`, duplication checks, Mission/dependency rules
- `factorium-execute`: 3-phase execution harness (`checklist.md`, `context.md`, `implementation-plan.md`, `review-log.md`)
- `factorium-tests`: Executable Test Cases (`TC-*`), `test_links` to real test files, `AC-*` coverage validation, `diff-links` impacted tests
- `factorium-feedback`: Feedback Inbox (`FB-*`), triage, Themes (`THM-*`), Theme → Work Order
- `factorium-knowledge-base`: Meeting transcripts, research, release notes, topics, Architecture Standards
- `factorium-reverse-engineer`: 5-stage Cooperative/Autonomous brownfield reverse engineering
- `factorium-drift`: Report-only Code Drift, Req↔BP sync, Cross-BP refs, CI Drift Bot

## Specialist Subagents (`agents/`) & CLI

- Read-only specialist prompts: `agents/factorium-product-manager.md`, `agents/factorium-architect.md`, `agents/factorium-codebase-analyst.md`, `agents/factorium-reviewer.md`, `agents/factorium-drift-auditor.md` (single-writer parent updates `.factorium/`).
- Zero-dependency Python 3.9+ CLI: `skills/factorium/scripts/factorium.py` (`init`, `status`, `list`, `validate`, `doctor`, `init-wo`, `update-wo-context`, `export`, `diff-links`, `init-ci`).
- Multi-repo control-plane workspaces declare `repositories:` in `.factorium/config.yaml` and `repo: <id>` on Blueprint `code_links`.
