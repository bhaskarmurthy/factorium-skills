# Testing Rules & Acceptance Criteria Coverage

## Schema (`.factorium/tests/TC-NNN-<slug>.md`)

Required YAML frontmatter:
- `id`: `TC-NNN` (unique across `.factorium/`)
- `title`: concise test case title
- `type`: `unit | integration | e2e | security | performance`
- `status`: `draft | ready | passing | failing | skipped`
- `requirements`: list of `FRD-*` or `REQ-*` IDs
- `acceptance_criteria`: list of exact `AC-*` IDs verified by this test case
- `blueprints`: list of `BP-*` IDs covered
- `work_orders`: list of `WO-*` IDs (optional `[]`)
- `test_links`: list of `{repo?, path, lines?, note?}` pointing to real test files in the repo (or declared multi-repo service repo)
- `last_run`: `"YYYY-MM-DD"` or `null`
- `updated_at`: `"YYYY-MM-DD"`

## Coverage & CI Discipline

1. **AC Traceability:** Every `AC-*` in an `active` FRD should map to at least one `TC-*` in `acceptance_criteria:`. Once `.factorium/tests/` has at least one `TC-*`, `factorium.py validate` warns on any uncovered active `AC-*`.
2. **Real `test_links`:** `validate --check-code-links` verifies that every `test_links[].path` (and optional `lines: "start-end"`) exists on disk, supporting `repo:` for multi-repo control-plane workspaces.
3. **CI `diff-links`:** `factorium.py diff-links --json` reports `impacted_tests` whenever changed files overlap `test_links` or impacted Blueprints/FRDs so CI can run or highlight affected tests.
