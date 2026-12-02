---
name: factorium-knowledge-base
description: >
  Use when curating supporting context in `.factorium/knowledge-base/`: meeting transcripts,
  competitive/product research, release notes, ongoing topic decisions, or architecture standards.
---

# Factorium Knowledge Base

The Knowledge Base stores durable context that informs Requirements, Blueprints, Work Orders, and Drift/Standards reviews.

## Preset Workflows & Templates

Read [references/kb-workflows.md](references/kb-workflows.md) for the exact curation protocol for each folder:

| Workflow | Folder | Template |
|---|---|---|
| **Collect Meeting Transcripts** | `.factorium/knowledge-base/meeting-transcripts/` | [templates/meeting-transcript.md](templates/meeting-transcript.md) |
| **Product Research** | `.factorium/knowledge-base/product-research/` | [templates/product-research.md](templates/product-research.md) |
| **Release Notes** | `.factorium/knowledge-base/release-notes/` | [templates/release-notes.md](templates/release-notes.md) (or `factorium.py draft-release-notes --version vX.Y.Z --write`) |
| **Topic Guidelines** | `.factorium/knowledge-base/topics/` | [templates/topic-decision.md](templates/topic-decision.md) |
| **Architecture Standards** | `.factorium/knowledge-base/standards/` | Concrete, testable architectural rules used by `factorium-drift` |

## Rules

1. Check `.factorium/rules/` for project-specific placement or formatting rules before writing.
2. Search existing KB documents before creating a new one to avoid duplicates (especially for meeting transcripts).
3. Include frontmatter (`id`, `category`, `title`, `date`, `updated_at`) and cite sources/dates.
4. For automated release-note upkeep after completing a phase, run `python3 ../factorium/scripts/factorium.py draft-release-notes --version vX.Y.Z --write` and review customer-facing wording.
5. Run `python3 ../factorium/scripts/factorium.py validate` after adding or editing KB documents.
