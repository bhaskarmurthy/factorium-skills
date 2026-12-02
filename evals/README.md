# Factorium Eval Suite

Zero-dependency evaluation harness for developing and regression-testing the `factorium` skill pack across harnesses and model tiers.

## Suites

1. **`static`** — Verifies all 10 `SKILL.md` files stay within progressive-disclosure line budgets (`<= 180` lines) and have valid frontmatter.
2. **`routing`** — Tests 34 labeled prompts ([routing-cases.json](routing-cases.json)) covering all 10 skills, boundary pairs, and negative cases (`null`) for precision/recall.
3. **`scenarios`** — Runs 10 blind behavioral scenarios ([scenarios/](scenarios/)) in isolated temp git repos and grades them deterministically with [graders.py](graders.py) + `factorium.py validate`.

## Quick Commands

```bash
# 1. Offline CI sanity check ($0 API cost)
python3 evals/run_evals.py --harness mock --suite all

# 2. Live Claude Code eval (plugin loaded)
python3 evals/run_evals.py --harness claude --suite all

# 3. A/B Baseline comparison (no Factorium skills)
python3 evals/run_evals.py --harness claude --suite scenarios --baseline --out evals/reports/baseline.md

# 4. Cross-tier Clarity Floor (e.g. test cheaper/faster model)
python3 evals/run_evals.py --harness claude --model sonnet --suite scenarios --out evals/reports/sonnet.md

# 5. Codex or Pi
python3 evals/run_evals.py --harness codex --suite scenarios
python3 evals/run_evals.py --harness pi --suite scenarios
```

Reports are written to `evals/reports/latest.md` and `evals/reports/latest.json` (gitignored).
