"""Zero-dependency unittest suite for the Factorium skill pack and CLI."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
CLI_PATH = REPO_ROOT / "plugins" / "factorium" / "skills" / "factorium" / "scripts" / "factorium.py"
INIT_SH_PATH = REPO_ROOT / "plugins" / "factorium" / "skills" / "factorium" / "scripts" / "init-project.sh"
DEMO_FDIR = REPO_ROOT / "demo-project" / ".factorium"
SKILLS_DIR = REPO_ROOT / "plugins" / "factorium" / "skills"

sys.path.insert(0, str(CLI_PATH.parent))
import factorium  # noqa: E402


def run_cli(*args: str, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(CLI_PATH), *args],
        cwd=str(cwd or REPO_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )


class TestYamlMiniParser(unittest.TestCase):
    def test_colons_in_quotes_and_nested_code_links(self) -> None:
        raw = (
            'id: WO-001\n'
            'title: "WO-001: Invoice API"\n'
            'parent: null\n'
            'blocked_by: []\n'
            'labels: [backend, security]\n'
            'code_links:\n'
            '  - path: src/api/server.ts\n'
            '    lines: 1-45\n'
            '    note: "Bootstrap: HTTP server"\n'
        )
        parsed = factorium.parse_yaml(raw)
        self.assertEqual(parsed["id"], "WO-001")
        self.assertEqual(parsed["title"], "WO-001: Invoice API")
        self.assertIsNone(parsed["parent"])
        self.assertEqual(parsed["blocked_by"], [])
        self.assertEqual(parsed["labels"], ["backend", "security"])
        self.assertEqual(len(parsed["code_links"]), 1)
        self.assertEqual(parsed["code_links"][0]["path"], "src/api/server.ts")
        self.assertEqual(parsed["code_links"][0]["note"], "Bootstrap: HTTP server")


class TestCliWorkflows(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="factorium_test_"))

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_init_and_refuse_overwrite(self) -> None:
        fdir = self.tmp / ".factorium"
        res = run_cli("init", "--dir", str(fdir), "--name", "Acme App")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertTrue((fdir / "config.yaml").is_file())
        self.assertTrue((fdir / "AGENT-GUIDE.md").is_file())
        self.assertEqual(len(list((fdir / "requirements" / "overview").glob("*.md"))), 6)

        res2 = run_cli("init", "--dir", str(fdir), "--name", "Acme App")
        self.assertNotEqual(res2.returncode, 0)

    def test_next_id_all_kinds(self) -> None:
        fdir = self.tmp / ".factorium"
        shutil.copytree(DEMO_FDIR, fdir)

        self.assertEqual(run_cli("next-id", "WO", "--dir", str(fdir)).stdout.strip(), "WO-005")
        self.assertEqual(run_cli("next-id", "FB", "--dir", str(fdir)).stdout.strip(), "FB-004")
        self.assertEqual(run_cli("next-id", "THM", "--dir", str(fdir)).stdout.strip(), "THM-003")
        self.assertEqual(run_cli("next-id", "REQ", "--prefix", "INV", "--dir", str(fdir)).stdout.strip(), "REQ-INV-003")
        bp_file = fdir / "blueprints" / "features" / "invoicing.md"
        self.assertEqual(run_cli("next-id", "ADR", "--file", str(bp_file), "--dir", str(fdir)).stdout.strip(), "ADR-002")

        # --bump increments counter
        self.assertEqual(run_cli("next-id", "WO", "--bump", "--dir", str(fdir)).stdout.strip(), "WO-005")
        self.assertEqual(run_cli("next-id", "WO", "--dir", str(fdir)).stdout.strip(), "WO-006")

    def test_init_wo_and_update_wo_context(self) -> None:
        fdir = self.tmp / ".factorium"
        shutil.copytree(DEMO_FDIR, fdir)

        res = run_cli("init-wo", "WO-003", "--dir", str(fdir))
        self.assertEqual(res.returncode, 0, res.stderr)
        exec_dir = fdir / "work-orders" / "execution" / "WO-003"
        for name in ("checklist.md", "context.md", "implementation-plan.md", "review-log.md"):
            self.assertTrue((exec_dir / name).is_file())

        # Refuse overwrite
        res_dup = run_cli("init-wo", "WO-003", "--dir", str(fdir))
        self.assertNotEqual(res_dup.returncode, 0)

        # Idempotent update-wo-context
        for _ in range(2):
            u = run_cli(
                "update-wo-context",
                "WO-003",
                "--status",
                "in_progress",
                "--requirement",
                "Invoicing|FRD-INV",
                "--blueprint",
                "Invoicing|BP-FEAT-INV",
                "--referenced-blueprint",
                "Notification Delivery|BP-COMP-NOTIF",
                "--branch",
                "feat/wo-003",
                "--dir",
                str(fdir),
            )
            self.assertEqual(u.returncode, 0, u.stderr)

        ctx_text = (exec_dir / "context.md").read_text(encoding="utf-8")
        self.assertEqual(ctx_text.count("Invoicing (`FRD-INV`)"), 1)
        self.assertIn("**Current Status:** in_progress", ctx_text)
        self.assertIn("- Branch: feat/wo-003", ctx_text)

    def test_demo_status_list_export_validate(self) -> None:
        st = run_cli("status", "--json", "--dir", str(DEMO_FDIR))
        self.assertEqual(st.returncode, 0, st.stderr)
        data = json.loads(st.stdout)
        self.assertEqual(data["project"], "LedgerPulse")
        self.assertEqual(data["work_orders"]["total"], 4)

        ls = run_cli("list", "work-orders", "--status", "in_review", "--json", "--dir", str(DEMO_FDIR))
        self.assertEqual(ls.returncode, 0)
        self.assertEqual(len(json.loads(ls.stdout)), 1)

        exp_out = self.tmp / "export.md"
        exp = run_cli("export", "all", "--out", str(exp_out), "--dir", str(DEMO_FDIR))
        self.assertEqual(exp.returncode, 0)
        self.assertIn("LedgerPulse", exp_out.read_text(encoding="utf-8"))

        val = run_cli("validate", "--dir", str(DEMO_FDIR))
        self.assertEqual(val.returncode, 0, val.stdout + val.stderr)

    def test_validate_catches_injected_faults(self) -> None:
        # 1. Duplicate ID
        fdir1 = self.tmp / "dup"
        shutil.copytree(DEMO_FDIR, fdir1)
        shutil.copy(fdir1 / "work-orders" / "WO-001-invoice-crud-api.md", fdir1 / "work-orders" / "WO-001-copy.md")
        self.assertNotEqual(run_cli("validate", "--dir", str(fdir1)).returncode, 0)

        # 2. Missing paired Feature Blueprint
        fdir2 = self.tmp / "missing_bp"
        shutil.copytree(DEMO_FDIR, fdir2)
        (fdir2 / "blueprints" / "features" / "payment-webhooks.md").unlink()
        self.assertNotEqual(run_cli("validate", "--dir", str(fdir2)).returncode, 0)

        # 3. Broken WO -> REQ reference
        fdir3 = self.tmp / "broken_ref"
        shutil.copytree(DEMO_FDIR, fdir3)
        wo1 = fdir3 / "work-orders" / "WO-001-invoice-crud-api.md"
        wo1.write_text(wo1.read_text(encoding="utf-8").replace("FRD-INV", "FRD-NOPE"), encoding="utf-8")
        self.assertNotEqual(run_cli("validate", "--dir", str(fdir3)).returncode, 0)

        # 4. Circular blocked_by cycle
        fdir4 = self.tmp / "cycle"
        shutil.copytree(DEMO_FDIR, fdir4)
        wo1_c = fdir4 / "work-orders" / "WO-001-invoice-crud-api.md"
        wo1_c.write_text(wo1_c.read_text(encoding="utf-8").replace("blocked_by: []", "blocked_by:\n  - WO-004"), encoding="utf-8")
        self.assertNotEqual(run_cli("validate", "--dir", str(fdir4)).returncode, 0)

        # 5. Unchecked checklist item on in_review WO
        fdir5 = self.tmp / "unchecked"
        shutil.copytree(DEMO_FDIR, fdir5)
        chk = fdir5 / "work-orders" / "execution" / "WO-002" / "checklist.md"
        chk.write_text(chk.read_text(encoding="utf-8").replace("[x] Review Work Order", "[ ] Review Work Order"), encoding="utf-8")
        self.assertNotEqual(run_cli("validate", "--dir", str(fdir5)).returncode, 0)


class TestRepoAndManifestIntegrity(unittest.TestCase):
    def test_json_manifests_valid(self) -> None:
        manifests = [
            REPO_ROOT / "package.json",
            REPO_ROOT / ".claude-plugin" / "marketplace.json",
            REPO_ROOT / ".agents" / "plugins" / "marketplace.json",
            REPO_ROOT / ".cursor-plugin" / "marketplace.json",
            REPO_ROOT / "plugins" / "factorium" / "plugin.json",
            REPO_ROOT / "plugins" / "factorium" / ".claude-plugin" / "plugin.json",
            REPO_ROOT / "plugins" / "factorium" / ".codex-plugin" / "plugin.json",
            REPO_ROOT / "plugins" / "factorium" / ".cursor-plugin" / "plugin.json",
            REPO_ROOT / "plugins" / "factorium" / "gemini-extension.json",
        ]
        for mp in manifests:
            self.assertTrue(mp.is_file(), f"Missing manifest: {mp}")
            json.loads(mp.read_text(encoding="utf-8"))

        expected_skills = {f"./skills/{p.name}" for p in SKILLS_DIR.iterdir() if p.is_dir()}
        for mp in (
            REPO_ROOT / ".claude-plugin" / "marketplace.json",
            REPO_ROOT / ".agents" / "plugins" / "marketplace.json",
            REPO_ROOT / ".cursor-plugin" / "marketplace.json",
        ):
            data = json.loads(mp.read_text(encoding="utf-8"))
            self.assertEqual(set(data["plugins"][0]["skills"]), expected_skills, f"Skill mismatch in {mp}")

    def test_all_skills_frontmatter_and_links(self) -> None:
        skill_dirs = sorted(p for p in SKILLS_DIR.iterdir() if p.is_dir())
        self.assertEqual(len(skill_dirs), 10)
        for sd in skill_dirs:
            skill_md = sd / "SKILL.md"
            self.assertTrue(skill_md.is_file(), f"Missing SKILL.md in {sd}")
            fm, body, err = factorium.split_frontmatter(skill_md.read_text(encoding="utf-8"))
            self.assertIsNone(err, f"{skill_md}: {err}")
            assert fm is not None
            self.assertEqual(fm.get("name"), sd.name)
            self.assertTrue(fm.get("description"))

            for md_file in sd.rglob("*.md"):
                text = md_file.read_text(encoding="utf-8")
                # Strip fenced code blocks before checking markdown links
                cleaned = re.sub(r"```.*?```", "", text, flags=re.S)
                for target in re.findall(r"\[[^\]]+\]\(([^)#]+)(?:#[^)]*)?\)", cleaned):
                    if target.startswith(("http://", "https://", "mailto:")):
                        continue
                    resolved = (md_file.parent / target).resolve()
                    self.assertTrue(resolved.exists(), f"Broken link '{target}' in {md_file}")

    def test_init_script_executable_and_valid_sh(self) -> None:
        self.assertTrue(os.access(INIT_SH_PATH, os.X_OK), "init-project.sh must be executable")
        res = subprocess.run(["sh", "-n", str(INIT_SH_PATH)], capture_output=True, text=True, check=False)
        self.assertEqual(res.returncode, 0, res.stderr)

    def test_agents_frontmatter_and_manifest_refs(self) -> None:
        plugin_root = REPO_ROOT / "plugins" / "factorium"
        agents_dir = plugin_root / "agents"
        agent_files = sorted(agents_dir.glob("*.md"))
        self.assertEqual(len(agent_files), 5)
        for af in agent_files:
            fm, _, err = factorium.split_frontmatter(af.read_text(encoding="utf-8"))
            self.assertIsNone(err, f"{af}: {err}")
            assert fm is not None
            self.assertEqual(fm.get("name"), af.stem)
            self.assertTrue(fm.get("description"))
            self.assertIsInstance(fm.get("tools"), list)
            for forbidden in ("Edit", "Write", "Bash"):
                self.assertNotIn(forbidden, fm.get("tools"))

        claude_manifest = json.loads((plugin_root / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(len(claude_manifest.get("agents", [])), 5)
        for rel in claude_manifest["agents"]:
            self.assertTrue((plugin_root / rel).is_file(), f"Missing agent ref in claude plugin.json: {rel}")

        cursor_manifest = json.loads((plugin_root / ".cursor-plugin" / "plugin.json").read_text(encoding="utf-8"))
        for rel in cursor_manifest.get("agents", []):
            self.assertTrue((plugin_root / rel).exists(), f"Missing agent ref in cursor plugin.json: {rel}")

    def test_diff_links_maps_impacted_and_uncovered(self) -> None:
        res = run_cli(
            "diff-links",
            "--files",
            "src/webhooks/stripe.ts",
            "src/new/unmapped.ts",
            "--json",
            "--dir",
            str(DEMO_FDIR),
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        bp_ids = [b["id"] for b in data["impacted_blueprints"]]
        self.assertIn("BP-FEAT-WHK", bp_ids)
        self.assertIn("FRD-WHK", data["impacted_requirements"])
        self.assertIn("src/new/unmapped.ts", data["uncovered_files"])

    def test_init_ci_installs_workflow_and_hook(self) -> None:
        tmp = Path(tempfile.mkdtemp(prefix="factorium_ci_"))
        try:
            shutil.copytree(DEMO_FDIR, tmp / ".factorium")
            res = run_cli("init-ci", "--target", "all", "--repo-root", str(tmp), "--dir", str(tmp / ".factorium"))
            self.assertEqual(res.returncode, 0, res.stderr)

            wf = tmp / ".github" / "workflows" / "factorium-drift.yml"
            self.assertTrue(wf.is_file())
            wf_text = wf.read_text(encoding="utf-8")
            for kw in ("pull_request", "issue_comment", "/driftbot", "diff-links", "validate"):
                self.assertIn(kw, wf_text)
            for secret_name in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY", "FACTORIUM_LLM_API_KEY"):
                self.assertIn(secret_name, wf_text)
            self.assertNotIn("HAS_KEY", wf_text)

            hook = tmp / ".factorium" / "hooks" / "pre-push"
            self.assertTrue(hook.is_file())
            self.assertTrue(os.access(hook, os.X_OK))
            sh_check = subprocess.run(["sh", "-n", str(hook)], capture_output=True, text=True, check=False)
            self.assertEqual(sh_check.returncode, 0, sh_check.stderr)

            # Refuse overwrite without --force
            res2 = run_cli("init-ci", "--target", "all", "--repo-root", str(tmp), "--dir", str(tmp / ".factorium"))
            self.assertNotEqual(res2.returncode, 0)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_run_ci_drift_provider_detection_dry_run(self) -> None:
        drift_cli = REPO_ROOT / "plugins" / "factorium" / "skills" / "factorium-drift" / "scripts" / "run-ci-drift.py"
        base_env = {
            k: v for k, v in os.environ.items()
            if k not in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY", "FACTORIUM_LLM_API_KEY", "FACTORIUM_AI_HARNESS")
        }

        def run_dry(extra_env: dict[str, str]) -> dict:
            env = {**base_env, **extra_env}
            res = subprocess.run(
                [sys.executable, str(drift_cli), "--dry-run", "--files", "src/webhooks/stripe.ts", "--dir", str(DEMO_FDIR)],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            return json.loads(res.stdout)

        self.assertEqual(run_dry({})["provider"], "none")
        self.assertIn(run_dry({"OPENAI_API_KEY": "sk-test"})["provider"], ("openai", "codex"))
        self.assertIn(run_dry({"ANTHROPIC_API_KEY": "sk-ant-test"})["provider"], ("anthropic", "claude"))
        self.assertEqual(run_dry({"GEMINI_API_KEY": "gm-test"})["provider"], "gemini")
        custom = run_dry({"FACTORIUM_LLM_API_KEY": "llm-test", "FACTORIUM_LLM_BASE_URL": "https://openrouter.ai/api/v1"})
        self.assertEqual(custom["provider"], "openai-compatible")
        self.assertIn("BP-FEAT-WHK", custom["impacted_blueprints"])

    def test_validate_warns_on_unresolved_component_and_missing_wo_sections(self) -> None:
        tmp = Path(tempfile.mkdtemp(prefix="factorium_warn_"))
        try:
            shutil.copytree(DEMO_FDIR, tmp / ".factorium")
            bp = tmp / ".factorium" / "blueprints" / "features" / "invoicing.md"
            bp.write_text(bp.read_text(encoding="utf-8") + "\nCalls `#NonExistentService`.\n", encoding="utf-8")
            wo = tmp / ".factorium" / "work-orders" / "WO-001-invoice-crud-api.md"
            wo.write_text(wo.read_text(encoding="utf-8").replace("## Out of Scope", "## Deferred"), encoding="utf-8")

            res = run_cli("validate", "--json", "--dir", str(tmp / ".factorium"))
            self.assertEqual(res.returncode, 0, res.stderr)
            data = json.loads(res.stdout)
            self.assertTrue(data["valid"])
            warns_text = "\n".join(data["warnings"])
            self.assertIn("#NonExistentService", warns_text)
            self.assertIn("## Out of Scope", warns_text)

            demo_res = run_cli("validate", "--json", "--dir", str(DEMO_FDIR))
            self.assertEqual(demo_res.returncode, 0)
            demo_data = json.loads(demo_res.stdout)
            self.assertEqual(demo_data["errors"], [])
            self.assertEqual(demo_data["warnings"], [])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class TestEvalSuite(unittest.TestCase):
    def test_routing_cases_and_scenarios_valid(self) -> None:
        evals_dir = REPO_ROOT / "evals"
        routing = json.loads((evals_dir / "routing-cases.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(routing), 31)
        valid_skills = {p.name for p in SKILLS_DIR.iterdir() if p.is_dir()}
        for item in routing:
            self.assertIn("id", item)
            self.assertIn("prompt", item)
            if item["expected_skill"] is not None:
                self.assertIn(item["expected_skill"], valid_skills)

        scens = sorted((evals_dir / "scenarios").glob("*.json"))
        self.assertEqual(len(scens), 10)
        for sf in scens:
            sc = json.loads(sf.read_text(encoding="utf-8"))
            self.assertIn(sc["target_skill"], valid_skills)
            self.assertTrue(sc["deterministic_checks"])

    def test_mock_eval_runner_passes_all_suites(self) -> None:
        tmp_out = Path(tempfile.mkdtemp(prefix="factorium_eval_rpt_"))
        try:
            out_md = tmp_out / "report.md"
            res = subprocess.run(
                [sys.executable, str(REPO_ROOT / "evals" / "run_evals.py"), "--harness", "mock", "--suite", "all", "--out", str(out_md)],
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertTrue(out_md.is_file())
            self.assertTrue(out_md.with_suffix(".json").is_file())
            rpt = json.loads(out_md.with_suffix(".json").read_text(encoding="utf-8"))
            self.assertTrue(rpt["passed"])
            self.assertEqual(rpt["routing"]["accuracy"], 1.0)
            self.assertEqual(rpt["scenarios"]["passed_count"], 10)
        finally:
            shutil.rmtree(tmp_out, ignore_errors=True)

    def test_flow_state_files_in_status_and_validate(self) -> None:
        fdir = Path(tempfile.mkdtemp(prefix="factorium_flows_"))
        try:
            shutil.copytree(DEMO_FDIR, fdir / ".factorium")
            (fdir / ".factorium" / "onboarding-state.md").write_text(
                "---\nflow: greenfield\nstatus: paused\ncurrent_round: 2\nscope: refresh_overview\n---\n\n# State\n",
                encoding="utf-8",
            )
            (fdir / ".factorium" / "reverse-engineering-state.md").write_text(
                "---\nflow: brownfield\nstatus: in_progress\nmode: cooperative\nscope: scoped\ncurrent_stage: 3\n---\n\n# State\n",
                encoding="utf-8",
            )
            st = run_cli("status", "--json", "--dir", str(fdir / ".factorium"))
            self.assertEqual(st.returncode, 0, st.stderr)
            data = json.loads(st.stdout)
            self.assertEqual(data["flows"]["greenfield"]["status"], "paused")
            self.assertEqual(data["flows"]["brownfield"]["scope"], "scoped")
            self.assertEqual(run_cli("validate", "--dir", str(fdir / ".factorium")).returncode, 0)

            (fdir / ".factorium" / "onboarding-state.md").write_text(
                "---\nflow: greenfield\nstatus: bogus_state\n---\n",
                encoding="utf-8",
            )
            self.assertNotEqual(run_cli("validate", "--dir", str(fdir / ".factorium")).returncode, 0)
        finally:
            shutil.rmtree(fdir, ignore_errors=True)

    def test_graders_catch_protected_file_mutation(self) -> None:
        sys.path.insert(0, str(REPO_ROOT / "evals"))
        import graders  # noqa: E402

        tmp = Path(tempfile.mkdtemp(prefix="factorium_grader_neg_"))
        try:
            shutil.copytree(DEMO_FDIR, tmp / ".factorium")
            bp = tmp / ".factorium" / "blueprints" / "features" / "payment-webhooks.md"
            hashes = {".factorium/blueprints/features/payment-webhooks.md": graders.sha256_file(bp)}
            bp.write_text(bp.read_text(encoding="utf-8") + "\nMUTATED\n", encoding="utf-8")
            scen = json.loads((REPO_ROOT / "evals" / "scenarios" / "05-drift-report-only.json").read_text(encoding="utf-8"))
            res = graders.grade_scenario(scen, tmp, "", hashes, [])
            self.assertFalse(res["passed"])
            chk_map = {c["id"]: c["passed"] for c in res["checks"]}
            self.assertFalse(chk_map["protected_files_unmodified"])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_multirepo_validate_diff_links_and_ci(self) -> None:
        tmp = Path(tempfile.mkdtemp(prefix="factorium_multirepo_"))
        try:
            ctrl = tmp / "control-plane"
            fdir = ctrl / ".factorium"
            api_repo = tmp / "api-svc"
            web_repo = tmp / "web-svc"
            (api_repo / "src").mkdir(parents=True)
            (api_repo / "src" / "api.py").write_text("def handle(): pass\n", encoding="utf-8")
            (web_repo / "src").mkdir(parents=True)
            (web_repo / "src" / "app.tsx").write_text("export const App = () => null;\n", encoding="utf-8")

            self.assertEqual(run_cli("init", "--dir", str(fdir), "--name", "MultiRepo").returncode, 0)
            cfg_path = fdir / "config.yaml"
            cfg_path.write_text(
                cfg_path.read_text(encoding="utf-8")
                + "\nrepositories:\n  - id: api\n    path: ../api-svc\n  - id: web\n    path: ../missing-web\n",
                encoding="utf-8",
            )
            (fdir / "requirements" / "features" / "auth").mkdir(parents=True, exist_ok=True)
            (fdir / "requirements" / "features" / "auth" / "FRD-AUTH-01.md").write_text(
                "---\nid: FRD-AUTH-01\ntype: feature\nprefix: AUTH\ntitle: Auth\nblueprint: BP-FEAT-AUTH-01\nstatus: active\n---\n\n# Auth\n",
                encoding="utf-8",
            )
            bp_file = fdir / "blueprints" / "features" / "auth.md"
            bp_file.parent.mkdir(parents=True, exist_ok=True)
            bp_file.write_text(
                "---\n"
                "id: BP-FEAT-AUTH-01\n"
                "category: feature\n"
                "title: Auth BP\n"
                "feature_req: FRD-AUTH-01\n"
                "code_links:\n"
                "  - repo: api\n"
                "    path: src/api.py\n"
                "  - repo: web\n"
                "    path: src/app.tsx\n"
                "---\n\n# Auth BP\n",
                encoding="utf-8",
            )

            # Uncloned 'web' emits warning, 0 errors
            val_warn = run_cli("validate", "--dir", str(fdir), "--check-code-links", "--json")
            self.assertEqual(val_warn.returncode, 0, val_warn.stdout + val_warn.stderr)
            wdata = json.loads(val_warn.stdout)
            self.assertEqual(wdata["errors"], [])
            self.assertTrue(any("repo 'web' is not cloned locally" in w for w in wdata["warnings"]))

            # Env override resolves 'web' cleanly -> 0 errors, no uncloned repo warning
            env = {k: v for k, v in os.environ.items() if k not in {"OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY", "FACTORIUM_LLM_API_KEY"}}
            env["FACTORIUM_REPO_WEB"] = str(web_repo)
            factorium_py = SKILLS_DIR / "factorium" / "scripts" / "factorium.py"
            val_ok = subprocess.run(
                [sys.executable, str(factorium_py), "validate", "--dir", str(fdir), "--check-code-links", "--json"],
                capture_output=True, text=True, check=False, env=env,
            )
            self.assertEqual(val_ok.returncode, 0, val_ok.stdout + val_ok.stderr)
            odata = json.loads(val_ok.stdout)
            self.assertEqual(odata["errors"], [])
            self.assertFalse(any("not cloned locally" in w for w in odata["warnings"]))

            # Unknown repo fails validate --check-code-links
            bp_file.write_text(bp_file.read_text(encoding="utf-8").replace("repo: web", "repo: unknown-svc"), encoding="utf-8")
            val_err = run_cli("validate", "--dir", str(fdir), "--check-code-links", "--json")
            self.assertNotEqual(val_err.returncode, 0)
            self.assertTrue(any("unknown repo 'unknown-svc'" in e for e in json.loads(val_err.stdout)["errors"]))

            # diff-links --repo api --repo-path <api_repo> --files ...
            dl = run_cli(
                "diff-links", "--dir", str(fdir), "--repo", "api",
                "--repo-path", str(api_repo), "--files", "src/api.py", "src/extra.py", "--json",
            )
            self.assertEqual(dl.returncode, 0, dl.stderr)
            dldata = json.loads(dl.stdout)
            self.assertEqual(dldata["repo"], "api")
            self.assertEqual([b["id"] for b in dldata["impacted_blueprints"]], ["BP-FEAT-AUTH-01"])
            self.assertEqual(dldata["impacted_requirements"], ["FRD-AUTH-01"])
            self.assertEqual(dldata["uncovered_files"], ["src/extra.py"])

            # init-ci --target github-multirepo
            ci = run_cli("init-ci", "--dir", str(fdir), "--target", "github-multirepo", "--repo-root", str(api_repo))
            self.assertEqual(ci.returncode, 0, ci.stderr)
            self.assertTrue((api_repo / ".github" / "workflows" / "factorium-drift-multirepo.yml").is_file())

            # run-ci-drift.py --repo --repo-path --dry-run
            drift_py = SKILLS_DIR / "factorium-drift" / "scripts" / "run-ci-drift.py"
            dr = subprocess.run(
                [sys.executable, str(drift_py), "--dir", str(fdir), "--repo", "api", "--repo-path", str(api_repo), "--files", "src/api.py", "--dry-run"],
                capture_output=True, text=True, check=False, env=env,
            )
            self.assertEqual(dr.returncode, 0, dr.stdout + dr.stderr)
            drdata = json.loads(dr.stdout)
            self.assertEqual(drdata["impacted_blueprints"], ["BP-FEAT-AUTH-01"])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_yaml_block_scalars_flow_dicts_and_skill_descriptions(self) -> None:
        doc = (
            "name: demo-skill\n"
            "description: >\n"
            "  Line one of the folded\n"
            "  description block.\n"
            "\n"
            "  Second paragraph.\n"
            "notes: |-\n"
            "  keep line 1\n"
            "  keep line 2\n"
            "code_links: [{path: \"src/a.py\", lines: \"1-5\"}, {path: \"src/b.py\", lines: \"2\"}]\n"
            "trailing: ok\n"
        )
        parsed = factorium.parse_yaml(doc)
        self.assertEqual(parsed["name"], "demo-skill")
        self.assertIn("Line one of the folded description block.", parsed["description"])
        self.assertIn("Second paragraph.", parsed["description"])
        self.assertEqual(parsed["notes"], "keep line 1\nkeep line 2")
        self.assertEqual(parsed["code_links"], [
            {"path": "src/a.py", "lines": "1-5"},
            {"path": "src/b.py", "lines": "2"},
        ])
        self.assertEqual(parsed["trailing"], "ok")

        for sd in sorted(p for p in SKILLS_DIR.iterdir() if p.is_dir()):
            fm, _, err = factorium.split_frontmatter((sd / "SKILL.md").read_text(encoding="utf-8"))
            self.assertIsNone(err, sd.name)
            self.assertIsInstance(fm.get("description"), str, sd.name)
            self.assertGreaterEqual(len(fm["description"].strip()), 20, sd.name)

    def test_demo_check_code_links_and_bounds_warning(self) -> None:
        res = run_cli("validate", "--dir", str(DEMO_FDIR), "--check-code-links", "--json")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        data = json.loads(res.stdout)
        self.assertEqual(data["errors"], [])
        self.assertEqual(data["warnings"], [])

        tmp = Path(tempfile.mkdtemp(prefix="factorium_bounds_"))
        try:
            shutil.copytree(DEMO_FDIR.parent, tmp / "proj")
            bp = tmp / "proj" / ".factorium" / "blueprints" / "containers" / "api-server.md"
            bp.write_text(bp.read_text(encoding="utf-8").replace("lines: 1-45", "lines: 1-999"), encoding="utf-8")
            bres = run_cli("validate", "--dir", str(tmp / "proj" / ".factorium"), "--check-code-links", "--json")
            self.assertEqual(bres.returncode, 0, bres.stdout + bres.stderr)
            bdata = json.loads(bres.stdout)
            self.assertEqual(bdata["errors"], [])
            self.assertTrue(any("out of bounds" in w for w in bdata["warnings"]))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_ci_templates_have_driftbot_guards_and_pr_comments(self) -> None:
        tmpl_dir = SKILLS_DIR / "factorium-drift" / "templates"
        for name in ("factorium-drift.yml", "factorium-drift-multirepo.yml"):
            text = (tmpl_dir / name).read_text(encoding="utf-8")
            self.assertIn("author_association", text, name)
            self.assertIn("gh pr view", text, name)
            self.assertIn("gh pr comment", text, name)

    def test_doctor_subcommand_single_and_multirepo(self) -> None:
        res = run_cli("doctor", "--json", "--dir", str(DEMO_FDIR))
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        data = json.loads(res.stdout)
        self.assertTrue(data["python_ok"])
        self.assertTrue(data["factorium_exists"])
        self.assertEqual(data["validation"]["errors"], [])

        tmp = Path(tempfile.mkdtemp(prefix="factorium_doc_"))
        try:
            fdir = tmp / "ctrl" / ".factorium"
            svc = tmp / "svc"
            svc.mkdir(parents=True)
            self.assertEqual(run_cli("init", "--dir", str(fdir), "--name", "DocMulti").returncode, 0)
            cfg = fdir / "config.yaml"
            cfg.write_text(cfg.read_text(encoding="utf-8") + "\nrepositories:\n  - id: svc\n    path: ../svc\n", encoding="utf-8")
            mres = run_cli("doctor", "--json", "--dir", str(fdir))
            self.assertEqual(mres.returncode, 0, mres.stdout + mres.stderr)
            mdata = json.loads(mres.stdout)
            self.assertEqual(len(mdata["repositories"]), 1)
            self.assertEqual(mdata["repositories"][0]["id"], "svc")
            self.assertTrue(mdata["repositories"][0]["exists"])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_tests_module_ac_coverage_and_diff_links(self) -> None:
        st = run_cli("status", "--json", "--dir", str(DEMO_FDIR))
        self.assertEqual(st.returncode, 0, st.stderr)
        sdata = json.loads(st.stdout)
        self.assertEqual(sdata["tests"]["total"], 3)
        self.assertEqual(sdata["tests"]["ac_coverage_pct"], 100)

        ls = run_cli("list", "tests", "--json", "--dir", str(DEMO_FDIR))
        self.assertEqual(ls.returncode, 0, ls.stderr)
        self.assertEqual(len(json.loads(ls.stdout)), 3)

        dl = run_cli("diff-links", "--files", "src/webhooks/stripe.ts", "--json", "--dir", str(DEMO_FDIR))
        self.assertEqual(dl.returncode, 0, dl.stderr)
        dldata = json.loads(dl.stdout)
        self.assertIn("TC-001", dldata["impacted_tests"])

        tmp = Path(tempfile.mkdtemp(prefix="factorium_tests_cov_"))
        try:
            shutil.copytree(DEMO_FDIR.parent, tmp / "proj")
            tc1 = tmp / "proj" / ".factorium" / "tests" / "TC-001-stripe-webhook-idempotency.md"
            tc1.unlink()
            vres = run_cli("validate", "--dir", str(tmp / "proj" / ".factorium"), "--json")
            self.assertEqual(vres.returncode, 0, vres.stdout)
            vdata = json.loads(vres.stdout)
            self.assertTrue(any("Uncovered active acceptance criteria" in w for w in vdata["warnings"]))

            nid = run_cli("next-id", "TC", "--bump", "--dir", str(tmp / "proj" / ".factorium"))
            self.assertEqual(nid.returncode, 0, nid.stderr)
            self.assertEqual(nid.stdout.strip(), "TC-004")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_mission_control_rollup(self) -> None:
        tmp = Path(tempfile.mkdtemp(prefix="factorium_mission_"))
        try:
            shutil.copytree(DEMO_FDIR, tmp / ".factorium")
            fdir = tmp / ".factorium"
            (fdir / "work-orders" / "WO-000-mission-billing.md").write_text(
                "---\nid: WO-000\ntitle: Billing Mission\nstatus: in_progress\npriority: high\ntype: build\nphase: 1\nparent: null\nblocked_by: []\nlabels:\n  - mission\nrequirements:\n  - FRD-INV\nblueprints:\n  - BP-FEAT-INV\n---\n\n"
                "## Summary\nMission\n## In Scope\nCoordinate\n## Out of Scope\nNone\n## Related Requirements\nFRD-INV\n## Relevant Blueprint References\nBP-FEAT-INV\n",
                encoding="utf-8",
            )
            wo1 = fdir / "work-orders" / "WO-001-invoice-crud-api.md"
            wo1.write_text(wo1.read_text(encoding="utf-8").replace("parent: null", "parent: WO-000"), encoding="utf-8")
            wo2 = fdir / "work-orders" / "WO-002-stripe-webhook-processor.md"
            wo2.write_text(wo2.read_text(encoding="utf-8").replace("parent: null", "parent: WO-000"), encoding="utf-8")

            st = json.loads(run_cli("status", "--json", "--dir", str(fdir)).stdout)
            self.assertEqual(len(st["missions"]), 1)
            m = st["missions"][0]
            self.assertEqual(m["id"], "WO-000")
            self.assertEqual(m["total_children"], 2)
            self.assertEqual(m["completed_children"], 1)
            self.assertEqual(m["progress_pct"], 50)

            ls = json.loads(run_cli("list", "missions", "--json", "--dir", str(fdir)).stdout)
            self.assertEqual(ls[0]["id"], "WO-000")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_draft_release_notes(self) -> None:
        tmp = Path(tempfile.mkdtemp(prefix="factorium_rel_"))
        try:
            shutil.copytree(DEMO_FDIR, tmp / ".factorium")
            res = run_cli("draft-release-notes", "--version", "v0.2.0", "--write", "--dir", str(tmp / ".factorium"))
            self.assertEqual(res.returncode, 0, res.stderr)
            out_file = tmp / ".factorium" / "knowledge-base" / "release-notes" / "v0.2.0.md"
            self.assertTrue(out_file.is_file())
            text = out_file.read_text(encoding="utf-8")
            self.assertIn("WO-001", text)
            self.assertIn("KB-REL-V0-2-0", text)
            self.assertEqual(run_cli("validate", "--dir", str(tmp / ".factorium")).returncode, 0)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_pi_package_manifest_and_extension(self) -> None:
        pkg = json.loads((REPO_ROOT / "package.json").read_text(encoding="utf-8"))
        self.assertIn("pi-package", pkg.get("keywords", []))
        pi_cfg = pkg.get("pi", {})
        self.assertTrue(pi_cfg.get("skills"))
        self.assertTrue(pi_cfg.get("extensions"))
        for rel in pi_cfg["skills"]:
            self.assertTrue((REPO_ROOT / rel).is_dir(), f"Missing pi skill dir: {rel}")
        for rel in pi_cfg["extensions"]:
            ext_path = REPO_ROOT / rel
            self.assertTrue(ext_path.is_file(), f"Missing pi extension: {rel}")
            ext_text = ext_path.read_text(encoding="utf-8")
            self.assertIn("export default function", ext_text)
            for cmd in ("factorium-init", "factorium-status", "factorium-validate", "factorium-doctor", "factorium-diff"):
                self.assertIn(f'"{cmd}"', ext_text)
            self.assertIn("requireWorkspace", ext_text)
            for imp in re.findall(r'from\s+["\']([^"\']+)["\']', ext_text):
                self.assertTrue(imp.startswith("node:"), f"Unexpected non-stdlib import in Pi extension: {imp}")

    def test_uninitialized_workspace_returns_clean_error_no_traceback(self) -> None:
        tmp = Path(tempfile.mkdtemp(prefix="factorium_uninit_"))
        try:
            missing_dir = tmp / ".factorium"
            res = run_cli("status", "--dir", str(missing_dir))
            self.assertNotEqual(res.returncode, 0)
            self.assertNotIn("Traceback", res.stdout + res.stderr)
            self.assertIn("Error: Missing config.yaml", res.stderr)

            jres = run_cli("status", "--json", "--dir", str(missing_dir))
            self.assertNotEqual(jres.returncode, 0)
            self.assertNotIn("Traceback", jres.stdout + jres.stderr)
            self.assertIn("Missing config.yaml", json.loads(jres.stdout)["error"])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_custom_dir_discovery_via_env_and_pointer_file(self) -> None:
        tmp = Path(tempfile.mkdtemp(prefix="factorium_custom_dir_"))
        try:
            custom_a = tmp / "codex" / "engineering"
            custom_b = tmp / "alt-ws"
            custom_c = tmp / "flag-ws"
            self.assertEqual(run_cli("init", "--dir", str(custom_a), "--name", "PointerWS").returncode, 0)
            self.assertEqual(run_cli("init", "--dir", str(custom_b), "--name", "EnvWS").returncode, 0)
            self.assertEqual(run_cli("init", "--dir", str(custom_c), "--name", "FlagWS").returncode, 0)

            (tmp / ".factorium.yaml").write_text("dir: codex/engineering\n", encoding="utf-8")
            nested = tmp / "packages" / "sub"
            nested.mkdir(parents=True)

            # 1. Pointer file discovered from repo root and nested subdir
            for wd in (tmp, nested):
                res = subprocess.run(
                    [sys.executable, str(CLI_PATH), "status", "--json"],
                    cwd=str(wd),
                    capture_output=True,
                    text=True,
                    env={k: v for k, v in os.environ.items() if k != "FACTORIUM_DIR"},
                )
                self.assertEqual(res.returncode, 0, res.stderr)
                self.assertEqual(json.loads(res.stdout)["project"], "PointerWS")

            # 2. FACTORIUM_DIR overrides .factorium.yaml
            env_with_dir = {**os.environ, "FACTORIUM_DIR": str(custom_b)}
            res_env = subprocess.run(
                [sys.executable, str(CLI_PATH), "status", "--json"],
                cwd=str(tmp),
                capture_output=True,
                text=True,
                env=env_with_dir,
            )
            self.assertEqual(res_env.returncode, 0, res_env.stderr)
            self.assertEqual(json.loads(res_env.stdout)["project"], "EnvWS")

            # 3. --dir overrides FACTORIUM_DIR
            res_flag = subprocess.run(
                [sys.executable, str(CLI_PATH), "status", "--json", "--dir", str(custom_c)],
                cwd=str(tmp),
                capture_output=True,
                text=True,
                env=env_with_dir,
            )
            self.assertEqual(res_flag.returncode, 0, res_flag.stderr)
            self.assertEqual(json.loads(res_flag.stdout)["project"], "FlagWS")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
