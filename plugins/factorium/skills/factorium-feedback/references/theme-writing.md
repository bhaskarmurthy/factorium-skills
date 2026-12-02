# Theme Writing (Template Family)

Route to the matching template based on the theme's `type`:

| Theme `type` | Template | Focus |
|---|---|---|
| `bug` | [../templates/bug-theme.md](../templates/bug-theme.md) | Symptoms, reproduction conditions, affected component/feature, severity |
| `enhancement` | [../templates/enhancement-theme.md](../templates/enhancement-theme.md) | Current friction, desired improvement, user impact |
| `feature` | [../templates/feature-request-theme.md](../templates/feature-request-theme.md) | Unmet user job, proposed capability, success signal |

## Naming & Priority Rules
- **Title:** Concise, root-cause or outcome-focused (under 80 chars).
- **Priority:** `urgent` (data loss/outage/blocker), `high` (frequent pain or key account blocker), `medium` (clear friction with workaround), `low` (nice-to-have).
- **Quotes:** Always preserve verbatim user words and cite `FB-NNN`.
