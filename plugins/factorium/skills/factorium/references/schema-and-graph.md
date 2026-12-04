# `.factorium/` Schema & Knowledge Graph Reference

## Directory Layout

```text
.factorium/
├── config.yaml                    # Project metadata, counters, statuses, labels, interview_status
├── AGENT-GUIDE.md                 # Concise operating guide & pointers for coding agents
├── README.md                      # Human overview of the workspace
├── onboarding-state.md            # Optional resumable checkpoint for Greenfield interview
├── reverse-engineering-state.md   # Optional resumable checkpoint for Brownfield mapping
├── knowledge-base/              # meeting-transcripts/, product-research/, release-notes/, topics/, standards/, assets/
├── requirements/
│   ├── overview/                # 01-business-problem.md .. 06-technical-requirements.md
│   └── features/<slug>/         # _feature.md + optional <sub-feature>.md
├── blueprints/
│   ├── containers/              # Deployable/runnable C4 containers
│   ├── components/              # Reusable cross-container capabilities
│   └── features/                # 1:1 mirror of requirements/features/ (e.g. <slug>.md, <parent>--<child>.md)
├── work-orders/
│   ├── phases.yaml              # Delivery phase schedule (number, title, status, start_date, end_date, goal)
│   ├── WO-NNN-<slug>.md         # Work Order definitions
│   └── execution/WO-NNN/        # checklist.md, context.md, implementation-plan.md, review-log.md
├── feedback/
│   ├── inbox/                   # FB-NNN-<slug>.md (+ attachments/)
│   └── themes/                  # THM-NNN-<slug>.md
├── tests/                       # TC-NNN-<slug>.md test cases linked to AC-* & test_links
├── reviews/                     # Drift & architecture review reports (drift-YYYY-MM-DD.md)
└── rules/                       # Project-local writing rules & custom-skills/
```

## Knowledge Graph Mention Syntax

1. `` `#ComponentName` `` — Runtime component defined in a ```` ```component ```` block (services, controllers, hooks, workers). Creates an architectural dependency edge.
2. `` `ElementName` `` — Data shape or contract (schema, model, type, enum, request/response, exception, config, feature flag). Does not imply a blueprint-to-blueprint dependency.
3. `@SystemEntity` — Platform document or record reference (`@Checkout Requirements`, `@WO-001`, `@FB-003`, `@THM-001`, `@Architecture Standards`).

## YAML Frontmatter Schemas

- **Overview Doc (`OVR-NN`):** `id`, `type: overview`, `title`, `status: draft | active`, `updated_at`
- **Feature FRD (`FRD-*`):** `id`, `type: feature`, `prefix`, `title`, `parent`, `blueprint` (paired `BP-FEAT-*`), `status: draft | active | deprecated`, `updated_at`
- **Blueprint (`BP-*`):** `id`, `category: container | component | feature`, `title`, `feature_req` (required for `feature`), `updated_at`, `code_links: [{path, lines, note}]`
- **Work Order (`WO-NNN`):** `id`, `title`, `status`, `priority: no_priority | urgent | high | medium | low`, `type: build | fix | requirements | blueprint | knowledge_base | other`, `phase`, `assignee`, `parent`, `blocked_by: []`, `labels: []`, `requirements: []`, `blueprints: []`, `knowledge_base: []`, `feedback: []`, `themes: []`, `pull_requests: []`, `created_at`, `updated_at`
- **Feedback Item (`FB-NNN`):** `id`, `title`, `status: to_process | processed | ignored`, `end_user_email`, `labels: []`, `themes: []`, `work_orders: []`, `attachments: []`, `created_at`
- **Feedback Theme (`THM-NNN`):** `id`, `title`, `status: unresolved | planned | declined | resolved`, `type: bug | feature | enhancement | other`, `priority`, `assignee`, `labels: []`, `feature_req`, `feedback_items: []`, `work_orders: []`, `created_at`, `updated_at`
- **Knowledge Base (`KB-*`):** `id`, `category`, `title`, `date`, `updated_at`
- **Flow Checkpoints (`onboarding-state.md`, `reverse-engineering-state.md`):** `flow`, `status: not_started | in_progress | paused | completed`, `updated_at`, plus flow-specific progress (`current_round`, `scope`, `mode`, `current_stage`, `target_paths`)

## Validation Invariants (`factorium.py validate`)

1. All Markdown records have valid YAML frontmatter and unique `id`s.
2. Every Feature FRD has a paired Feature Blueprint (`blueprint` ↔ `feature_req`).
3. Every Work Order `status`, `priority`, `type`, and cross-module ID reference is valid.
4. No cycles exist in Work Order `blocked_by` or `parent` graphs.
5. Work Orders in `in_review` or `completed` with execution artifacts have zero unchecked `- [ ]` items in their checklist and an `APPROVED` verdict in their review log / latest review comment.
6. In tracker mode (`stores.work.provider: github | linear`), `@#N` / `@TEAM-N` mentions in docs must resolve to existing tracker issues. Pass `--strict` in CI to fail if the tracker is unreachable.

## External Work Store (`stores.work`)

When `stores.work.provider` is `github` or `linear` in `config.yaml`, Work Orders, phases, execution artifacts (checklist in issue body markers; context, plan, and immutable review-round comments), Feedback, and Themes live in the tracker using native IDs (`#123`, `ENG-123`) as the single source of truth. Requirements, Blueprints, KB, Tests, Reviews, and Rules remain in `.factorium/` in git. See [stores/local.md](stores/local.md), [stores/github-issues.md](stores/github-issues.md), and [stores/linear.md](stores/linear.md).

## Unified Control-Plane Multi-Repo Pattern

For multi-repo systems (e.g., separate frontend, backend API, and worker repositories), store `.factorium/` in a dedicated control-plane repository and declare sibling repositories in `.factorium/config.yaml`:

```yaml
repositories:
  - id: web-app
    path: ../web-app
    url: https://github.com/org/web-app
    default_branch: main
  - id: billing-api
    path: ../billing-api
    url: https://github.com/org/billing-api
    default_branch: main
```

- **Environment overrides:** `FACTORIUM_REPO_<UPPER_SNAKE_ID>` (e.g. `FACTORIUM_REPO_BILLING_API=/abs/path/to/billing-api`) overrides `path` in CI or custom local layouts.
- **Blueprint `code_links`:** Include `repo: <id>` on each `code_links` entry in multi-repo workspaces:
  ```yaml
  code_links:
    - repo: billing-api
      path: src/routes/checkout.ts
      lines: "1-65"
      note: "Checkout endpoint"
  ```
- **Validation semantics:** Unknown `repo` IDs fail `validate --check-code-links`. Declared repos not cloned locally emit a warning (and skip path checks) rather than failing, so partial local checkouts and single-service CI runners work cleanly.
