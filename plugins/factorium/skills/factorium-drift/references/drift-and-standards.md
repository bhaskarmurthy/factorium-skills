# Drift Detection & Architecture Standards Rubric

## Report Format (`.factorium/reviews/drift-YYYY-MM-DD.md`)

```markdown
---
id: REV-YYYY-MM-DD
title: "Drift & Standards Review — YYYY-MM-DD"
date: YYYY-MM-DD
status: open
---

# Drift & Standards Review — YYYY-MM-DD

## Findings

### [DRIFT-001] <Short Title>
- **Kind:** Code Drift | Req-BP Sync | Cross-BP Ref | Architecture Standard
- **Severity:** High | Medium | Low
- **Target:** `<BP-ID or FRD-ID>` (`<file:lines>`)
- **Rule / Contract Violated:** _Exact quote or requirement/blueprint citation_
- **Evidence:** _What the code or changed doc actually does_
- **Recommended Action:** _Update Blueprint / Update Code / Update FRD_
```

## Rules
- **Contradictions only for Code Drift:** Unbuilt requirements or future-phase Blueprints are *not* drift. Only flag behavior where implemented code contradicts a documented Blueprint contract or `AC-*`.
- **Do not invent standards:** If `.factorium/knowledge-base/standards/architecture-standards.md` is missing or ambiguous on a point, note the gap rather than fabricating a rule.
- **Check existing open findings** in `.factorium/reviews/` to avoid duplicate reports.
