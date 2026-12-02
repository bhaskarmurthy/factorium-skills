#!/usr/bin/env sh
set -eu

# Factorium pre-push hook:
# 1. Blocks push if .factorium/ fails graph or code_links validation.
# 2. Prints impacted Blueprints & Requirements for changed files.

if [ ! -d ".factorium" ]; then
  exit 0
fi

CLI=""
for cand in \
  "plugins/factorium/skills/factorium/scripts/factorium.py" \
  ".agents/skills/factorium/scripts/factorium.py" \
  ".claude/skills/factorium/scripts/factorium.py" \
  "${HOME}/.agents/skills/factorium/scripts/factorium.py" \
  "${HOME}/.claude/skills/factorium/scripts/factorium.py"; do
  if [ -f "$cand" ]; then
    CLI="$cand"
    break
  fi
done

if [ -z "$CLI" ]; then
  echo "Factorium pre-push: factorium.py not found, skipping check." >&2
  exit 0
fi

python3 "$CLI" validate --dir .factorium --check-code-links
python3 "$CLI" diff-links --dir .factorium || true
