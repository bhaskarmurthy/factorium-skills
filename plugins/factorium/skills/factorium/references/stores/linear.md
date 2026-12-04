# Work Store Guide: Linear

Work Orders, phases, execution artifacts, Feedback, and Themes are stored directly in Linear for the configured team (`ENG`). Project docs (`requirements/`, `blueprints/`, `knowledge-base/`, `tests/`, `reviews/`) remain in git.

## Configuration & Auth

```yaml
stores:
  work:
    provider: linear
    linear:
      team: ENG
      phases_as: projects   # projects | cycles
    field_map:
      status:
        in_review: "In Review"   # optional custom Linear workflow state overrides
```

- **Auth:** `LINEAR_API_KEY` environment variable (Linear Settings -> Security & access -> Personal API keys).
- **Initialize or migrate:**
  - New workspace: `python3 ../factorium/scripts/factorium.py init --work-provider linear --linear-team ENG --apply-setup`
  - Existing `.factorium/` workspace: `python3 ../factorium/scripts/factorium.py migrate-work --to linear --linear-team ENG`
- **Verify setup:** `python3 ../factorium/scripts/factorium.py doctor`

## IDs & Field Mapping

- **Native IDs:** `ENG-123` (assigned by Linear). `next-id WO|FB|THM` is disabled in Linear mode.
- **Statuses:** Mapped to Linear workflow states (matched by `field_map.status`, normalized state name, or Linear state `type`: `backlog`, `unstarted`, `started`, `completed`, `canceled`).
- **Priority & Type:** Native Linear priority (`0`–`4`) and `type:<kind>` labels.
- **Phases:** Linear Projects titled `Phase <N>: <Title>` (default) or Linear Cycles when `phases_as: cycles`.
- **Parent & `blocked_by`:** Native Linear parent/sub-issues and `blocks` issue relations.
- **Feedback & Themes:** Issues labeled `factorium:feedback` (`to_process` -> Triage/Backlog, `processed` -> Done, `ignored` -> Canceled) and `factorium:theme`.
- **Cross-module links:** `requirements`, `blueprints`, `knowledge_base`, `feedback`, `themes`, `feature_req` are stored in the `Factorium links` block in the issue description.

## Execution Artifacts

- **Checklist:** Stored inside the issue description between `<!-- factorium:checklist:start -->` and `<!-- factorium:checklist:end -->`. Always edit via `factorium.py work artifact set` or `init-wo` so the description and links block are preserved.
- **Context & Implementation Plan:** Single comments marked with `<!-- factorium:context -->` and `<!-- factorium:plan ... -->`, updated in place via `update-wo-context` and `work artifact set`.
- **Review Log:** Immutable per-round comments (`<!-- factorium:review round=N verdict=... -->`) appended via `factorium.py work review ENG-123`.

## Action Mapping (CLI & Optional MCP)

Deterministic checks (`validate`, `status`, `list`, `doctor`, `draft-release-notes`) always run through `factorium.py`. Agents may use Linear MCP tools for reading or searching, and should use `factorium.py work ...` for writes so markers and `Factorium links` stay valid:

| Action | Command |
|---|---|
| Create WO / FB / THM | `factorium.py work create work-order|feedback|theme --title "..." ...` |
| Update status / fields | `factorium.py work update ENG-123 --status in_progress ...` |
| Manage phases | `factorium.py work phase --number 1 --title "Core"` |
| Init execution | `factorium.py init-wo ENG-123` |
| Update context | `factorium.py update-wo-context ENG-123 --status in_progress --requirement ...` |
| Save checklist / plan | `factorium.py work artifact set ENG-123 checklist|plan --file ...` |
| Append review round | `factorium.py work review ENG-123 --file ...` |
| Validate (offline-safe) | `factorium.py validate` (use `--strict` in CI to fail if tracker is unreachable) |
