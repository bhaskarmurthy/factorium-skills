# Feedback Triage & Theme Grooming

## 7-Step Triage Feedback Workflow

For each `to_process` item (`factorium.py list feedback --status to_process` or `.factorium/feedback/inbox/`):
1. **Read in full:** Inspect feedback content and any referenced attachments.
2. **Map feature:** Identify the relevant Feature Requirements Document (`FRD-*`), if clear.
3. **Match or create theme:** Search existing themes (`factorium.py list themes` or `.factorium/feedback/themes/`) for a matching root cause. If none fits, create a new theme using [theme-writing.md](theme-writing.md).
4. **Extract verbatim quote:** Copy an exact, representative passage into the theme's `## Quotes` section with attribution (`FB-NNN` or `#N`/`ENG-N`).
5. **Update theme brief:** Refine the theme's brief if the new evidence changes scope, frequency, or impact.
6. **Check Work Order coverage:** Verify whether any `WO-NNN` already covers the theme.
7. **Set status:** Mark `FB-NNN` as `processed` — **unless** it is a bug report lacking reproduction steps or root cause (leave `to_process` and note what is missing).

## Groom Themes

- **Merge:** Combine duplicate themes by moving quotes, `feedback_items`, and `work_orders` into the canonical theme and marking the redundant one `declined` (or removing it and updating `FB-*` references).
- **Split:** Separate distinct root causes into independent `THM-NNN` records.
- **Resolve / Decline:** Mark themes `resolved` once all linked Work Orders are `completed`, or `declined` if intentionally out of scope.

## Create Theme Work Order

When a high-priority or multi-quote theme has `work_orders: []`:
- Inspect the linked `FRD-*` and paired Feature Blueprint (`BP-FEAT-*`).
- Create a `WO-NNN` (`type: fix` for bugs, `build` for features/enhancements), link `themes: [THM-NNN]` and `feedback: [FB-...]`, and update `THM-NNN` status to `planned`.
