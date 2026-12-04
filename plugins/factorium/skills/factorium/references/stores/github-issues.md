# Work Store Guide: GitHub Issues

Work Orders, phases, execution artifacts, Feedback, and Themes are stored directly in GitHub Issues for the configured repository (`owner/name`). Project docs (`requirements/`, `blueprints/`, `knowledge-base/`, `tests/`, `reviews/`) remain in git.

## Configuration & Auth

```yaml
stores:
  work:
    provider: github
    github:
      repo: owner/name
      allow_email_in_issues: false   # default: redacts end_user_email to opaque end_user_ref
```

- **Auth:** `GH_TOKEN` / `GITHUB_TOKEN` env var, or `gh auth login` (`gh auth token` is read automatically).
- **Initialize or migrate:**
  - New workspace: `python3 ../factorium/scripts/factorium.py init --work-provider github --github-repo owner/name --apply-setup`
  - Existing `.factorium/` workspace: `python3 ../factorium/scripts/factorium.py migrate-work --to github --github-repo owner/name`
- **Verify setup:** `python3 ../factorium/scripts/factorium.py doctor`

## IDs & Field Mapping

- **Native IDs:** `#123` (assigned by GitHub Issues). `next-id WO|FB|THM` is disabled in GitHub mode.
- **Statuses:** `completed` -> closed (`completed`); `canceled` -> closed (`not_planned`); open statuses -> `status:<name>` labels (`status:backlog`, `status:ready`, `status:blocked`, `status:in_progress`, `status:in_review`).
- **Priority & Type:** `priority:<level>` and `type:<kind>` labels.
- **Phases:** GitHub Milestones titled `Phase <N>: <Title>` (manage via `factorium.py work phase`).
- **Parent & `blocked_by`:** Native GitHub sub-issues and issue dependencies (`addSubIssue` / `addBlockedBy`), with automatic fallback to `Factorium links` body block if unavailable.
- **Feedback & Themes:** Issues labeled `factorium:feedback` (`to_process`=open, `processed`=closed completed, `ignored`=closed not planned) and `factorium:theme`. Raw `end_user_email` is redacted to `user-<hash>` in `end_user_ref` by default to prevent PII leaks in public repos.

## Execution Artifacts

- **Checklist:** Stored inside the issue body between `<!-- factorium:checklist:start -->` and `<!-- factorium:checklist:end -->`. Always edit via `factorium.py work artifact set #N checklist` or `init-wo #N` so the Work Order description and `Factorium links` block are preserved.
- **Context & Implementation Plan:** Single comments marked with `<!-- factorium:context -->` and `<!-- factorium:plan ... -->`, updated in place via `update-wo-context` and `work artifact set`.
- **Review Log:** Immutable per-round comments (`<!-- factorium:review round=N verdict=... -->`) appended via `factorium.py work review #N`.

## Action Mapping (CLI & Optional MCP)

Deterministic checks (`validate`, `status`, `list`, `doctor`, `draft-release-notes`) always run through `factorium.py`. Agents may also use GitHub MCP tools or `gh` for ad-hoc reads, but prefer `factorium.py work ...` for writes so markers, labels, and PII redaction stay consistent:

| Action | Command |
|---|---|
| Create WO / FB / THM | `factorium.py work create work-order|feedback|theme --title "..." ...` |
| Update status / fields | `factorium.py work update #123 --status in_progress ...` |
| Manage phases | `factorium.py work phase --number 1 --title "Core" --end 2026-12-31` |
| Init execution | `factorium.py init-wo #123` |
| Update context | `factorium.py update-wo-context #123 --status in_progress --requirement ...` |
| Save checklist / plan | `factorium.py work artifact set #123 checklist|plan --file ...` |
| Append review round | `factorium.py work review #123 --file ...` |
| Validate (offline-safe) | `factorium.py validate` (use `--strict` in CI to fail if tracker is unreachable) |
