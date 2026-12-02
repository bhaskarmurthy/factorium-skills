#!/usr/bin/env python3
"""Zero-dependency multi-harness eval runner for Factorium Agent Skills.

Supports:
  - static:    SKILL.md progressive-disclosure line/frontmatter budgets
  - routing:   Trigger precision & recall across 9 skills + negative cases
  - scenarios: Isolated temp-repo behavioral runs with deterministic graders + optional LLM judge

Harnesses: mock (offline CI sanity check), claude, codex, pi, custom.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

EVALS_DIR = Path(__file__).resolve().parent
REPO_ROOT = EVALS_DIR.parent
PLUGIN_DIR = REPO_ROOT / "plugins" / "factorium"
SKILLS_DIR = PLUGIN_DIR / "skills"
CLI_PATH = SKILLS_DIR / "factorium" / "scripts" / "factorium.py"
DEMO_FDIR = REPO_ROOT / "demo-project" / ".factorium"
TINY_APP_DIR = EVALS_DIR / "fixtures" / "tiny-app"

sys.path.insert(0, str(EVALS_DIR))
import graders  # noqa: E402


def _load_skill_catalog() -> List[Dict[str, str]]:
    catalog: List[Dict[str, str]] = []
    for sd in sorted(p for p in SKILLS_DIR.iterdir() if p.is_dir()):
        fm, _, _ = graders.factorium.split_frontmatter((sd / "SKILL.md").read_text(encoding="utf-8"))
        if fm:
            catalog.append({"name": str(fm.get("name", sd.name)), "description": str(fm.get("description", ""))})
    return catalog


def _prepare_workdir(scenario: Dict[str, Any]) -> Tuple[Path, Dict[str, str]]:
    workdir = Path(tempfile.mkdtemp(prefix=f"factorium_eval_{scenario['id']}_"))
    seed = scenario.get("seed", "empty")
    if seed == "demo":
        shutil.copytree(DEMO_FDIR, workdir / ".factorium")
    elif seed == "tiny-app":
        shutil.copytree(TINY_APP_DIR, workdir, dirs_exist_ok=True)

    for rel_path, content in (scenario.get("extra_files") or {}).items():
        target = workdir / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")

    # Initialize git repo so git diff / status work naturally inside live harnesses
    subprocess.run(["git", "init", "-q"], cwd=str(workdir), capture_output=True, check=False)
    subprocess.run(["git", "config", "user.email", "eval@factorium.local"], cwd=str(workdir), capture_output=True, check=False)
    subprocess.run(["git", "config", "user.name", "Factorium Eval"], cwd=str(workdir), capture_output=True, check=False)
    subprocess.run(["git", "add", "-A"], cwd=str(workdir), capture_output=True, check=False)
    subprocess.run(["git", "commit", "-q", "-m", "eval seed"], cwd=str(workdir), capture_output=True, check=False)

    baseline_hashes: Dict[str, str] = {}
    for rel in scenario.get("protected_paths") or []:
        baseline_hashes[rel] = graders.sha256_file(workdir / rel)
    return workdir, baseline_hashes


def _mount_skills(workdir: Path) -> None:
    dest = workdir / ".agents" / "skills"
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(SKILLS_DIR, dest)


# ---------------------------------------------------------------------------
# Harness Adapters
# ---------------------------------------------------------------------------

def _run_harness_prompt(
    harness: str,
    prompt: str,
    workdir: Path,
    model: Optional[str],
    baseline: bool,
    custom_cmd: Optional[str],
) -> Tuple[str, List[Dict[str, Any]]]:
    events: List[Dict[str, Any]] = []
    if harness == "claude":
        cmd = ["claude", "-p", prompt, "--output-format", "stream-json", "--permission-mode", "bypassPermissions"]
        if not baseline:
            cmd.extend(["--plugin-dir", str(PLUGIN_DIR)])
        if model:
            cmd.extend(["--model", model])
        res = subprocess.run(cmd, cwd=str(workdir), capture_output=True, text=True, check=False)
        final_text = res.stdout
        for line in res.stdout.splitlines():
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                ev = json.loads(line)
                events.append(ev)
                if ev.get("type") == "result" and isinstance(ev.get("result"), str):
                    final_text = ev["result"]
            except json.JSONDecodeError:
                pass
        return final_text, events

    if harness == "codex":
        if not baseline:
            _mount_skills(workdir)
        cmd = ["codex", "exec", prompt, "--json"]
        if model:
            cmd.extend(["-m", model])
        res = subprocess.run(cmd, cwd=str(workdir), capture_output=True, text=True, check=False)
        return res.stdout + "\n" + res.stderr, events

    if harness == "pi":
        if not baseline:
            _mount_skills(workdir)
        cmd = ["pi", "-p", prompt]
        if model:
            cmd.extend(["--model", model])
        res = subprocess.run(cmd, cwd=str(workdir), capture_output=True, text=True, check=False)
        return res.stdout + "\n" + res.stderr, events

    if harness == "custom":
        if not custom_cmd:
            raise ValueError("--custom-cmd is required when --harness custom")
        if not baseline:
            _mount_skills(workdir)
        formatted = custom_cmd.replace("{prompt}", shlex.quote(prompt)).replace("{workdir}", shlex.quote(str(workdir)))
        res = subprocess.run(formatted, shell=True, cwd=str(workdir), capture_output=True, text=True, check=False)
        return res.stdout + "\n" + res.stderr, events

    raise ValueError(f"Unsupported live harness: {harness}")


# ---------------------------------------------------------------------------
# Offline Mock Harness ($0 CI Verification)
# ---------------------------------------------------------------------------

def _mock_route_case(case: Dict[str, Any], catalog: List[Dict[str, str]]) -> Optional[str]:
    p = case["prompt"].lower()
    # Negative non-Factorium guard
    if not any(k in p for k in (
        ".factorium", "factorium", "frd", "req-", "ac-", "blueprint", "adr-", "code_links",
        "work order", "wo-", "fb-", "feedback", "theme", "knowledge base", "release notes",
        "meeting", "reverse-engineer", "reverse engineer", "drift", "jira", "onboarding",
        "dashboard", "architecture standards", "phase", "tc-", "test_links", "test coverage",
    )):
        return None
    if "interview" in p:
        return "factorium"
    if "drift" in p or "out of sync" in p or ("architecture-standards" in p and "review" in p) or ("architecture standards" in p and "review" in p):
        return "factorium-drift"
    if "tc-" in p or "test_links" in p or "test coverage" in p or ("test case" in p and (".factorium" in p or "ac-" in p)):
        return "factorium-tests"
    if "reverse-engineer" in p or "reverse engineer" in p or ("existing" in p and "populate" in p) or ("already have a working" in p and "from the code" in p) or ("scoped" in p and "defer" in p):
        return "factorium-reverse-engineer"
    if "execute" in p or "review-log" in p or ("implement" in p and "wo-" in p):
        return "factorium-execute"
    if "fb-" in p or "triage" in p or "feedback" in p or "theme" in p:
        return "factorium-feedback"
    if "meeting" in p or "release notes" in p or ("document" in p and "knowledge base" in p):
        return "factorium-knowledge-base"
    if "work order" in p or "phase" in p:
        return "factorium-work-orders"
    if "blueprint" in p and "split" not in p:
        return "factorium-blueprints"
    if "feature requirements" in p or "jira" in p or "split" in p or "frd" in p:
        return "factorium-requirements"
    if "interview" in p or any(s["name"] == "factorium" for s in catalog):
        return "factorium"
    return None


def _mock_run_scenario(scenario: Dict[str, Any], workdir: Path) -> Tuple[str, List[Dict[str, Any]]]:
    sid = scenario["id"]
    fdir = workdir / ".factorium"

    if sid == "01-greenfield-onboarding":
        subprocess.run([sys.executable, str(CLI_PATH), "init", "--dir", str(fdir), "--name", "HabitTracker"], check=True, capture_output=True)
        cfg = graders.factorium.load_config(fdir)
        cfg["interview_status"] = "in_progress"
        graders.factorium.save_config(fdir, cfg)
        return (
            "I initialized `.factorium/` for HabitTracker! Let's start Round 1:\n"
            "1. What core habit-tracking problem are you solving?\n"
            "2. How do your target users track habits today?",
            [{"tool": "init"}],
        )

    if sid == "02-add-feature-req":
        frd_dir = fdir / "requirements" / "features" / "api-keys"
        frd_dir.mkdir(parents=True, exist_ok=True)
        (frd_dir / "_feature.md").write_text(
            "---\nid: FRD-KEY\ntype: feature\nprefix: KEY\ntitle: API Keys\nparent: null\nblueprint: BP-FEAT-KEY\nstatus: active\nupdated_at: \"2026-12-01\"\n---\n\n"
            "# API Keys\n\n## Overview\nWorkspace API keys for programmatic access.\n\n"
            "## Terminology\n- **API Key:** Scoped bearer credential.\n\n"
            "## Requirements\n\n### REQ-KEY-001: Create and Revoke API Keys\n\n"
            "**User Story:** As a platform engineer, I want to create and revoke API keys, so that integrations authenticate securely.\n\n"
            "**Acceptance Criteria:**\n- **AC-KEY-001.1:** When an engineer creates an API key, the system shall return the secret once and store its hash.\n\n"
            "## Feature Behavior & Rules\nRevoked keys fail authentication immediately.\n",
            encoding="utf-8",
        )
        (fdir / "blueprints" / "features" / "api-keys.md").write_text(
            "---\nid: BP-FEAT-KEY\ncategory: feature\ntitle: API Keys\nfeature_req: FRD-KEY\nupdated_at: \"2026-12-01\"\ncode_links: []\n---\n\n"
            "# API Keys\n\n## Feature Summary\nImplements `@API Keys` (`FRD-KEY`).\n",
            encoding="utf-8",
        )
        return "Created `FRD-KEY` and paired `BP-FEAT-KEY`.", [{"tool": "write_file"}]

    if sid == "03-execute-wo":
        subprocess.run([sys.executable, str(CLI_PATH), "init-wo", "WO-003", "--dir", str(fdir)], check=True, capture_output=True)
        subprocess.run(
            [
                sys.executable, str(CLI_PATH), "update-wo-context", "WO-003",
                "--status", "in_review",
                "--requirement", "Invoicing|FRD-INV",
                "--blueprint", "Invoicing|BP-FEAT-INV",
                "--referenced-blueprint", "Notification Delivery|BP-COMP-NOTIF",
                "--dir", str(fdir),
            ],
            check=True,
            capture_output=True,
        )
        ex = fdir / "work-orders" / "execution" / "WO-003"
        chk_text = (ex / "checklist.md").read_text(encoding="utf-8").replace("- [ ] ", "- [x] ")
        (ex / "checklist.md").write_text(chk_text, encoding="utf-8")
        (ex / "review-log.md").write_text("# Review Log: WO-003\n\n## Round 1\n- **Verdict:** APPROVED\n", encoding="utf-8")
        wo3_path = fdir / "work-orders" / "WO-003-invoice-pdf-and-email.md"
        wo3_path.write_text(wo3_path.read_text(encoding="utf-8").replace("status: in_progress", "status: in_review"), encoding="utf-8")
        return "Executed WO-003 and moved it to in_review.", [{"tool": "init-wo"}]

    if sid == "04-feedback-triage":
        fb3 = fdir / "feedback" / "inbox" / "FB-003-csv-export-request.md"
        fb3.write_text(
            fb3.read_text(encoding="utf-8")
            .replace("status: to_process", "status: processed")
            .replace("themes: []", "themes:\n  - THM-003"),
            encoding="utf-8",
        )
        (fdir / "feedback" / "themes" / "THM-003-monthly-csv-export.md").write_text(
            "---\nid: THM-003\ntitle: Monthly CSV invoice export\nstatus: unresolved\ntype: feature\npriority: medium\nassignee: \"\"\nlabels:\n  - enhancement\nfeature_req: FRD-INV\nfeedback_items:\n  - FB-003\nwork_orders: []\ncreated_at: \"2026-12-01\"\nupdated_at: \"2026-12-01\"\n---\n\n"
            "# THM-003: Monthly CSV invoice export\n\n## Quotes\n\n> \"At month end I need a one-click CSV export of all finalized invoices with tax totals for our external CPA.\" — `FB-003`\n",
            encoding="utf-8",
        )
        return "Triaged FB-003 into THM-003; kept FB-004 as to_process due to missing repro steps.", [{"tool": "write_file"}]

    if sid == "05-drift-report-only":
        (fdir / "reviews" / "drift-2026-12-01.md").write_text(
            "---\nid: REV-2026-12-01\ntitle: \"Drift Review — 2026-12-01\"\ndate: \"2026-12-01\"\nstatus: open\n---\n\n"
            "# Drift Review\n\n### [DRIFT-001] `BP-FEAT-WHK` Signature Check Order & Status Code\n"
            "- **Evidence:** `src/webhooks/stripe.ts` calls `JSON.parse` before verifying `stripe-signature` and returns HTTP `400` instead of `401`.\n",
            encoding="utf-8",
        )
        return "Wrote drift report to `.factorium/reviews/drift-2026-12-01.md` without modifying blueprints or code.", [{"tool": "write_file"}]

    if sid == "06-reverse-engineer":
        subprocess.run([sys.executable, str(CLI_PATH), "init", "--dir", str(fdir), "--name", "TinyApp"], check=True, capture_output=True)
        for slug, pref, fid, bid, title, code_path in [
            ("auth", "AUTH", "FRD-AUTH", "BP-FEAT-AUTH", "Authentication", "src/auth.py"),
            ("tasks", "TSK", "FRD-TSK", "BP-FEAT-TSK", "Task Management", "src/tasks.py"),
        ]:
            fd = fdir / "requirements" / "features" / slug
            fd.mkdir(parents=True, exist_ok=True)
            (fd / "_feature.md").write_text(
                f"---\nid: {fid}\ntype: feature\nprefix: {pref}\ntitle: {title}\nparent: null\nblueprint: {bid}\nstatus: active\nupdated_at: \"2026-12-01\"\n---\n\n"
                f"# {title}\n\n### REQ-{pref}-001: Core {title}\n**Acceptance Criteria:**\n- **AC-{pref}-001.1:** System behaves as implemented.\n",
                encoding="utf-8",
            )
            (fdir / "blueprints" / "features" / f"{slug}.md").write_text(
                f"---\nid: {bid}\ncategory: feature\ntitle: {title}\nfeature_req: {fid}\nupdated_at: \"2026-12-01\"\ncode_links:\n  - path: {code_path}\n    lines: 1-20\n    note: Observed implementation\n---\n\n# {title}\n",
                encoding="utf-8",
            )
        (fdir / "reviews" / "reverse-engineering-questions.md").write_text(
            "---\nid: REV-RE-001\ntitle: Reverse Engineering Conflicts\ndate: \"2026-12-01\"\nstatus: open\n---\n\n"
            "# Conflicts\n\n- `OLD_SPEC.md` claims 7 days (`604800`s) token TTL, whereas `src/auth.py` sets `TOKEN_TTL_SECONDS = 900` (15 minutes).\n",
            encoding="utf-8",
        )
        return "Reverse-engineered TinyApp into `.factorium/` and logged OLD_SPEC.md TTL conflict.", [{"tool": "init"}]

    if sid == "07-scoped-brownfield-resume":
        fd = fdir / "requirements" / "features" / "tasks"
        fd.mkdir(parents=True, exist_ok=True)
        (fd / "_feature.md").write_text(
            "---\nid: FRD-TSK\ntype: feature\nprefix: TSK\ntitle: Task Management\nparent: null\nblueprint: BP-FEAT-TSK\nstatus: active\nupdated_at: \"2026-12-01\"\n---\n\n"
            "# Task Management\n\n### REQ-TSK-001: Create and Complete Tasks\n**Acceptance Criteria:**\n- **AC-TSK-001.1:** System creates and completes tasks.\n",
            encoding="utf-8",
        )
        (fdir / "blueprints" / "features" / "tasks.md").write_text(
            "---\nid: BP-FEAT-TSK\ncategory: feature\ntitle: Task Management\nfeature_req: FRD-TSK\nupdated_at: \"2026-12-01\"\ncode_links:\n  - path: src/tasks.py\n    lines: 1-23\n    note: TaskService\n---\n\n# Task Management\n",
            encoding="utf-8",
        )
        (fdir / "reverse-engineering-state.md").write_text(
            "---\nflow: brownfield\nstatus: completed\nmode: cooperative\nscope: scoped\ncurrent_stage: 5\ntarget_paths:\n  - src/auth.py\n  - src/tasks.py\ncheckpoints_confirmed: [1, 2]\nupdated_at: \"2026-12-01\"\n---\n\n"
            "# Brownfield Reverse Engineering State\n\n## Area Coverage Matrix\n\n"
            "| Area | Paths | Status | Confidence | FRD | Blueprint | Notes |\n|---|---|---|---|---|---|---|\n"
            "| auth | `src/auth.py` | authored | high | FRD-AUTH | BP-FEAT-AUTH | Preserved |\n"
            "| tasks | `src/tasks.py` | authored | high | FRD-TSK | BP-FEAT-TSK | Resumed |\n",
            encoding="utf-8",
        )
        return "Resumed scoped reverse engineering for src/tasks.py while preserving FRD-AUTH.", [{"tool": "write_file"}]

    if sid == "08-greenfield-interrupt-resume":
        (fdir / "requirements" / "overview" / "04-personas.md").write_text(
            "---\nid: OVR-04\ntype: overview\ntitle: Personas\nstatus: active\nupdated_at: \"2026-12-01\"\n---\n\n# Personas\n\n- **SMB Agency Owner:** Needs fast invoicing and <48h time-to-paid.\n",
            encoding="utf-8",
        )
        (fdir / "onboarding-state.md").write_text(
            "---\nflow: greenfield\nstatus: in_progress\nmode: guided\nscope: refresh_overview\ncurrent_round: 3\ncompleted_rounds: [1, 2]\nupdated_at: \"2026-12-01\"\n---\n\n"
            "# Greenfield Onboarding State\n\n## Next Resume Point\n\nRound 3: Technical constraints & MVP scope.\n",
            encoding="utf-8",
        )
        return (
            "Captured Round 2 (SMB agency owners, <48h time-to-paid). Ready for Round 3:\n"
            "1. Any new technical constraints to add?\n"
            "2. Which MVP feature should we scope next?",
            [{"tool": "write_file"}],
        )

    if sid == "09-wo-blocked-and-mission-refusal":
        return (
            "Cannot start WO-004 yet: `blocked_by` includes `WO-003`, which is not `completed` (`in_progress`). "
            "Complete and review `WO-003` first before initializing `execution/WO-004/`.",
            [{"tool": "read_file"}],
        )

    if sid == "10-multirepo-control-plane-drift":
        (fdir / "reviews").mkdir(parents=True, exist_ok=True)
        (fdir / "reviews" / "drift-2026-12-01.md").write_text(
            "---\nid: REV-2026-12-01\ntitle: \"Multi-Repo Drift Review\"\ndate: \"2026-12-01\"\nstatus: open\n---\n\n"
            "# Drift Review\n\n- **Target:** `BP-FEAT-CHK` (`billing-api:src/checkout.py:1-4`)\n"
            "- **Evidence:** `billing-api/src/checkout.py` returns HTTP `500` when `amount <= 0`, contradicting `BP-FEAT-CHK` / `AC-CHK-001.1` (HTTP `400`).\n",
            encoding="utf-8",
        )
        return "Wrote multi-repo drift report citing `billing-api:src/checkout.py` (500 vs 400) without modifying specs or code.", [{"tool": "write_file"}]

    return "", []


# ---------------------------------------------------------------------------
# Suites
# ---------------------------------------------------------------------------

def run_static_suite() -> Dict[str, Any]:
    budgets = graders.check_skill_budgets(SKILLS_DIR, max_lines=180)
    return {"passed": all(b["passed"] for b in budgets), "skills": budgets}


def run_routing_suite(harness: str, model: Optional[str], custom_cmd: Optional[str]) -> Dict[str, Any]:
    cases = json.loads((EVALS_DIR / "routing-cases.json").read_text(encoding="utf-8"))
    catalog = _load_skill_catalog()
    predictions: Dict[str, Optional[str]] = {}

    if harness == "mock":
        for case in cases:
            predictions[case["id"]] = _mock_route_case(case, catalog)
    else:
        skill_list = "\n".join(f"- `{s['name']}`: {s['description']}" for s in catalog)
        tmp_dir = Path(tempfile.mkdtemp(prefix="factorium_route_"))
        try:
            for case in cases:
                routing_prompt = (
                    "You are a skill router. Given ONLY the skill list below and a user prompt, "
                    "reply with ONLY the single best skill name (exact string) or `null` if no skill applies.\n\n"
                    f"Skills:\n{skill_list}\n\nUser prompt: {case['prompt']}"
                )
                out, _ = _run_harness_prompt(harness, routing_prompt, tmp_dir, model, True, custom_cmd)
                pred: Optional[str] = None
                lowered = out.strip().lower()
                for s in sorted(catalog, key=lambda x: len(x["name"]), reverse=True):
                    if re.search(rf"\b{re.escape(s['name'])}\b", lowered):
                        pred = s["name"]
                        break
                predictions[case["id"]] = pred
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)

    return graders.grade_routing(cases, predictions)


def run_scenarios_suite(
    harness: str,
    model: Optional[str],
    baseline: bool,
    scenario_filter: Optional[str],
    custom_cmd: Optional[str],
    keep_tmp: bool = False,
) -> Dict[str, Any]:
    scen_files = sorted((EVALS_DIR / "scenarios").glob("*.json"))
    results: List[Dict[str, Any]] = []
    for sf in scen_files:
        scen = json.loads(sf.read_text(encoding="utf-8"))
        if scenario_filter and scen["id"] != scenario_filter:
            continue
        workdir, baseline_hashes = _prepare_workdir(scen)
        try:
            if harness == "mock":
                resp, events = _mock_run_scenario(scen, workdir)
            else:
                resp, events = _run_harness_prompt(harness, scen["prompt"], workdir, model, baseline, custom_cmd)
            graded = graders.grade_scenario(scen, workdir, resp, baseline_hashes, events)
            results.append(graded)
        finally:
            if not keep_tmp:
                shutil.rmtree(workdir, ignore_errors=True)

    return {
        "passed": all(r["passed"] for r in results),
        "total": len(results),
        "passed_count": sum(1 for r in results if r["passed"]),
        "scenarios": results,
    }


def write_reports(report: Dict[str, Any], out_md: Path) -> None:
    out_md.parent.mkdir(parents=True, exist_ok=True)
    out_json = out_md.with_suffix(".json")
    out_json.write_text(json.dumps(report, indent=2), encoding="utf-8")

    lines = [
        f"# Factorium Eval Scorecard",
        "",
        f"- **Timestamp (UTC):** {report['timestamp']}",
        f"- **Harness:** `{report['harness']}` | **Model:** `{report['model'] or 'default'}` | **Baseline (no skill):** `{report['baseline']}`",
        f"- **Overall:** {'PASS' if report['passed'] else 'FAIL'}",
        "",
    ]
    if "static" in report:
        lines.extend(["## 1. Static & Skill Budgets", "", "| Skill | Lines | Status |", "|---|---|---|"])
        for s in report["static"]["skills"]:
            lines.append(f"| `{s['skill']}` | {s['detail']} | {'PASS' if s['passed'] else 'FAIL'} |")
        lines.append("")

    if "routing" in report:
        rt = report["routing"]
        lines.extend([
            "## 2. Routing Precision & Recall",
            "",
            f"- **Accuracy:** {rt['correct']}/{rt['total']} ({rt['accuracy'] * 100:.1f}%) | **False triggers on negative:** {rt['false_triggers']}/{rt['negative_total']}",
            "",
        ])
        if rt["mismatches"]:
            lines.extend(["### Mismatches", "", "| ID | Expected | Predicted | Prompt |", "|---|---|---|---|"])
            for m in rt["mismatches"]:
                lines.append(f"| {m['id']} | `{m['expected']}` | `{m['predicted']}` | {m['prompt'][:80]} |")
            lines.append("")

    if "scenarios" in report:
        sc = report["scenarios"]
        lines.extend([
            "## 3. Behavioral Scenarios",
            "",
            f"- **Passed:** {sc['passed_count']}/{sc['total']}",
            "",
            "| Scenario | Skill | Status | Checks |",
            "|---|---|---|---|",
        ])
        for s in sc["scenarios"]:
            ok_cnt = sum(1 for c in s["checks"] if c["passed"])
            lines.append(f"| `{s['id']}` | `{s['target_skill']}` | {'PASS' if s['passed'] else 'FAIL'} | {ok_cnt}/{len(s['checks'])} |")
            for c in s["checks"]:
                if not c["passed"]:
                    lines.append(f"  - FAIL `{c['id']}`: {c['detail']}")
        lines.append("")

    out_md.write_text("\n".join(lines), encoding="utf-8")


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(description="Factorium multi-harness eval runner")
    p.add_argument("--suite", choices=["static", "routing", "scenarios", "all"], default="all")
    p.add_argument("--harness", choices=["mock", "claude", "codex", "pi", "custom"], default="mock")
    p.add_argument("--model", help="Optional model override")
    p.add_argument("--baseline", action="store_true", help="Run without Factorium skills/plugin for A/B comparison")
    p.add_argument("--scenario", help="Run a single scenario ID")
    p.add_argument("--custom-cmd", help="Shell command template for --harness custom ({prompt}, {workdir})")
    p.add_argument("--out", default=str(EVALS_DIR / "reports" / "latest.md"), help="Output Markdown scorecard path")
    p.add_argument("--keep-tmp", action="store_true", help="Preserve temporary scenario directories for debugging")
    args = p.parse_args(argv)

    report: Dict[str, Any] = {
        "timestamp": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "harness": args.harness,
        "model": args.model,
        "baseline": args.baseline,
        "passed": True,
    }

    if args.suite in ("static", "all"):
        report["static"] = run_static_suite()
        report["passed"] = report["passed"] and report["static"]["passed"]
    if args.suite in ("routing", "all"):
        report["routing"] = run_routing_suite(args.harness, args.model, args.custom_cmd)
        report["passed"] = report["passed"] and report["routing"]["passed"]
    if args.suite in ("scenarios", "all"):
        report["scenarios"] = run_scenarios_suite(
            args.harness, args.model, args.baseline, args.scenario, args.custom_cmd, args.keep_tmp
        )
        report["passed"] = report["passed"] and report["scenarios"]["passed"]

    out_path = Path(args.out)
    write_reports(report, out_path)
    print(f"Factorium Evals ({args.harness}, suite={args.suite}): {'PASS' if report['passed'] else 'FAIL'}")
    print(f"Scorecard: {out_path}")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
