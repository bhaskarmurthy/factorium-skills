---
name: factorium-tests
description: >
  Use when authoring, reviewing, running, or auditing `.factorium/tests/` (`TC-*`) test cases,
  mapping test files (`test_links:`) to Acceptance Criteria (`AC-*`) and Blueprints, checking
  AC test coverage, or mapping PR changes to impacted tests via `diff-links`.
---

# Factorium Tests & AC Coverage

Keep executable verification synchronized with Requirements (`AC-*`), Blueprints (`BP-*`), and Work Orders (`WO-*`) under `.factorium/tests/TC-NNN-<slug>.md`.

## Workflow

1. **Read rules & linked specs:** Check `.factorium/rules/` overrides and [references/testing-rules.md](references/testing-rules.md). Read target FRDs (`AC-*`), Blueprints (`BP-*`), and Work Orders (`WO-*`).
2. **Allocate ID:**
   ```bash
   python3 ../factorium/scripts/factorium.py next-id TC --bump
   ```
3. **Author `TC-NNN-<slug>.md`:** Use [templates/test-case.md](templates/test-case.md). Link `requirements:`, `acceptance_criteria:` (`AC-*`), `blueprints:`, `work_orders:`, and `test_links:` (`path`, optional `repo`, `lines`, `note`).
4. **Execute & record results:**
   - Run unit/integration tests with the project's test runner.
   - For `e2e` browser journeys, delegate interactive UI steps to the host harness's browser/Playwright tool if available, or record manual verification steps.
   - Update `status: passing | failing | skipped` and `last_run: YYYY-MM-DD`.
5. **Validate coverage & links:**
   ```bash
   python3 ../factorium/scripts/factorium.py validate --check-code-links
   python3 ../factorium/scripts/factorium.py diff-links --json
   ```
   Confirm `impacted_tests` and `uncovered_active_acs` are addressed before merging.
