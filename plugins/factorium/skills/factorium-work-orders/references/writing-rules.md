# Work Orders Writing Rules

## Mandatory Description Sections

1. **Summary** — 2–3 sentences answering: *What is being built or changed, and what outcome does it enable?*
2. **In Scope** — Functional boundaries owned by this Work Order.
   - *Anti-pattern:* Do **not** restate acceptance criteria verbatim or write low-level step-by-step code instructions here.
3. **Out of Scope** — Explicit exclusions and boundaries with adjacent Work Orders to prevent scope creep.
4. **Related Requirements** — Copy **only** the applicable subset of `REQ-*` user stories and `AC-*` bullets **verbatim** from the FRD with identical IDs and wording.
   - *Anti-pattern:* Never rewrite requirement wording or add interpretation/commentary inside this section.
5. **Relevant Blueprint References** — Minimal pointer list citing each informing Blueprint and section:
   `- {Blueprint title} ({BP-ID}), {Section name}: {1–2 sentence summary of what the section governs}`
   - *Anti-pattern:* Do **not** restate Blueprint technical prose or introduce new architectural decisions here.

## Optional E2E Acceptance Tests (Project Rule)

When enabled via `.factorium/rules/work-orders-rules.md`, add an `## E2E Acceptance Tests` section validating each applicable `AC-*`. Keep scenarios independent of test-package or repo layout, prefer accessible selectors and user-visible assertions, and use this format:

```markdown
### {AC-ID}: {Scenario name}

**Preconditions:** {Required user, project, and data state}

**Priority:** {P0/P1/P2}

**Expected behavior:** {Description matching the acceptance criterion}

1. Sign in and navigate to {module}
2. {User action}
3. Assert {expected visible result}
4. {Next action}
5. Assert {state change or persistence}
6. Reopen or reload the relevant view and assert the value persisted, when applicable.
```

## Status Categories & Built-in Statuses

| Category | Built-in Statuses |
|---|---|
| `backlog` | `backlog` |
| `unstarted` | `blocked`, `ready` |
| `started` | `in_progress`, `in_review` |
| `completed` | `completed` |
| `canceled` | `canceled` |

Custom statuses may be added under `.factorium/config.yaml` (`statuses:`) within one of these 5 categories.

## Mission & Parent-Child Rules

- A **Mission** parent Work Order or planning child coordinates multiple child Work Orders (`parent: WO-NNN`).
- Never implement a Mission parent directly as a coding task; execute its concrete leaf Work Orders in dependency order.
- Never start a Work Order whose `blocked_by:` list contains non-completed Work Orders.
- **Multi-Repo Control-Plane Work Orders:** When a feature spans multiple repositories (e.g., `billing-api` and `web-app`), keep one parent Mission Work Order in the control plane and create separate leaf Work Orders per repository (tagging `repo: <id>` or naming the target repo in Scope/Files) so each service PR maps cleanly to its own Work Order.
