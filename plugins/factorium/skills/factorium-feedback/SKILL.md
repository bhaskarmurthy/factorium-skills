---
name: factorium-feedback
description: >
  Use when logging customer feedback (`FB-NNN`), triaging inbox reports into Themes (`THM-NNN`),
  grooming overlapping or stale themes, or creating Work Orders from feedback themes under `.factorium/feedback/`.
---

# Factorium Feedback & Themes

Turn individual user reports (`FB-NNN`) into evidence-backed product signals (`THM-NNN`) linked to Requirements and Work Orders.

## Before Authoring

1. Read [references/triage-and-grooming.md](references/triage-and-grooming.md) and [references/theme-writing.md](references/theme-writing.md).
2. Check `.factorium/rules/feedback-rules.md` (if present) for project-specific overrides.
3. Generate sequential IDs via:
   ```bash
   python3 ../factorium/scripts/factorium.py next-id FB --bump
   python3 ../factorium/scripts/factorium.py next-id THM --bump
   ```

## Core Workflows

1. **Log Feedback:** Create `.factorium/feedback/inbox/FB-NNN-<slug>.md` from [templates/feedback-item.md](templates/feedback-item.md) (`status: to_process`).
2. **Triage Feedback (7-step workflow):** Read `FB-NNN` + attachments → map to `FRD-*` → match existing `THM-NNN` or create a new theme using the template family (`bug-theme.md`, `enhancement-theme.md`, `feature-request-theme.md`) → extract verbatim quote → update theme brief → check Work Order coverage → mark `FB-NNN` `processed` (unless bug lacks repro steps/root cause).
3. **Groom Themes:** Merge overlapping themes, split overloaded themes, or mark stale themes `declined` / `resolved`.
4. **Create Theme Work Order:** When an `unresolved` or `planned` theme has no covering Work Order, draft one via `factorium-work-orders` and link `themes: [THM-NNN]`.
5. **Validate:** Run `python3 ../factorium/scripts/factorium.py validate`.
