# Factorium — Local-First Software Factory Agent Skills

**Current version:** 1.0.0 · **License:** [MIT](LICENSE)

A **local-first, zero-dependency, multi-harness** AgentSkills plugin pack that turns your coding assistant into a complete Software Factory. Factorium keeps product requirements, C4 architecture blueprints, dependency-aware work orders, implementation execution logs, user feedback, and code **synchronized inside a portable `.factorium/` directory** in your git repository — with **no hosted SaaS, no database, and no MCP server required**.

---

## Table of Contents

- [What You Get](#what-you-get)
- [Prerequisites & Installation](#prerequisites--installation)
- [First 5 Minutes (Try It Right Now)](#first-5-minutes-try-it-right-now)
- [How to Use It & Example Prompts](#how-to-use-it--example-prompts)
- [How It Works (The Software Factory Loop)](#how-it-works-the-software-factory-loop)
- [Included Skills & Specialist Subagents](#included-skills--specialist-subagents)
- [Repository & `.factorium/` Structure](#repository--factorium-structure)
- [Zero-Dependency CLI (`factorium.py`)](#zero-dependency-cli-factoriumpy)
- [Automated Drift Bot (CI & Git Hooks)](#automated-drift-bot-ci--git-hooks)
- [Monorepo & Multi-Repo (Unified Control-Plane) Support](#monorepo--multi-repo-unified-control-plane-support)
- [Optional Tracker-Backed Work Stores (GitHub Issues & Linear)](#optional-tracker-backed-work-stores-github-issues--linear)
- [Demo Project (`LedgerPulse`)](#demo-project-ledgerpulse)
- [Testing & Running Evals](#testing--running-evals)
- [Privacy, Local-First Guarantees & Tips](#privacy-local-first-guarantees--tips)
- [License](#license)

---

## What You Get

- **Structured Discovery & Brownfield Onboarding:**
  - **Greenfield:** A 4-round guided interview (`Get Started`) that establishes your Product Overview, Architecture Foundations, and initial Feature Requirements & Blueprints.
  - **Brownfield:** A 5-stage Reverse Engineering workflow (Cooperative or Autonomous) that surveys an existing codebase with `file:line` citations and confidence levels, and reconciles existing docs against actual code (`AGREES`, `CONFLICTS`, `UNDOCUMENTED`, `UNBUILT`).
- **Paired Requirements & C4 Architecture Blueprints:**
  - 6 structured Overview documents + 4-section Feature Requirement Documents (`FRD-*` with `REQ-*` and `AC-*`).
  - 1:1 paired C4 Container, Component, and Feature Blueprints (`BP-*`) featuring `component`/`model` blocks, Architecture Decision Records (`ADR-*`), and `code_links` mapping specs directly to source files and line ranges.
- **Work Orders & 3-Phase Execution Harness:**
  - Extract dependency-aware Work Orders (`WO-NNN`) from Blueprints, organize phased delivery plans (`phases.yaml`), and enforce Mission parent/child and `blocked_by` rules.
  - Execute each Work Order through a structured 3-phase harness (`checklist.md`, `context.md`, `implementation-plan.md`, `review-log.md`) gated by a 6-dimension code review before completion.
- **Feedback Inbox, Theme Grooming & Knowledge Base:**
  - Capture raw user/team feedback (`FB-NNN`), triage into recurring Themes (`THM-NNN`), and promote prioritized themes directly into Work Orders.
  - Store meeting transcripts, product research, release notes, topic guidelines, and enforceable Architecture Standards in `.factorium/knowledge-base/`.
- **Automated Drift Audits & Self-Hosted CI Drift Bot:**
  - Deterministic, \$0 checks (`factorium.py validate --check-code-links` and `diff-links`) plus an opt-in, provider-agnostic AI Drift Bot for GitHub Actions and local `pre-push` git hooks.
- **Parallel Read-Only Specialist Subagents:**
  - Delegate codebase analysis, 6-dimension code/spec reviews, and drift audits to read-only subagents while the parent orchestrator remains the single writer to `.factorium/` (with automatic sequential fallback on single-agent harnesses).

---

## Prerequisites & Installation

### Prerequisites
- **Python 3.9+** (standard library only — zero `pip install` or `npm install` needed for the CLI or evals).
- **Any AgentSkills-compatible AI coding harness:** Claude Code, OpenAI Codex, Cursor, Antigravity, Pi, OpenCode, Gemini CLI, or Kiro.

### Option 1: Quick Install via Skills CLI (Recommended)

Works across Claude Code, Codex, Cursor, Antigravity, Pi, and OpenCode:

```bash
# Preview all 10 skills before installing
npx skills add bhaskarmurthy/factorium-skills --list

# Install all 10 skills into the current project (recommended)
npx skills add bhaskarmurthy/factorium-skills --all

# Or install globally across all projects
npx skills add bhaskarmurthy/factorium-skills --all -g
```

> [!NOTE]
> Install all 10 skills together (`--all`) because the 9 module skills reference the shared CLI (`../factorium/scripts/factorium.py`) and subagent guide (`../factorium/references/subagent-delegation.md`) as siblings. `npx skills add` installs the 10 skills only (with automatic sequential fallback when subagents aren't registered).

### Option 2: Clone the Repo & Install Manually

```bash
git clone https://github.com/bhaskarmurthy/factorium-skills.git
cd factorium-skills
```

Copy the 10 skills into your harness's skills directory:

- **Global (multi-harness `.agents` convention):**
  ```bash
  mkdir -p ~/.agents/skills
  cp -R plugins/factorium/skills/* ~/.agents/skills/
  ```
- **Global (Claude Code):**
  ```bash
  mkdir -p ~/.claude/skills
  cp -R plugins/factorium/skills/* ~/.claude/skills/
  ```
- **Project-local (commit with a single repo):**
  ```bash
  mkdir -p /path/to/your-repo/.agents/skills
  cp -R plugins/factorium/skills/* /path/to/your-repo/.agents/skills/
  ```
- **Gemini CLI:** Point to `plugins/factorium/` (includes [`gemini-extension.json`](plugins/factorium/gemini-extension.json) and [`GEMINI.md`](plugins/factorium/GEMINI.md)).
- **Kiro:** Point to `plugins/factorium/` (includes [`POWER.md`](plugins/factorium/POWER.md)).

### Option 3: Plugin Marketplaces

Installing as a Plugin registers **both** the skills and the 5 read-only specialist subagents ([`plugins/factorium/agents/`](plugins/factorium/agents)):
- Claude Code: [`.claude-plugin/marketplace.json`](.claude-plugin/marketplace.json)
- OpenAI Codex / Agents: [`.agents/plugins/marketplace.json`](.agents/plugins/marketplace.json)
- Cursor: [`.cursor-plugin/marketplace.json`](.cursor-plugin/marketplace.json)

### Option 4: Pi Package & Extension (`pi install`)

This repository is also a zero-dependency **Pi Package** ([`package.json`](package.json)) bundling all skills plus [`plugins/factorium/extensions/factorium.ts`](plugins/factorium/extensions/factorium.ts):

```bash
# Install directly from GitHub
pi install git:github.com/bhaskarmurthy/factorium-skills

# Local development install (or try for one session with -e)
pi install /path/to/factorium-skills
pi -e /path/to/factorium-skills
```

The Pi extension automatically displays a `.factorium/` status badge on session start and adds native slash commands: `/factorium-init`, `/factorium-status`, `/factorium-validate`, `/factorium-doctor`, and `/factorium-diff`.

### Option 5: Google Antigravity

Load Factorium as a toggleable Antigravity plugin (skills + 5 specialist subagents via [`plugins/factorium/plugin.json`](plugins/factorium/plugin.json)) using either approach:

- **Global live-dev with UI toggle (zero copying):** Point `~/.gemini/config/plugins.json` at your local checkout:
  ```json
  {
    "entries": [
      { "path": "/path/to/factorium-skills/plugins" }
    ]
  }
  ```
- **Single-project / team-shareable:** Antigravity sandboxes workspace `.agents/plugins.json` to paths inside the project root, so add it as a git submodule (or copy `plugins/factorium` into `.agents/plugins/factorium/`):
  ```bash
  git submodule add https://github.com/bhaskarmurthy/factorium-skills.git .agents/vendor/factorium-skills
  ```
  Then add `.agents/plugins.json`:
  ```json
  {
    "entries": [
      { "path": ".agents/vendor/factorium-skills/plugins" }
    ]
  }
  ```

Or run `npx skills add bhaskarmurthy/factorium-skills --all` inside the project to install the skills only under `.agents/skills/`.

---

## First 5 Minutes (Try It Right Now)

### Path A: Explore the Bundled Demo (`LedgerPulse`)
1. Inspect and validate the [`demo-project/.factorium/`](demo-project/.factorium/) workspace from the terminal:
   ```bash
   python3 plugins/factorium/skills/factorium/scripts/factorium.py status --dir demo-project/.factorium
   python3 plugins/factorium/skills/factorium/scripts/factorium.py validate --dir demo-project/.factorium --check-code-links
   ```

### Path B: Initialize Factorium in Your Own Repository
1. Initialize `.factorium/` in your project root:
   ```bash
   python3 /path/to/factorium-skills/plugins/factorium/skills/factorium/scripts/factorium.py init --name "My App"
   ```
2. Open your AI coding assistant in that repo and start with a natural-language prompt (see below).

---

## How to Use It & Example Prompts

Once installed, the Factorium skills activate automatically when you talk about your product specs, architecture, work orders, code execution, feedback, or spec drift. You do **not** need to memorize special commands — just describe what you want to do.

### Starting a New Project (Greenfield)
- *"Let's get started with Factorium for a new B2B invoicing SaaS."*
- *"Resume my Factorium onboarding interview from where we paused."*

### Onboarding an Existing Codebase (Brownfield)
- *"Reverse-engineer this codebase into `.factorium/` in cooperative mode."*
- *"Survey `src/billing/` and `src/webhooks/` first and defer the rest of the repo for later."*

### Requirements & Architecture Blueprints
- *"Write an FRD and paired Feature Blueprint for recurring invoice schedules."*
- *"Run a review on our Requirements and Blueprints to catch missing acceptance criteria or broken cross-links."*
- *"Create an ADR documenting why we chose PostgreSQL advisory locks over Redis for webhook idempotency."*

### Work Orders & Feature Implementation
- *"Extract Work Orders from our `BP-FEAT-INVOICING` blueprint and plan Phase 2."*
- *"Execute `WO-003` using the 3-phase Factorium execution harness and run the 6-dimension review before marking it ready."*

### Feedback, Themes & Knowledge Base
- *"Add this customer bug report to the Feedback Inbox, triage it, and group related items into a Theme."*
- *"Turn `THM-001` into a Work Order."*
- *"Record these Architecture Standards in `.factorium/knowledge-base/standards/`."*

### Drift Audits & Sync
- *"Run a drift audit on my current branch against our Blueprints and Requirements (report-only)."*
- *"Set up the Factorium GitHub Actions drift bot and pre-push hook for this repository."*

---

## How It Works (The Software Factory Loop)

```text
  [1. Discover / Reverse Engineer]
        │  4-round Greenfield interview  OR  5-stage Brownfield survey
        ▼
  [2. Requirements ↔ Blueprints]
        │  FRD-* paired 1:1 with BP-FEAT-* + code_links + ADR-*
        ▼
  [3. Work Orders & Phase Planning]
        │  WO-NNN extracted from Blueprints + phases.yaml + blocked_by graph
        ▼
  [4. 3-Phase Execution & Review]
        │  checklist.md + context.md + implementation-plan.md + 6-dim review
        ▼
  [5. Drift Bot & Feedback Loop]
        │  diff-links / Drift Audit / FB-* → THM-* → new WO-NNN
        └──────────────────────────────────────────────────────────► (loop)
```

Key design principles under the hood:
- **Progressive Disclosure:** Every `SKILL.md` stays concise (`<= 180` lines) and loads detailed templates/references only when that workflow is active.
- **Resumable Checkpoints:** Long interviews and reverse-engineering runs persist progress in `.factorium/onboarding-state.md` and `.factorium/reverse-engineering-state.md`, so you can pause and resume across sessions without losing work.
- **Parallel Read-Only Subagents, Single-Writer Parent:** Subagents inspect code, review PRs, and audit drift in parallel, while the parent orchestrator remains the sole writer to `.factorium/` (preventing merge/state conflicts).

---

## Included Skills & Specialist Subagents

### 10 Modular Skills ([`plugins/factorium/skills/`](plugins/factorium/skills/))

| Skill | Purpose |
|---|---|
| [`factorium`](plugins/factorium/skills/factorium/SKILL.md) | Hub orchestrator: detects `.factorium/` state, runs the 4-round Get Started interview, manages `.factorium/rules/` overrides, and routes to module skills |
| [`factorium-requirements`](plugins/factorium/skills/factorium-requirements/SKILL.md) | 6 Product Overview docs, 4-section FRDs (`REQ-*`, `AC-*`), Split/Merge/Nest, Review rubric, 2-stage Jira migration |
| [`factorium-blueprints`](plugins/factorium/skills/factorium-blueprints/SKILL.md) | C4 Container, Component, and Feature Blueprints (`component`/`model` blocks, `#Component`/`` `Element` ``/`@Entity`, ADRs, `code_links`) |
| [`factorium-work-orders`](plugins/factorium/skills/factorium-work-orders/SKILL.md) | Extract Work Orders from Blueprints, Phase Planning, Review Current Phase, Duplication Check, Mission parent/child rules |
| [`factorium-execute`](plugins/factorium/skills/factorium-execute/SKILL.md) | 3-phase Work Order execution harness (`checklist.md`, `context.md`, `implementation-plan.md`, `review-log.md`) + 6-dimension review + Skill-Suggestion reflection |
| [`factorium-tests`](plugins/factorium/skills/factorium-tests/SKILL.md) | Executable Test Cases (`TC-*`), `test_links` to real test files, `AC-*` coverage validation, and `diff-links` impacted tests |
| [`factorium-feedback`](plugins/factorium/skills/factorium-feedback/SKILL.md) | Feedback Inbox (`FB-*`), 7-step Triage Feedback, Groom Themes (`THM-*`), Theme Writing templates, Theme → Work Order |
| [`factorium-knowledge-base`](plugins/factorium/skills/factorium-knowledge-base/SKILL.md) | Meeting Transcripts, Product Research, automated Release Notes (`draft-release-notes`), Topic Guidelines, Architecture Standards |
| [`factorium-reverse-engineer`](plugins/factorium/skills/factorium-reverse-engineer/SKILL.md) | Cooperative or Autonomous 5-stage reverse engineering from an existing codebase into `.factorium/` |
| [`factorium-drift`](plugins/factorium/skills/factorium-drift/SKILL.md) | Report-only Code Drift (`git diff` vs `code_links`), Req↔BP Sync, Cross-BP Reference Check, Architecture Standards Review |

### 5 Read-Only Specialist Subagents ([`plugins/factorium/agents/`](plugins/factorium/agents/))

| Agent | Role |
|---|---|
| [`factorium-product-manager`](plugins/factorium/agents/factorium-product-manager.md) | Product spec shaping (scope posture, non-goals, user journeys, MVP wedge) & pre-Blueprint FRD readiness review (`factorium-requirements`) |
| [`factorium-architect`](plugins/factorium/agents/factorium-architect.md) | Tech spec shaping (Option A vs. B, `#Component`/`model` boundaries, ADRs) & pre-Work-Order Blueprint review (`factorium-blueprints`) |
| [`factorium-codebase-analyst`](plugins/factorium/agents/factorium-codebase-analyst.md) | Scoped subsystem analysis with `file:line` citations & confidence (`factorium-reverse-engineer`, `factorium-execute`) |
| [`factorium-reviewer`](plugins/factorium/agents/factorium-reviewer.md) | Unbiased 6-dimension code review & Requirements/Blueprint spec audits (`factorium-execute`, `factorium-requirements`) |
| [`factorium-drift-auditor`](plugins/factorium/agents/factorium-drift-auditor.md) | Scoped Code Drift, Req↔BP Sync, Cross-BP Ref, and Architecture Standards checks (`factorium-drift`) |

---

## Repository & `.factorium/` Structure

### Repository Layout

```text
factorium-skills/
├── .agents/plugins/marketplace.json   # Codex / universal plugin marketplace manifest
├── .claude-plugin/marketplace.json    # Claude Code marketplace manifest
├── .cursor-plugin/marketplace.json    # Cursor marketplace manifest
├── plugins/factorium/                 # Core Factorium plugin bundle
│   ├── plugin.json                    # Antigravity native plugin manifest
│   ├── agents/                        # 5 read-only specialist subagent definitions
│   ├── extensions/factorium.ts        # Zero-dependency Pi extension (/factorium-* commands & status)
│   ├── skills/                        # 10 modular AgentSkills (SKILL.md + references/ + templates/ + scripts/)
│   ├── GEMINI.md & gemini-extension.json
│   └── POWER.md                       # Kiro power manifest
├── package.json                       # Pi Package manifest (pi-package)
├── demo-project/                      # Full LedgerPulse sample workspace (.factorium/ + src/ + tests/)
├── evals/                             # 4-layer eval suite (static budgets, routing, scenarios, cross-harness)
├── tests/                             # Zero-dependency unittest suite
└── LICENSE                            # MIT License
```

### Project `.factorium/` Workspace Layout

When initialized in your repository, Factorium creates:

```text
.factorium/
├── config.yaml                        # Project metadata, counters, statuses, labels, optional multi-repo map
├── requirements/
│   ├── overview/                      # 01-business-problem.md .. 06-technical-requirements.md
│   └── features/                      # Capability-grouped FRD-*.md files
├── blueprints/
│   ├── containers/                    # C4 Container Blueprints
│   ├── components/                    # C4 Component Blueprints + ADRs
│   └── features/                      # Feature Blueprints (paired 1:1 with FRDs + code_links)
├── work-orders/
│   ├── phases.yaml                    # Phased delivery roadmap
│   ├── WO-NNN-*.md                    # Work Order specs
│   └── execution/WO-NNN/              # checklist.md, context.md, implementation-plan.md, review-log.md
├── feedback/
│   ├── inbox/                         # FB-NNN-*.md raw feedback items
│   └── themes/                        # THM-NNN-*.md groomed themes
├── knowledge-base/                    # meeting-transcripts/, product-research/, release-notes/, standards/, topics/
├── tests/                             # TC-NNN-*.md test cases linked to AC-* & real test files
├── reviews/                           # Drift reports & reverse-engineering open questions
└── rules/                             # Optional team-specific overrides & custom-skills/
```

---

## Zero-Dependency CLI (`factorium.py`)

[`plugins/factorium/skills/factorium/scripts/factorium.py`](plugins/factorium/skills/factorium/scripts/factorium.py) runs on **Python 3.9+ standard library only**:

```bash
# Initialize .factorium/ in any repo
python3 plugins/factorium/skills/factorium/scripts/factorium.py init --name "My App"

# Inspect workspace status or list filtered records (including missions & tests)
python3 plugins/factorium/skills/factorium/scripts/factorium.py status
python3 plugins/factorium/skills/factorium/scripts/factorium.py list work-orders --status in_progress
python3 plugins/factorium/skills/factorium/scripts/factorium.py list missions
python3 plugins/factorium/skills/factorium/scripts/factorium.py list tests

# Allocate sequential IDs (WO, FB, THM, TC, REQ, ADR)
python3 plugins/factorium/skills/factorium/scripts/factorium.py next-id WO --bump

# Draft release notes from completed Work Orders
python3 plugins/factorium/skills/factorium/scripts/factorium.py draft-release-notes --version v0.2.0 --write

# Validate graph integrity (IDs, FRD<->BP pairs, WO refs, cycles, execution gates, code_links)
python3 plugins/factorium/skills/factorium/scripts/factorium.py validate
python3 plugins/factorium/skills/factorium/scripts/factorium.py validate --check-code-links
python3 plugins/factorium/skills/factorium/scripts/factorium.py doctor

# Initialize & update Work Order execution artifacts
python3 plugins/factorium/skills/factorium/scripts/factorium.py init-wo WO-001
python3 plugins/factorium/skills/factorium/scripts/factorium.py update-wo-context WO-001 --status in_progress

# Export requirements and blueprints as Markdown
python3 plugins/factorium/skills/factorium/scripts/factorium.py export all --out spec-export.md

# Map changed files to impacted Blueprints/FRDs & install CI/git hooks
python3 plugins/factorium/skills/factorium/scripts/factorium.py diff-links --json
python3 plugins/factorium/skills/factorium/scripts/factorium.py init-ci --target all
```

---

## Automated Drift Bot (CI & Git Hooks)

Install the GitHub Actions workflow and/or local `pre-push` hook in one command:

```bash
python3 plugins/factorium/skills/factorium/scripts/factorium.py init-ci --target all
git config core.hooksPath .factorium/hooks
```

- **`--target github`**: Installs `.github/workflows/factorium-drift.yml` (single repo / monorepo).
- **`--target github-multirepo`**: Installs `.github/workflows/factorium-drift-multirepo.yml` (service repo pointing to a control-plane specs repo).
- **`--target hook`**: Installs executable `.factorium/hooks/pre-push`.
- **`--target all`**: Installs `github` + `hook`.

### How CI Drift Checking Works
1. **`validate-and-map` (\$0 API cost):** Runs on every PR and `/driftbot` comment, validating `.factorium/` and mapping changed files via `diff-links`.
2. **`ai-drift-review` (Opt-in, Provider-Agnostic):** Powered by [`run-ci-drift.py`](plugins/factorium/skills/factorium-drift/scripts/run-ci-drift.py). Configure any one secret in your GitHub repository (if none is set, it exits `0` cleanly):

| Secret | Default Mode | Optional Variables (`vars.*`) |
|---|---|---|
| `FACTORIUM_LLM_API_KEY` | Any OpenAI-compatible API (OpenRouter, Groq, Ollama, etc.) | `FACTORIUM_LLM_BASE_URL`, `FACTORIUM_LLM_MODEL` |
| `OPENAI_API_KEY` | OpenAI API (or `codex` CLI if installed) | `FACTORIUM_AI_HARNESS=codex\|api`, `FACTORIUM_LLM_MODEL` |
| `ANTHROPIC_API_KEY` | Anthropic API (or `claude` CLI if installed) | `FACTORIUM_AI_HARNESS=claude\|api`, `FACTORIUM_LLM_MODEL` |
| `GEMINI_API_KEY` | Gemini API (or `gemini` CLI if installed) | `FACTORIUM_AI_HARNESS=gemini\|api`, `FACTORIUM_LLM_MODEL` |

See [`ci-automation.md`](plugins/factorium/skills/factorium-drift/references/ci-automation.md) for full details.

---

## Monorepo & Multi-Repo (Unified Control-Plane) Support

- **Monorepos (Default):** Place `.factorium/` at the monorepo root — `code_links` and `diff-links` resolve paths directly from the root.
- **Multi-Repo (Unified Control-Plane):** Store `.factorium/` in a dedicated control-plane repository and declare each service repo in `.factorium/config.yaml`:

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

- Override local checkout paths anytime via `FACTORIUM_REPO_<UPPER_SNAKE_ID>` (e.g., `FACTORIUM_REPO_BILLING_API=/abs/path/to/billing-api`).
- Tag Blueprint `code_links` with `repo: <id>` — uncloned repos emit a warning rather than failing `validate --check-code-links`, while unknown repo IDs fail validation.
- Run `diff-links --repo <id> --repo-path /path/to/repo` or install `init-ci --target github-multirepo` in each service repository.

---

## Optional Tracker-Backed Work Stores (GitHub Issues & Linear)

`provider: local` remains the zero-hosting default. When your team prefers tracking execution in GitHub Issues or Linear while keeping **requirements, blueprints, knowledge base, tests, and PR reviews in git**, configure `stores.work` in `.factorium/config.yaml`:

- **Initialize directly with a tracker:**
  ```bash
  python3 plugins/factorium/skills/factorium/scripts/factorium.py init --work-provider github --github-repo owner/name --apply-setup
  # or
  python3 plugins/factorium/skills/factorium/scripts/factorium.py init --work-provider linear --linear-team ENG --apply-setup
  ```
- **Or migrate an existing `.factorium/` workspace:**
  ```bash
  python3 plugins/factorium/skills/factorium/scripts/factorium.py migrate-work --to github --github-repo owner/name --dry-run
  python3 plugins/factorium/skills/factorium/scripts/factorium.py migrate-work --to linear --linear-team ENG --delete-local --yes
  ```
- Work Orders, phases, execution artifacts (checklist, context, plan, immutable review rounds), Feedback, and Themes live in the tracker as the single source of truth using tracker-native IDs (`#123`, `ENG-123`).
- `validate` checks both local docs and tracker state (use `--strict` in CI to fail if the tracker is unreachable).

---

## Demo Project (`LedgerPulse`)

Explore [`demo-project/.factorium/`](demo-project/.factorium/) (**LedgerPulse**, a sample invoicing and webhook application) to see every Factorium module populated, cross-linked, and validated:

```bash
python3 plugins/factorium/skills/factorium/scripts/factorium.py status --dir demo-project/.factorium
python3 plugins/factorium/skills/factorium/scripts/factorium.py validate --dir demo-project/.factorium --check-code-links
```

---

## Testing & Running Evals

### Unit Tests

```bash
python3 -m unittest discover -s tests -v
```

### 4-Layer Eval Suite

See [`evals/README.md`](evals/README.md) for static line-budget checks (`<= 180` lines per `SKILL.md`), 31 routing precision/recall cases, 10 isolated behavioral scenarios, and cross-harness runs:

```bash
# Offline deterministic CI check ($0 API cost)
python3 evals/run_evals.py --harness mock --suite all

# Live harness examples
python3 evals/run_evals.py --harness claude --suite all
python3 evals/run_evals.py --harness codex --suite scenarios
python3 evals/run_evals.py --harness pi --suite scenarios
```

---

## Privacy, Local-First Guarantees & Tips

### Privacy & Ownership
- **100% Local & Git-Tracked:** All requirements, blueprints, work orders, feedback, and reviews live as plain Markdown and YAML files inside `.factorium/` under your version control.
- **No Telemetry or External Hosting:** `factorium.py` never phones home or loads external assets. Network calls occur only if you explicitly configure an API secret for the opt-in CI Drift Bot.

### Practical Tips
- **Pause & Resume Anytime:** If a greenfield interview or brownfield reverse-engineering session runs long, ask your agent to pause; progress is saved in `onboarding-state.md` or `reverse-engineering-state.md`.
- **Customize Team Rules:** Drop team-specific conventions or custom skill overrides into `.factorium/rules/` without modifying the upstream plugin.
- **Validate Before Opening PRs:** Run `factorium.py validate --check-code-links` locally (or enable the `pre-push` hook) to catch broken FRD↔Blueprint pairs, Work Order cycles, or stale `code_links` early.

---

## License

Released under the [MIT License](LICENSE).
