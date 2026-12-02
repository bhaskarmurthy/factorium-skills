# Project Rules, Template Families & Per-User Overrides

Skill Rules ensure agents read your project's current writing standards before mutating any record in `.factorium/`. Factorium enforces this discipline using local git-tracked files.

## Resolution Order Before Authoring

Before creating or editing a record in `.factorium/`, check in this order:
1. **Skill baseline:** The `references/writing-rules.md` inside the active `factorium-*` skill.
2. **Project override:** `.factorium/rules/<module>-rules.md` (e.g., `requirements-rules.md`, `blueprints-rules.md`, `work-orders-rules.md`, `feedback-rules.md`).
3. **Custom project skills:** `.factorium/rules/custom-skills/*.md` matching the task's trigger `description:`.

Project overrides extend or refine the baseline (for example, adding a mandatory `E2E Acceptance Tests` section to Work Orders or custom ADR fields).

## Pattern 1: Template Families
A parent rule or skill can route to variant-specific templates based on record `type` or `category`.
For example, `factorium-feedback` routes `Theme Writing` to:
- `templates/bug-theme.md`
- `templates/enhancement-theme.md`
- `templates/feature-request-theme.md`

## Pattern 2: Per-User Style Overrides
Teams can keep one shared project standard while allowing individual contributors to opt into personal formatting under `.factorium/rules/custom-skills/user-<name>.md` without forking the shared `.factorium/rules/` files.

## Pattern 3: Skill-Suggestion Reflection (Pattern Harvesting)
When Work Order execution (`factorium-execute`) or repeated `review-log.md` findings reveal a recurring codebase convention, pitfall, or multi-step recipe:
1. Summarize the observed pattern and cite the `review-log.md` or file evidence.
2. **Propose** (never silently create) adding a project-local skill at `.factorium/rules/custom-skills/<slug>.md` with YAML frontmatter (`name`, `description`) and concise actionable rules.
3. Only write the custom skill after user confirmation.
