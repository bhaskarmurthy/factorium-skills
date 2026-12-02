# CI & Git Hook Automation (Self-Hosted Drift Bot)

Bring automated Drift Bot & code-push checks into any repository with zero SaaS hosting.

## Install via CLI

```bash
# Install GitHub Actions workflow + .factorium/hooks/pre-push
python3 <path-to-factorium.py> init-ci --target all
```

- `--target github` → writes `.github/workflows/factorium-drift.yml`
- `--target github-multirepo` → writes `.github/workflows/factorium-drift-multirepo.yml` (for service repos pointing at a unified control-plane specs repo)
- `--target hook` → writes `.factorium/hooks/pre-push` (executable)
- `--target all` → installs both (`github` + `hook`)

To activate the local git hook:
```bash
git config core.hooksPath .factorium/hooks
```

## How the GitHub Action Works

1. **`validate-and-map` (Free, \$0 API cost):** Runs on every PR (`opened`, `synchronize`, `reopened`) and on `/driftbot` PR comments from `OWNER`/`MEMBER`/`COLLABORATOR` authors. Runs `factorium.py validate --check-code-links` and `factorium.py diff-links`, then posts a PR comment listing impacted Blueprints/FRDs and any uncovered changed source files.
2. **`ai-drift-review` (Opt-In, Provider- & Harness-Agnostic):** Uses [scripts/run-ci-drift.py](../scripts/run-ci-drift.py) with **zero `npm install` required** in direct API mode. If Factorium is installed globally (not committed in the repo), set `vars.FACTORIUM_SKILLS_REPO` (`owner/factorium-skills`) so CI can fetch `factorium.py` and `run-ci-drift.py`. Set any one of these repository secrets:

| Secret | Default Mode | Optional Repo Variables (`vars.*`) |
|---|---|---|
| `FACTORIUM_LLM_API_KEY` | Any OpenAI-compatible API (OpenRouter, Groq, Ollama, Bedrock proxy) | `FACTORIUM_LLM_BASE_URL`, `FACTORIUM_LLM_MODEL` |
| `OPENAI_API_KEY` | OpenAI API (or `codex` CLI if installed) | `FACTORIUM_AI_HARNESS=codex\|api`, `FACTORIUM_LLM_MODEL` |
| `ANTHROPIC_API_KEY` | Anthropic API (or `claude` CLI if installed) | `FACTORIUM_AI_HARNESS=claude\|api`, `FACTORIUM_LLM_MODEL` |
| `GEMINI_API_KEY` | Gemini API (or `gemini` CLI if installed) | `FACTORIUM_AI_HARNESS=gemini\|api`, `FACTORIUM_LLM_MODEL` |

If no secret is set, `ai-drift-review` exits `0` cleanly while `validate-and-map` still runs on every PR.

## Multi-Repo Control-Plane CI (`github-multirepo`)

When `.factorium/` lives in a dedicated control-plane specs repo and code lives in separate service repos:

1. Install the multi-repo workflow in each service repo (`init-ci --target github-multirepo --repo-root /path/to/service-repo`).
2. Configure two GitHub Actions repository variables in the service repo:
   - `vars.FACTORIUM_SPECS_REPO`: `org/control-plane-repo`
   - `vars.FACTORIUM_REPO_ID`: repository `id` matching `.factorium/config.yaml` (defaults to `${{ github.event.repository.name }}`)
3. If the control-plane repo is private, add `secrets.FACTORIUM_SPECS_TOKEN` with `contents: read` access to it.
4. Locally, run `factorium.py diff-links --repo <id> --repo-path /path/to/repo` or set `FACTORIUM_REPO_<UPPER_SNAKE_ID>` env vars to override `repositories[].path`.
