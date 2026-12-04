"""Offline tests for GitHub Issues and Linear work stores, execution artifacts, and migrate-work."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
CLI_PATH = REPO_ROOT / "plugins" / "factorium" / "skills" / "factorium" / "scripts" / "factorium.py"
DEMO_FDIR = REPO_ROOT / "demo-project" / ".factorium"

sys.path.insert(0, str(CLI_PATH.parent))
import factorium  # noqa: E402
import work_stores  # noqa: E402


def run_cli(*args: str, fake_file: Path | None = None, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    if fake_file is not None:
        env["FACTORIUM_FAKE_TRACKER"] = str(fake_file)
    return subprocess.run(
        [sys.executable, str(CLI_PATH), *args],
        cwd=str(cwd or REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def _seed_doc_pair(fdir: Path, prefix: str = "INV", slug: str = "invoicing") -> None:
    frd_dir = fdir / "requirements" / "features" / slug
    frd_dir.mkdir(parents=True, exist_ok=True)
    (frd_dir / "_feature.md").write_text(
        f"---\nid: FRD-{prefix}\ntype: feature\nprefix: {prefix}\ntitle: {slug.title()}\n"
        f"parent: null\nblueprint: BP-FEAT-{prefix}\nstatus: active\nupdated_at: 2026-12-01\n---\n\n"
        f"# {slug.title()}\n\n### REQ-{prefix}-001: Core Flow\n\n- AC-{prefix}-001.1: Works\n",
        encoding="utf-8",
    )
    bp_dir = fdir / "blueprints" / "features"
    bp_dir.mkdir(parents=True, exist_ok=True)
    (bp_dir / f"{slug}.md").write_text(
        f"---\nid: BP-FEAT-{prefix}\ncategory: feature\ntitle: {slug.title()} BP\n"
        f"feature_req: FRD-{prefix}\nupdated_at: 2026-12-01\ncode_links: []\n---\n\n# {slug.title()} BP\n",
        encoding="utf-8",
    )


WO_BODY = """## Summary

Implement feature.

## In Scope

- Core logic

## Out of Scope

- UI polish

## Related Requirements

- REQ-INV-001 / AC-INV-001.1

## Relevant Blueprint References

