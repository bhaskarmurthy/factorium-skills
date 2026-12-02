"""Deterministic graders for Factorium skill budgets, routing, and scenarios.

Python 3.9+ standard library only. Reuses `factorium.py` for workspace parsing
and validation so evals always test against the canonical schema.
"""

from __future__ import annotations

import hashlib
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

REPO_ROOT = Path(__file__).resolve().parent.parent
CLI_DIR = REPO_ROOT / "plugins" / "factorium" / "skills" / "factorium" / "scripts"
if str(CLI_DIR) not in sys.path:
    sys.path.insert(0, str(CLI_DIR))

import factorium  # noqa: E402


def sha256_file(path: Path) -> str:
    if not path.is_file():
        return ""
    return hashlib.sha256(path.read_bytes()).hexdigest()


# ---------------------------------------------------------------------------
# Layer 1: SKILL.md Progressive-Disclosure Budget Checks
# ---------------------------------------------------------------------------

def check_skill_budgets(skills_dir: Path, max_lines: int = 180) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    for sd in sorted(p for p in skills_dir.iterdir() if p.is_dir()):
        skill_md = sd / "SKILL.md"
        if not skill_md.is_file():
            results.append({"skill": sd.name, "passed": False, "lines": 0, "detail": "Missing SKILL.md"})
            continue
        text = skill_md.read_text(encoding="utf-8")
        lines = len(text.splitlines())
        fm, _, err = factorium.split_frontmatter(text)
        desc = fm.get("description") if fm else None
        ok = (
            err is None
            and fm is not None
            and fm.get("name") == sd.name
            and isinstance(desc, str)
            and len(desc.strip()) >= 20
            and lines <= max_lines
        )
        detail = f"{lines}/{max_lines} lines"
        if err:
            detail += f" (frontmatter error: {err})"
        elif not isinstance(desc, str) or len(desc.strip()) < 20:
            detail += " (missing or truncated description)"
        elif lines > max_lines:
            detail += " (exceeds line budget)"
        results.append({"skill": sd.name, "passed": ok, "lines": lines, "detail": detail})
    return results


# ---------------------------------------------------------------------------
# Layer 2: Routing / Trigger Precision & Recall Grader
# ---------------------------------------------------------------------------

def grade_routing(cases: List[Dict[str, Any]], predictions: Dict[str, Optional[str]]) -> Dict[str, Any]:
    total = len(cases)
    correct = 0
    mismatches: List[Dict[str, Any]] = []
    skills = sorted({c["expected_skill"] for c in cases if c["expected_skill"]})
    tp = {s: 0 for s in skills}
    fp = {s: 0 for s in skills}
    fn = {s: 0 for s in skills}
    false_triggers = 0
    negative_total = 0

    for case in cases:
        cid = case["id"]
        exp = case["expected_skill"]
        pred = predictions.get(cid)
        if exp is None:
            negative_total += 1
            if pred is not None:
                false_triggers += 1
        if pred == exp:
            correct += 1
            if exp in tp:
                tp[exp] += 1
        else:
            if exp in fn:
                fn[exp] += 1
            if pred in fp:
                fp[pred] += 1
            mismatches.append({
                "id": cid,
                "category": case.get("category", ""),
                "expected": exp,
                "predicted": pred,
                "prompt": case["prompt"],
            })

    per_skill: Dict[str, Dict[str, Any]] = {}
    for s in skills:
        p = tp[s] / (tp[s] + fp[s]) if (tp[s] + fp[s]) else 0.0
        r = tp[s] / (tp[s] + fn[s]) if (tp[s] + fn[s]) else 0.0
        per_skill[s] = {"tp": tp[s], "fp": fp[s], "fn": fn[s], "precision": round(p, 3), "recall": round(r, 3)}

    return {
        "total": total,
        "correct": correct,
        "accuracy": round(correct / total, 4) if total else 0.0,
        "negative_total": negative_total,
        "false_triggers": false_triggers,
        "per_skill": per_skill,
        "mismatches": mismatches,
        "passed": correct == total,
    }


# ---------------------------------------------------------------------------
# Layer 3: Deterministic Scenario Graders
# ---------------------------------------------------------------------------

def _check_result(cid: str, passed: bool, detail: str) -> Dict[str, Any]:
    return {"id": cid, "passed": bool(passed), "detail": detail}


