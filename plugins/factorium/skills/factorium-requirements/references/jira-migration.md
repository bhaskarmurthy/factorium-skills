# Migrating from Jira (or External Trackers)

Commit to `.factorium/` as the single source of truth. Leave the legacy tracker read-only after cutover.

## Stage 1: Establish Requirements First
1. Export active epics, stories, and acceptance criteria (CSV/JSON/Markdown).
2. Group raw tickets by **user-facing capability** (not 1:1 with Jira epics).
3. Draft or update FRDs under `.factorium/requirements/features/` with clean `REQ-*` and `AC-*` IDs, plus paired Feature Blueprint stubs.
4. Review and confirm the feature hierarchy with the user before creating Work Orders.

## Stage 2: Migrate Active Tickets into Work Orders
1. Convert only active and upcoming tickets (leave completed/obsolete history in the archive).
2. Map each ticket to a `WO-NNN-<slug>.md` under `.factorium/work-orders/` and link `requirements:` and `blueprints:` in frontmatter instead of copying requirement text into tickets.
3. Run `factorium.py validate` to verify all links and dependencies.
