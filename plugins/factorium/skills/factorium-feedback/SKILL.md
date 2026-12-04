---
name: factorium-feedback
description: >
  Use when logging customer feedback (`FB-NNN` or tracker issue), triaging inbox reports into Themes
  (`THM-NNN` or tracker issue), grooming overlapping or stale themes, or creating Work Orders from
  feedback themes under `.factorium/feedback/` or a configured GitHub Issues / Linear work store.
---

# Factorium Feedback & Themes

Turn individual user reports into evidence-backed product signals (Themes) linked to Requirements and Work Orders.

## Before Authoring

1. Read [references/triage-and-grooming.md](references/triage-and-grooming.md) and [references/theme-writing.md](references/theme-writing.md).
2. Check `stores.work.provider` in `.factorium/config.yaml` and `.factorium/rules/feedback-rules.md` (if present) for project-specific overrides.
3. **Local mode only:** generate sequential IDs via `factorium.py next-id FB --bump` and `next-id THM --bump`. In `github` / `linear` mode, the tracker assigns native IDs via `factorium.py work create feedback|theme`. Note: on GitHub, raw `end_user_email` is redacted to an opaque `end_user_ref` by default unless `allow_email_in_issues: true`.

## Core Workflows

1. **Log Feedback:** Create a feedback item (`FB-NNN-<slug>.md` from [templates/feedback-item.md](templates/feedback-item.md) locally, or `factorium.py work create feedback` in tracker mode) with `status: to_process`.
2. **Triage Feedback (7-step workflow):** Read feedback + attachments → map to `FRD-*` → match existing Theme or create a new theme using the template family (`bug-theme.md`, `enhancement-theme.md`, `feature-request-theme.md`) → extract verbatim quote → update theme brief → check Work Order coverage → mark feedback `processed` (unless bug lacks repro steps/root cause).
3. **Groom Themes:** Merge overlapping themes, split overloaded themes, or mark stale themes `declined` / `resolved`.
4. **Create Theme Work Order:** When an `unresolved` or `planned` theme has no covering Work Order, draft one via `factorium-work-orders` and link `themes: [<THM-ID>]`.
5. **Validate:** Run `python3 ../factorium/scripts/factorium.py validate`.
