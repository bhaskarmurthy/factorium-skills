# Work Store Guide: Local (`.factorium/` Files)

Default zero-hosting store. Work Orders, phases, execution artifacts, Feedback, and Themes live as Markdown/YAML files inside `.factorium/`.

## Configuration (`.factorium/config.yaml`)

`stores.work.provider: local` (or omitted, since `local` is the default).

## Action Mapping

| Action | Local Location / Command |
|---|---|
| Next ID | `python3 ../factorium/scripts/factorium.py next-id WO|FB|THM --bump` |
| Create Work Order | Write `.factorium/work-orders/WO-NNN-<slug>.md` or run `factorium.py work create work-order --title ...` |
| Update Work Order / Status | Edit YAML frontmatter in `.factorium/work-orders/WO-NNN-*.md` or run `factorium.py work update WO-NNN --status ...` |
| Manage Phases | Edit `.factorium/work-orders/phases.yaml` or run `factorium.py work phase --number N --title ...` |
| Initialize Execution | `python3 ../factorium/scripts/factorium.py init-wo WO-NNN` (creates `.factorium/work-orders/execution/WO-NNN/`) |
| Update Context | `python3 ../factorium/scripts/factorium.py update-wo-context WO-NNN ...` |
| Edit Checklist / Plan | Edit `execution/WO-NNN/checklist.md` and `implementation-plan.md` (or `factorium.py work artifact set`) |
| Record Review Round | Append `## Round N` to `execution/WO-NNN/review-log.md` (or `factorium.py work review WO-NNN ...`) |
| Log / Triage Feedback | Write `.factorium/feedback/inbox/FB-NNN-<slug>.md` and `.factorium/feedback/themes/THM-NNN-<slug>.md` (or `factorium.py work create feedback|theme`) |
| Validate & Status | `python3 ../factorium/scripts/factorium.py validate` / `status` / `list` |
