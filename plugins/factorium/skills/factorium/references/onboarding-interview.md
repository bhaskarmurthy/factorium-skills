# Greenfield Onboarding & Strategy Interview

## Non-Gated Triggering

This interview has **no lifecycle prerequisite**. Run it at any time:
- **Greenfield:** Empty repo starting from an idea (`scope: full_product`).
- **Post-Brownfield ("Why" Discovery):** After reverse engineering code, to fill business motivation, personas, and KPIs (`scope: refresh_overview`).
- **Mid-Lifecycle Pivot / New Vertical:** On an active `.factorium/` workspace to refresh strategy or scope a new product vertical (`scope: new_vertical`).

## Interrupt & Resume Protocol

1. **Checkpoint every turn/round:** Save progress to `.factorium/onboarding-state.md` (from `templates/onboarding-state.md`) and update the target `.factorium/requirements/overview/*.md` files immediately after each round. Also keep `interview_status` in `.factorium/config.yaml` synced (`in_progress` / `completed`).
2. **Pause cleanly on interruption:** If the user stops or switches to another task (e.g., *"Actually, fix this bug first"*), set `status: paused` in `.factorium/onboarding-state.md` with a clear `## Next Resume Point` and handle the new request immediately without friction.
3. **Never overwrite confirmed work:** On resume, read `.factorium/onboarding-state.md` and existing Overview docs first; only fill missing/draft sections unless the user asks to revise confirmed ones.

## Entry Modes & Pacing

Offer three entry styles upfront:
1. **Guided interview** — 2–3 questions at a time across 4 rounds.
2. **Just start talking / Document drop** — user pastes notes, PRDs, or ideas; extract facts silently into Overview/FRD files and only ask about gaps.
3. **Switch to Brownfield** — if existing code is detected, offer `factorium-reverse-engineer` (`../factorium-reverse-engineer/SKILL.md`).

**Core principles:**
- **Ask 2–3 questions at a time** — never dump a wall of questions.
- **Explain *why* when not obvious** (e.g., *"I ask for measurable metrics now so future Work Orders and reviews have clear success targets"*).
- **Handle "I don't know" gracefully:** Help estimate or mark `[Estimated]` / `[TBD]` in the doc and list it under `## Open / Estimated Items` in `onboarding-state.md`.
- **Reflect & confirm:** After each round, summarize what you captured in 2–3 natural sentences and confirm before saving and advancing.

---

## Round 1: Problem & Current State
**Targets:** `01-business-problem.md`, `02-current-state.md`
- *Questions (pick 2–3):* What core pain point are you solving and for whom? How do users handle this today, and where does the status quo break down or cost time/money?
- *Why it matters:* Anchors every downstream feature in real user pain rather than solution-first assumptions.

## Round 2: Vision, Personas & Metrics
**Targets:** `03-product-description.md`, `04-personas.md`, `05-success-metrics.md`
- *Questions (pick 2–3):* How would you describe the product in 2–3 sentences? Who are the 2–3 primary user personas and what does a win look like for each? Which 2–4 measurable KPIs will prove it works?
- *Silent cross-check:* Do the KPIs directly measure the pain points from Round 1? If not, gently ask.

## Round 3: Technical Constraints & MVP Scope
**Targets:** `06-technical-requirements.md`, initial FRDs under `requirements/features/` (with paired `blueprints/features/` stubs)
- *Questions (pick 2–3):* What hard technical, security, compliance, or stack constraints must we respect? Should we scope one flagship feature first or outline the full MVP feature set?
- *Silent cross-check:* Do the proposed features serve the Round 2 personas and fit within the Round 3 technical constraints?

## Round 4: Architecture, Work Orders & Host Handoff
- Update `.factorium/onboarding-state.md` (`status: completed`, `completed_rounds: [1, 2, 3, 4]`) and `config.yaml` (`interview_status: completed`).
- Offer next steps (user chooses):
  1. Draft Container, Component, and Feature Blueprints (`factorium-blueprints`).
  2. Extract initial Work Orders into Phase 1 (`factorium-work-orders`).
  3. Customize `.factorium/AGENT-GUIDE.md` and optionally add a host instruction pointer per [host-handoff.md](host-handoff.md).
  4. Run `factorium.py validate` and `factorium.py dashboard`.
