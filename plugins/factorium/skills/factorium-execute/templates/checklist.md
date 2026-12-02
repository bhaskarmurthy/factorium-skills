# Work Order Execution Checklist: {{WORK_ORDER_LABEL}}

**Work Order Number:** {{WORK_ORDER_LABEL}}
**Work Order Title:** {{WORK_ORDER_TITLE}}
**Initialized At (UTC):** {{INITIALIZED_AT}}

## Phase 1: Context Gathering

- [ ] Review Work Order description and scope boundaries
- [ ] Identify linked Requirements (`FRD-*` / `REQ-*`) and Blueprints (`BP-*`)
- [ ] Read every connected Requirements document and extract `AC-*` criteria
- [ ] Read every connected Blueprint document
- [ ] Follow `@…` and `#Component` mentions to read all transitively referenced Blueprints
- [ ] Explore analogous code in the repository
- [ ] Update `context.md` via `factorium.py update-wo-context`

- [ ] **Certification: Phase 1 complete. Proceeding to Phase 2.**

## Phase 2: Planning And Implementation

- [ ] Implementation plan documented in `implementation-plan.md` before code edits
- [ ] Testing section documented in `implementation-plan.md`
- [ ] Implementation plan checked against Requirements & Blueprints (Plan-Checker gate)
- [ ] Implemented changes strictly scoped to the Work Order
- [ ] Tests added or updated for changed behavior
- [ ] Blueprint `code_links` or docs updated where relevant

- [ ] **Certification: Phase 2 complete. Proceeding to Phase 3.**

## Phase 3: Review And Verification

- [ ] Review pass completed per `references/review-protocol.md`
- [ ] All acceptance criteria from Work Order and linked Requirements satisfied
- [ ] Architecture aligned with linked Blueprints (or drift documented)
- [ ] User-facing / exploratory verification performed (or `[SKIP]` with reason)
- [ ] Latest `review-log.md` verdict is `APPROVED`

- [ ] **Certification: Phase 3 complete. Proceeding to Final Completion.**

## Final Completion Check

- [ ] All phase certifications above are complete
- [ ] Every checklist item is `[x]` or `[SKIP]` with reason
- [ ] `review-log.md` is complete
- [ ] `implementation-plan.md` reflects what landed
- [ ] `factorium.py validate` passes
- [ ] Work Order status updated to `in_review`
