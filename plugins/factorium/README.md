# Factorium Plugin

This plugin bundles 10 modular AgentSkills and a zero-dependency Python 3 CLI (`skills/factorium/scripts/factorium.py`) for running a local-first Software Factory workflow in `.factorium/`.

- **Entry Skill:** `skills/factorium/SKILL.md`
- **Modular Skills:** `factorium-requirements`, `factorium-blueprints`, `factorium-work-orders`, `factorium-execute`, `factorium-tests`, `factorium-feedback`, `factorium-knowledge-base`, `factorium-reverse-engineer`, `factorium-drift`
- **Specialist Subagents (Read-Only Fan-Out, Single-Writer Parent):** `agents/factorium-product-manager.md`, `agents/factorium-architect.md`, `agents/factorium-codebase-analyst.md`, `agents/factorium-reviewer.md`, `agents/factorium-drift-auditor.md`
- **Zero Hosting / Zero MCP:** All state lives in git-tracked Markdown + YAML files under `.factorium/`.