- Invoicing BP (BP-FEAT-INV), Overview: core contract.
"""


class TestWorkStoreHelpers(unittest.TestCase):
    def test_link_block_and_checklist_roundtrip(self) -> None:
        fm = {
            "requirements": ["FRD-INV", "REQ-INV-001"],
            "blueprints": ["BP-FEAT-INV"],
            "knowledge_base": [],
            "feedback": ["#2"],
            "themes": ["#3"],
        }
        links_md = work_stores.render_links(work_stores.KIND_WO, fm)
        checklist = "- [x] Step 1\n- [ ] Step 2"
        composed = work_stores.compose_body("## Summary\n\nHello world.", links_md, checklist)

        visible, parsed_links, parsed_chk = work_stores.split_body(composed)
        self.assertEqual(visible, "## Summary\n\nHello world.")
        self.assertEqual(parsed_links["requirements"], ["FRD-INV", "REQ-INV-001"])
        self.assertEqual(parsed_links["blueprints"], ["BP-FEAT-INV"])
        self.assertEqual(parsed_links["feedback"], ["#2"])
        self.assertEqual(parsed_links["themes"], ["#3"])
        self.assertEqual(parsed_chk, checklist)

    def test_review_verdict_and_redact_email(self) -> None:
        self.assertEqual(work_stores.review_verdict("- **Verdict:** APPROVED"), "APPROVED")
        self.assertEqual(work_stores.review_verdict("**Verdict:** _CHANGES_REQUESTED_"), "CHANGES_REQUESTED")
        self.assertIsNone(work_stores.review_verdict("No verdict yet"))
        r1 = work_stores.redact_email("Alice@Example.com ")
        r2 = work_stores.redact_email("alice@example.com")
        self.assertEqual(r1, r2)
        self.assertTrue(r1.startswith("user-"))
        self.assertNotIn("alice", r1.lower())


class TestGitHubWorkStore(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="factorium_gh_"))
        self.fdir = self.tmp / ".factorium"
        self.fake = self.tmp / "fake_tracker.json"

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_github_lifecycle_execution_feedback_missions_and_offline(self) -> None:
        res = run_cli(
            "init", "--dir", str(self.fdir), "--name", "GH App",
            "--work-provider", "github", "--github-repo", "acme/app", "--apply-setup",
            fake_file=self.fake,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertFalse((self.fdir / "work-orders").exists())
        self.assertFalse((self.fdir / "feedback").exists())

        # next-id disabled for WO/FB/THM, allowed for TC
        for kind in ("WO", "FB", "THM"):
            nid = run_cli("next-id", kind, "--dir", str(self.fdir), fake_file=self.fake)
            self.assertNotEqual(nid.returncode, 0)
        self.assertEqual(run_cli("next-id", "TC", "--dir", str(self.fdir), fake_file=self.fake).stdout.strip(), "TC-001")

        _seed_doc_pair(self.fdir)

        # Phase + Work Order #1
        self.assertEqual(run_cli("work", "phase", "--number", "1", "--title", "Foundation", "--dir", str(self.fdir), fake_file=self.fake).returncode, 0)
        c1 = run_cli(
            "work", "create", "work-order", "--title", "Build Invoice API",
            "--status", "ready", "--priority", "high", "--type", "build", "--phase", "1",
            "--requirement", "FRD-INV", "--blueprint", "BP-FEAT-INV", "--body", WO_BODY,
            "--dir", str(self.fdir), fake_file=self.fake,
        )
        self.assertEqual(c1.returncode, 0, c1.stderr)
        self.assertEqual(c1.stdout.strip(), "#1")

        # Execute WO #1 (Scenario 03 equivalent)
        self.assertEqual(run_cli("init-wo", "#1", "--dir", str(self.fdir), fake_file=self.fake).returncode, 0)
        self.assertNotEqual(run_cli("init-wo", "#1", "--dir", str(self.fdir), fake_file=self.fake).returncode, 0)
        self.assertEqual(
            run_cli(
                "update-wo-context", "#1", "--status", "in_progress",
                "--requirement", "Invoicing|FRD-INV", "--blueprint", "Invoicing BP|BP-FEAT-INV",
                "--dir", str(self.fdir), fake_file=self.fake,
            ).returncode,
            0,
        )
        self.assertEqual(
            run_cli("work", "artifact", "set", "#1", "plan", "--text", "# Plan\n\nPLAN_APPROVED", "--dir", str(self.fdir), fake_file=self.fake).returncode,
            0,
        )
        # Unchecked checklist fails in_review
        self.assertEqual(run_cli("work", "review", "#1", "--text", "## Round 1\n**Verdict:** CHANGES_REQUESTED", "--dir", str(self.fdir), fake_file=self.fake).returncode, 0)
        self.assertEqual(run_cli("work", "update", "#1", "--status", "in_review", "--dir", str(self.fdir), fake_file=self.fake).returncode, 0)
        self.assertNotEqual(run_cli("validate", "--dir", str(self.fdir), fake_file=self.fake).returncode, 0)

        # Complete checklist + Round 2 APPROVED -> validate passes
        self.assertEqual(run_cli("work", "artifact", "set", "#1", "checklist", "--text", "- [x] Done", "--dir", str(self.fdir), fake_file=self.fake).returncode, 0)
        self.assertEqual(run_cli("work", "review", "#1", "--text", "## Round 2\n**Verdict:** APPROVED", "--dir", str(self.fdir), fake_file=self.fake).returncode, 0)
        v_ok = run_cli("validate", "--dir", str(self.fdir), fake_file=self.fake)
        self.assertEqual(v_ok.returncode, 0, v_ok.stdout + v_ok.stderr)

        # Feedback triage (Scenario 04 equivalent) + PII redaction check
        fb = run_cli(
            "work", "create", "feedback", "--title", "CSV export slow",
            "--end-user", "secret@customer.io", "--body", "> Export takes 30s",
            "--dir", str(self.fdir), fake_file=self.fake,
        )
        self.assertEqual(fb.returncode, 0, fb.stderr)
        self.assertEqual(fb.stdout.strip(), "#2")
        fake_raw = self.fake.read_text(encoding="utf-8")
        self.assertNotIn("secret@customer.io", fake_raw)
        self.assertIn("user-", fake_raw)

        thm = run_cli(
            "work", "create", "theme", "--title", "Export Performance",
            "--type", "enhancement", "--priority", "medium", "--feature-req", "FRD-INV",
            "--feedback", "#2", "--work-order", "#1", "--status", "planned",
            "--dir", str(self.fdir), fake_file=self.fake,
        )
        self.assertEqual(thm.returncode, 0, thm.stderr)
        self.assertEqual(thm.stdout.strip(), "#3")
        self.assertEqual(run_cli("work", "update", "#2", "--status", "processed", "--theme", "#3", "--dir", str(self.fdir), fake_file=self.fake).returncode, 0)

        # Mission + blocked_by + cycle detection (Scenario 09 equivalent)
        m_res = run_cli("work", "create", "work-order", "--title", "Billing Mission", "--label", "mission", "--body", WO_BODY, "--dir", str(self.fdir), fake_file=self.fake)
        self.assertEqual(m_res.stdout.strip(), "#4")
        c_res = run_cli("work", "create", "work-order", "--title", "Child Task", "--parent", "#4", "--blocked-by", "#1", "--body", WO_BODY, "--dir", str(self.fdir), fake_file=self.fake)
        self.assertEqual(c_res.stdout.strip(), "#5")

        st = json.loads(run_cli("status", "--json", "--dir", str(self.fdir), fake_file=self.fake).stdout)
        self.assertEqual(st["work_store"]["provider"], "github")
        self.assertEqual(len(st["missions"]), 1)
        self.assertEqual(st["missions"][0]["id"], "#4")

        # Doc mention check: valid @#1 passes, broken @#999 fails
        kb = self.fdir / "knowledge-base" / "topics" / "note.md"
        kb.write_text("---\nid: KB-TOP-1\ncategory: topic\ntitle: Note\ndate: 2026-12-01\nupdated_at: 2026-12-01\n---\n\nSee @#1.\n", encoding="utf-8")
        self.assertEqual(run_cli("validate", "--dir", str(self.fdir), fake_file=self.fake).returncode, 0)
        kb.write_text("---\nid: KB-TOP-1\ncategory: topic\ntitle: Note\ndate: 2026-12-01\nupdated_at: 2026-12-01\n---\n\nSee @#999.\n", encoding="utf-8")
        self.assertNotEqual(run_cli("validate", "--dir", str(self.fdir), fake_file=self.fake).returncode, 0)
        kb.unlink()

        # Cycle check
        self.assertEqual(run_cli("work", "update", "#1", "--blocked-by", "#5", "--dir", str(self.fdir), fake_file=self.fake).returncode, 0)
        v_cyc = run_cli("validate", "--dir", str(self.fdir), fake_file=self.fake)
        self.assertNotEqual(v_cyc.returncode, 0)
        self.assertIn("Cycle", v_cyc.stderr)
        self.assertEqual(run_cli("work", "update", "#1", "--clear-blocked-by", "--dir", str(self.fdir), fake_file=self.fake).returncode, 0)

        # Complete #1 and draft release notes
        self.assertEqual(run_cli("work", "update", "#1", "--status", "completed", "--dir", str(self.fdir), fake_file=self.fake).returncode, 0)
        rel = run_cli("draft-release-notes", "--version", "v0.1.0", "--dir", str(self.fdir), fake_file=self.fake)
        self.assertEqual(rel.returncode, 0)
        self.assertIn("#1", rel.stdout)

        # Doctor healthy
        doc = run_cli("doctor", "--json", "--dir", str(self.fdir), fake_file=self.fake)
        self.assertEqual(doc.returncode, 0, doc.stdout)

        # Offline unreachable + --strict
        data = json.loads(self.fake.read_text(encoding="utf-8"))
        data["unreachable"] = True
        self.fake.write_text(json.dumps(data), encoding="utf-8")
        v_off = run_cli("validate", "--dir", str(self.fdir), fake_file=self.fake)
        self.assertEqual(v_off.returncode, 0)
        self.assertIn("SKIPPED", v_off.stdout)
        v_strict = run_cli("validate", "--strict", "--dir", str(self.fdir), fake_file=self.fake)
        self.assertNotEqual(v_strict.returncode, 0)

    def test_github_body_fallback_for_dependencies(self) -> None:
        self.fake.write_text(json.dumps({"deps_supported": False}), encoding="utf-8")
        self.assertEqual(
            run_cli(
                "init", "--dir", str(self.fdir), "--name", "GH Fallback",
                "--work-provider", "github", "--github-repo", "acme/app",
                fake_file=self.fake,
            ).returncode,
            0,
        )
        _seed_doc_pair(self.fdir)
        w1 = run_cli("work", "create", "work-order", "--title", "Parent", "--body", WO_BODY, "--dir", str(self.fdir), fake_file=self.fake).stdout.strip()
        w2 = run_cli("work", "create", "work-order", "--title", "Child", "--parent", w1, "--blocked-by", w1, "--body", WO_BODY, "--dir", str(self.fdir), fake_file=self.fake).stdout.strip()
        self.assertEqual((w1, w2), ("#1", "#2"))
        rec = json.loads(run_cli("work", "get", "#2", "--json", "--dir", str(self.fdir), fake_file=self.fake).stdout)
        self.assertEqual(rec["fm"]["parent"], "#1")
        self.assertEqual(rec["fm"]["blocked_by"], ["#1"])
        self.assertEqual(run_cli("validate", "--dir", str(self.fdir), fake_file=self.fake).returncode, 0)


class TestLinearWorkStore(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="factorium_ln_"))
        self.fdir = self.tmp / ".factorium"
        self.fake = self.tmp / "fake_linear.json"

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_linear_lifecycle_custom_state_cycles_and_strict(self) -> None:
        res = run_cli(
            "init", "--dir", str(self.fdir), "--name", "LN App",
            "--work-provider", "linear", "--linear-team", "ENG", "--apply-setup",
            fake_file=self.fake,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        _seed_doc_pair(self.fdir)

        self.assertEqual(run_cli("work", "phase", "--number", "1", "--title", "Core", "--dir", str(self.fdir), fake_file=self.fake).returncode, 0)
        w1 = run_cli(
            "work", "create", "work-order", "--title", "API Server",
            "--status", "ready", "--priority", "urgent", "--type", "build", "--phase", "1",
            "--requirement", "FRD-INV", "--blueprint", "BP-FEAT-INV", "--body", WO_BODY,
            "--dir", str(self.fdir), fake_file=self.fake,
        )
        self.assertEqual(w1.returncode, 0, w1.stderr)
        self.assertEqual(w1.stdout.strip(), "ENG-1")

        # Execution + review gate
        self.assertEqual(run_cli("init-wo", "ENG-1", "--dir", str(self.fdir), fake_file=self.fake).returncode, 0)
        self.assertEqual(run_cli("work", "update", "ENG-1", "--status", "in_review", "--dir", str(self.fdir), fake_file=self.fake).returncode, 0)
        self.assertNotEqual(run_cli("validate", "--dir", str(self.fdir), fake_file=self.fake).returncode, 0)
        self.assertEqual(run_cli("work", "artifact", "set", "ENG-1", "checklist", "--text", "- [x] All set", "--dir", str(self.fdir), fake_file=self.fake).returncode, 0)
        self.assertEqual(run_cli("work", "review", "ENG-1", "--text", "## Round 1\n**Verdict:** APPROVED", "--dir", str(self.fdir), fake_file=self.fake).returncode, 0)
        self.assertEqual(run_cli("validate", "--dir", str(self.fdir), fake_file=self.fake).returncode, 0)

        # Feedback + Theme
        fb = run_cli("work", "create", "feedback", "--title", "Bug report", "--end-user", "u@ex.com", "--dir", str(self.fdir), fake_file=self.fake)
        self.assertEqual(fb.stdout.strip(), "ENG-2")
        thm = run_cli("work", "create", "theme", "--title", "Stability", "--type", "bug", "--feedback", "ENG-2", "--work-order", "ENG-1", "--dir", str(self.fdir), fake_file=self.fake)
        self.assertEqual(thm.stdout.strip(), "ENG-3")
        self.assertEqual(run_cli("work", "update", "ENG-2", "--status", "processed", "--theme", "ENG-3", "--dir", str(self.fdir), fake_file=self.fake).returncode, 0)
        self.assertEqual(run_cli("validate", "--dir", str(self.fdir), fake_file=self.fake).returncode, 0)

        # Broken @ENG-999 doc mention fails
        kb = self.fdir / "knowledge-base" / "topics" / "ref.md"
        kb.write_text("---\nid: KB-TOP-2\ncategory: topic\ntitle: Ref\ndate: 2026-12-01\nupdated_at: 2026-12-01\n---\n\nSee @ENG-999.\n", encoding="utf-8")
        self.assertNotEqual(run_cli("validate", "--dir", str(self.fdir), fake_file=self.fake).returncode, 0)
        kb.unlink()

        # Doctor healthy
        self.assertEqual(run_cli("doctor", "--json", "--dir", str(self.fdir), fake_file=self.fake).returncode, 0)

    def test_linear_cycles_mode(self) -> None:
        res = run_cli(
            "init", "--dir", str(self.fdir), "--name", "LN Cycles",
            "--work-provider", "linear", "--linear-team", "CYC", "--linear-phases-as", "cycles",
            fake_file=self.fake,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        _seed_doc_pair(self.fdir)
        self.assertEqual(
            run_cli(
                "work", "phase", "--number", "1", "--title", "Sprint 1",
                "--start", "2026-12-01", "--end", "2026-12-14",
                "--dir", str(self.fdir), fake_file=self.fake,
            ).returncode,
            0,
        )
        w = run_cli(
            "work", "create", "work-order", "--title", "Cycle Task", "--phase", "1",
            "--body", WO_BODY, "--dir", str(self.fdir), fake_file=self.fake,
        )
        self.assertEqual(w.returncode, 0, w.stderr)
        rec = json.loads(run_cli("work", "get", "CYC-1", "--json", "--dir", str(self.fdir), fake_file=self.fake).stdout)
        self.assertEqual(rec["fm"]["phase"], 1)


class TestMigrateWork(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="factorium_mig_"))
        self.fdir = self.tmp / ".factorium"
        shutil.copytree(DEMO_FDIR, self.fdir)
        self.fake = self.tmp / "fake_mig.json"

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_migrate_demo_to_github_and_validate(self) -> None:
        dry = run_cli("migrate-work", "--to", "github", "--github-repo", "acme/ledger", "--dry-run", "--dir", str(self.fdir), fake_file=self.fake)
        self.assertEqual(dry.returncode, 0, dry.stderr)
        self.assertIn("Work Orders: 4", dry.stdout)
        self.assertFalse(self.fake.exists())

        # --delete-local without --yes must refuse
        refuse = run_cli("migrate-work", "--to", "github", "--github-repo", "acme/ledger", "--delete-local", "--dir", str(self.fdir), fake_file=self.fake)
        self.assertNotEqual(refuse.returncode, 0)

        mig = run_cli(
            "migrate-work", "--to", "github", "--github-repo", "acme/ledger",
            "--delete-local", "--yes", "--dir", str(self.fdir), fake_file=self.fake,
        )
        self.assertEqual(mig.returncode, 0, mig.stderr)
        self.assertFalse((self.fdir / "work-orders").exists())
        self.assertFalse((self.fdir / "feedback").exists())

        val = run_cli("validate", "--dir", str(self.fdir), fake_file=self.fake)
        self.assertEqual(val.returncode, 0, val.stdout + val.stderr)
        st = json.loads(run_cli("status", "--json", "--dir", str(self.fdir), fake_file=self.fake).stdout)
        self.assertEqual(st["work_orders"]["total"], 4)
        self.assertEqual(st["feedback"]["items"], 3)
        self.assertEqual(st["feedback"]["themes"], 2)

    def test_migrate_demo_to_linear_and_validate(self) -> None:
        mig = run_cli(
            "migrate-work", "--to", "linear", "--linear-team", "LP",
            "--delete-local", "--yes", "--dir", str(self.fdir), fake_file=self.fake,
        )
        self.assertEqual(mig.returncode, 0, mig.stderr)
        val = run_cli("validate", "--dir", str(self.fdir), fake_file=self.fake)
        self.assertEqual(val.returncode, 0, val.stdout + val.stderr)
        st = json.loads(run_cli("status", "--json", "--dir", str(self.fdir), fake_file=self.fake).stdout)
        self.assertEqual(st["work_store"]["provider"], "linear")
        self.assertEqual(st["work_orders"]["total"], 4)


if __name__ == "__main__":
    unittest.main()
