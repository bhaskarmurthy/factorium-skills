# Scope & Design Challenge (Pre-FRD Critique Lens)

Run this lightweight challenge **before** locking new `REQ-*` items or pivoting an existing feature so planning is not just passive transcription.

## 4 Framing Checks

1. **Problem Reality:** What breaks for users or the business if we do nothing for 90 days?
2. **Scope Posture:** Explicitly choose one before drafting `REQ-*`:
   - **Hold** — keep proposed scope tight and clarify edge cases.
   - **Reduce** — cut to the sharpest MVP wedge that still delivers standalone value.
   - **Expand** — capture a missing high-leverage capability that unlocks the whole workflow.
3. **Non-Goals & Risky Assumptions:** List explicit out-of-scope deferrals and unvalidated assumptions upfront so downstream Blueprints and Work Orders do not guess.
4. **UX & User-Journey Critique (Design Lens):** For user-facing features, inspect:
   - Primary user flow (entry point → core action → confirmation)
   - Empty, loading, and error/recovery states
   - Edge interactions & accessibility (without prescribing CSS or pixel layouts)

## Output & Delegation

- Optionally delegate an independent shaping/critique pass to `factorium-product-manager` (read-only).
- Summarize **Scope Decisions** and **Challenge Notes** with the user, confirm, and then author the FRD (`REQ-*` / `AC-*`).
