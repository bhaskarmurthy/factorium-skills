# Knowledge Base Workflows

## 1. Collect Meeting Transcripts
- Save under `.factorium/knowledge-base/meeting-transcripts/YYYY-MM-DD-<slug>.md`.
- Deduplicate by date + meeting title/source before creating.
- Capture attendees, key decisions, open questions, and action items linking `@FRD-*` or `@WO-*`.

## 2. Product Research
- Save under `.factorium/knowledge-base/product-research/<slug>.md`.
- Record comparable tools, evidence/URLs, strengths/gaps, and concrete takeaways for our product.

## 3. Release Notes (Automated Upkeep)
- Generate a draft from completed Work Orders via:
  ```bash
  python3 ../factorium/scripts/factorium.py draft-release-notes --version v0.2.0 --phase 2 --write
  ```
- Save under `.factorium/knowledge-base/release-notes/<version>.md`.
- Ground every bullet in `completed` Work Orders (`WO-NNN`) and merged PRs from `.factorium/work-orders/`.
- Refine bullets into customer-facing language (outcomes, not internal refactors), and check if any linked Topic/Standards docs became stale.

## 4. Topic Guidelines
- Save under `.factorium/knowledge-base/topics/<slug>.md`.
- Track ongoing product/architecture discussions: options considered, current alignment, owners, and source links.

## 5. Architecture Standards
- Save under `.factorium/knowledge-base/standards/architecture-standards.md`.
- Write concrete, verifiable rules (e.g., *"Controllers must delegate business logic to services"* rather than *"Keep code clean"*) so `factorium-drift` can audit Blueprints against them.
