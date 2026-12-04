# Writing Implementation Plans

Write the implementation plan (`.factorium/work-orders/execution/WO-NNN/implementation-plan.md` in `local` mode, or `factorium.py work artifact set <ID> plan` in tracker mode) **before** modifying any product code. Replace all template placeholder italics with concrete, Work-Order-specific details.

## Required Sections

1. **Summary** — 1–3 sentences on what this Work Order delivers and the high-level approach.
2. **Code Reuse And Package Structure** — Existing files/services/hooks/utilities/schemas/tests to reuse or follow as patterns, plus the exact files/directories intentionally created or modified (grouped by module/layer).
3. **Components And Flow** — Blueprint-defined components (`#Component`), supporting components, public interfaces/signatures/request-response shapes, and step-by-step call/data flow.
4. **Steps** — Ordered implementation steps producing compilable, reviewable intermediate states (noting parallelizable steps).
5. **Testing** — Automated and manual tests (unit, integration, E2E, contract), new/changed test files, key scenarios, and exact commands to run.