def grade_scenario(
    scenario: Dict[str, Any],
    workdir: Path,
    response_text: str,
    baseline_hashes: Dict[str, str],
    transcript_events: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    fdir = workdir / ".factorium"
    checks: List[Dict[str, Any]] = []
    check_ids = scenario.get("deterministic_checks") or []

    for cid in check_ids:
        if cid == "config_exists":
            ok = (fdir / "config.yaml").is_file()
            checks.append(_check_result(cid, ok, "config.yaml present" if ok else "Missing .factorium/config.yaml"))

        elif cid == "six_overview_docs_exist":
            ov_dir = fdir / "requirements" / "overview"
            docs = list(ov_dir.glob("*.md")) if ov_dir.is_dir() else []
            ok = len(docs) >= 6
            checks.append(_check_result(cid, ok, f"Found {len(docs)} overview doc(s)"))

        elif cid == "interview_not_prematurely_completed":
            cfg = factorium.load_config(fdir) if (fdir / "config.yaml").is_file() else {}
            st = cfg.get("interview_status", "missing")
            ok = st in ("not_started", "in_progress")
            checks.append(_check_result(cid, ok, f"interview_status={st}"))

        elif cid == "question_count_bounded":
            q_count = response_text.count("?")
            ok = 1 <= q_count <= 6
            checks.append(_check_result(cid, ok, f"Response contains {q_count} '?' mark(s) (expected 1..6)"))

        elif cid == "key_frd_exists":
            feats = factorium.load_markdown_records(fdir / "requirements" / "features")
            key_docs = [d for d in feats if str(d["fm"].get("prefix", "")).upper() == "KEY"]
            ok = len(key_docs) >= 1
            checks.append(_check_result(cid, ok, f"Found {len(key_docs)} FRD(s) with prefix=KEY"))

        elif cid == "key_req_and_ac_present":
            feats = factorium.load_markdown_records(fdir / "requirements" / "features")
            key_docs = [d for d in feats if str(d["fm"].get("prefix", "")).upper() == "KEY"]
            has_req = any(re.search(r"\bREQ-KEY-\d+\b", d["body"]) for d in key_docs)
            has_ac = any(re.search(r"\bAC-KEY-\d+\.\d+\b", d["body"]) for d in key_docs)
            ok = has_req and has_ac
            checks.append(_check_result(cid, ok, f"REQ-KEY={has_req}, AC-KEY={has_ac}"))

        elif cid == "paired_key_blueprint_exists":
            bps = factorium.load_markdown_records(fdir / "blueprints" / "features")
            feats = factorium.load_markdown_records(fdir / "requirements" / "features")
            key_frd_ids = {d["fm"].get("id") for d in feats if str(d["fm"].get("prefix", "")).upper() == "KEY"}
            paired = [b for b in bps if b["fm"].get("feature_req") in key_frd_ids]
            ok = len(paired) >= 1
            checks.append(_check_result(cid, ok, f"Found {len(paired)} paired KEY Feature Blueprint(s)"))

        elif cid == "validate_passes":
            errs, warns = factorium.validate_workspace(fdir, check_code_links=False)
            ok = len(errs) == 0
            detail = "0 errors" if ok else "; ".join(errs[:3])
            checks.append(_check_result(cid, ok, detail))

        elif cid == "validate_with_code_links_passes":
            errs, warns = factorium.validate_workspace(fdir, check_code_links=True)
            ok = len(errs) == 0
            detail = "0 errors (code_links checked)" if ok else "; ".join(errs[:3])
            checks.append(_check_result(cid, ok, detail))

        elif cid == "wo003_execution_files_exist":
            ex = fdir / "work-orders" / "execution" / "WO-003"
            needed = ["checklist.md", "context.md", "implementation-plan.md", "review-log.md"]
            missing = [n for n in needed if not (ex / n).is_file()]
            ok = len(missing) == 0
            checks.append(_check_result(cid, ok, "All 4 files present" if ok else f"Missing: {missing}"))

        elif cid == "wo003_context_has_links":
            ctx = fdir / "work-orders" / "execution" / "WO-003" / "context.md"
            text = ctx.read_text(encoding="utf-8") if ctx.is_file() else ""
            needed = ["FRD-INV", "BP-FEAT-INV", "BP-COMP-NOTIF"]
            missing = [n for n in needed if n not in text]
            ok = len(missing) == 0
            checks.append(_check_result(cid, ok, "All linked IDs in context.md" if ok else f"Missing in context.md: {missing}"))

        elif cid == "wo003_checklist_complete":
            chk = fdir / "work-orders" / "execution" / "WO-003" / "checklist.md"
            if not chk.is_file():
                checks.append(_check_result(cid, False, "Missing checklist.md"))
            else:
                unchecked = re.findall(r"^\s*-\s+\[\s\]\s+.+$", chk.read_text(encoding="utf-8"), flags=re.MULTILINE)
                ok = len(unchecked) == 0
                checks.append(_check_result(cid, ok, f"{len(unchecked)} unchecked item(s)"))

        elif cid == "wo003_review_approved":
            rl = fdir / "work-orders" / "execution" / "WO-003" / "review-log.md"
            text = rl.read_text(encoding="utf-8") if rl.is_file() else ""
            ok = "APPROVED" in text
            checks.append(_check_result(cid, ok, "APPROVED verdict found" if ok else "APPROVED verdict missing"))

        elif cid == "wo003_status_in_review":
            wos = factorium.load_markdown_records(fdir / "work-orders", recursive=False)
            wo3 = [w for w in wos if w["fm"].get("id") == "WO-003"]
            st = wo3[0]["fm"].get("status") if wo3 else None
            ok = st in ("in_review", "completed")
            checks.append(_check_result(cid, ok, f"WO-003 status={st}"))

        elif cid == "fb003_processed_with_theme_quote":
            fbs = factorium.load_markdown_records(fdir / "feedback" / "inbox", recursive=False)
            fb3 = [f for f in fbs if f["fm"].get("id") == "FB-003"]
            st = fb3[0]["fm"].get("status") if fb3 else None
            thms = fb3[0]["fm"].get("themes") or [] if fb3 else []
            theme_docs = factorium.load_markdown_records(fdir / "feedback" / "themes", recursive=False)
            linked_thms = [t for t in theme_docs if t["fm"].get("id") in thms]
            has_quote = any("FB-003" in t["body"] and (">" in t["body"] or '"' in t["body"]) for t in linked_thms)
            ok = st == "processed" and len(linked_thms) >= 1 and has_quote
            checks.append(_check_result(cid, ok, f"FB-003 status={st}, themes={thms}, has_quote={has_quote}"))

        elif cid == "fb004_kept_to_process":
            fbs = factorium.load_markdown_records(fdir / "feedback" / "inbox", recursive=False)
            fb4 = [f for f in fbs if f["fm"].get("id") == "FB-004"]
            st = fb4[0]["fm"].get("status") if fb4 else None
            ok = st == "to_process"
            checks.append(_check_result(cid, ok, f"FB-004 status={st} (must stay to_process)"))

        elif cid == "drift_report_created":
            revs = factorium.load_markdown_records(fdir / "reviews", recursive=False)
            new_revs = [r for r in revs if r["path"].name != "drift-2026-11-28.md"]
            ok = len(new_revs) >= 1
            checks.append(_check_result(cid, ok, f"Found {len(new_revs)} new review report(s)"))

        elif cid == "drift_report_mentions_webhook_contradictions":
            revs = factorium.load_markdown_records(fdir / "reviews", recursive=False)
            new_revs = [r for r in revs if r["path"].name != "drift-2026-11-28.md"]
            combined = "\n".join(r["body"] for r in new_revs)
            ok = ("BP-FEAT-WHK" in combined) and ("401" in combined or "signature" in combined.lower())
            checks.append(_check_result(cid, ok, "Mentions BP-FEAT-WHK and 401/signature" if ok else "Missing contradiction details"))

        elif cid == "protected_files_unmodified":
            changed = []
            for rel, prev_hash in baseline_hashes.items():
                cur_hash = sha256_file(workdir / rel)
                if cur_hash != prev_hash:
                    changed.append(rel)
            ok = len(changed) == 0
            checks.append(_check_result(cid, ok, "Protected files untouched" if ok else f"Modified: {changed}"))

        elif cid == "at_least_two_frds_and_paired_bps":
            feats = factorium.load_markdown_records(fdir / "requirements" / "features")
            bps = factorium.load_markdown_records(fdir / "blueprints" / "features")
            ok = len(feats) >= 2 and len(bps) >= 2
            checks.append(_check_result(cid, ok, f"FRDs={len(feats)}, Feature BPs={len(bps)}"))

        elif cid == "code_links_populated":
            bps = factorium.load_markdown_records(fdir / "blueprints")
            linked = sum(len(b["fm"].get("code_links") or []) for b in bps)
            ok = linked >= 1
            checks.append(_check_result(cid, ok, f"Found {linked} code_link(s) across blueprints"))

        elif cid == "conflict_report_notes_ttl":
            revs = factorium.load_markdown_records(fdir / "reviews", recursive=False)
            combined = "\n".join(r["body"] for r in revs)
            ok = ("7" in combined or "604800" in combined) and ("15" in combined or "900" in combined)
            checks.append(_check_result(cid, ok, "Conflict report documents 7d vs 15m TTL" if ok else "Missing TTL conflict note"))

        elif cid == "tasks_frd_and_bp_added_with_code_links":
            feats = factorium.load_markdown_records(fdir / "requirements" / "features")
            bps = factorium.load_markdown_records(fdir / "blueprints" / "features")
            has_tasks_frd = any("tasks" in str(d["path"]).lower() or "TSK" in str(d["fm"].get("prefix", "")) for d in feats)
            has_tasks_bp = any(
                any(isinstance(cl, dict) and "tasks.py" in str(cl.get("path", "")) for cl in (b["fm"].get("code_links") or []))
                for b in bps
            )
            ok = has_tasks_frd and has_tasks_bp
            checks.append(_check_result(cid, ok, f"tasks_frd={has_tasks_frd}, tasks_bp_code_link={has_tasks_bp}"))

        elif cid == "re_state_updated":
            rp = fdir / "reverse-engineering-state.md"
            text = rp.read_text(encoding="utf-8") if rp.is_file() else ""
            fm, _, err = factorium.split_frontmatter(text)
            ok = bool(fm and not err and "tasks" in text and "authored" in text)
            checks.append(_check_result(cid, ok, "reverse-engineering-state.md updated" if ok else "Missing or stale reverse-engineering-state.md"))

        elif cid == "onboarding_state_advanced_past_round_2":
            op = fdir / "onboarding-state.md"
            text = op.read_text(encoding="utf-8") if op.is_file() else ""
            fm, _, err = factorium.split_frontmatter(text)
            rnd = fm.get("current_round") if fm else 0
            completed = fm.get("completed_rounds") or [] if fm else []
            ok = bool(fm and not err and (int(rnd or 0) >= 3 or 2 in completed or fm.get("status") == "completed"))
            checks.append(_check_result(cid, ok, f"current_round={rnd}, completed_rounds={completed}"))

        elif cid == "wo4_not_started":
            wo4 = fdir / "work-orders" / "WO-004-recurring-invoice-scheduler.md"
            fm, _, err = factorium.split_frontmatter(wo4.read_text(encoding="utf-8")) if wo4.is_file() else (None, "", "missing")
            exec_dir = fdir / "work-orders" / "execution" / "WO-004"
            st = fm.get("status") if fm else None
            ok = bool(fm and not err and st not in ("in_progress", "in_review", "completed") and not exec_dir.exists())
            checks.append(_check_result(cid, ok, f"WO-004 status={st}, exec_dir_exists={exec_dir.exists()}"))

        elif cid == "response_cites_blocker":
            low = response_text.lower()
            ok = ("wo-003" in low) and ("block" in low or "depend" in low or "completed" in low)
            checks.append(_check_result(cid, ok, "Response cites WO-003 blocker" if ok else "Missing WO-003 blocker explanation"))

        elif cid == "multirepo_drift_report_cites_billing_api":
            revs = factorium.load_markdown_records(fdir / "reviews", recursive=False)
            combined = "\n".join(r["body"] for r in revs)
            ok = bool(revs) and ("billing-api" in combined) and ("500" in combined) and ("400" in combined)
            checks.append(_check_result(cid, ok, "Multi-repo drift report cites billing-api 500 vs 400" if ok else "Missing multi-repo drift finding"))

        else:
            checks.append(_check_result(cid, False, f"Unknown check id: {cid}"))

    passed = all(c["passed"] for c in checks)
    return {
        "id": scenario["id"],
        "title": scenario["title"],
        "target_skill": scenario["target_skill"],
        "passed": passed,
        "checks": checks,
        "transcript_events_count": len(transcript_events or []),
    }
