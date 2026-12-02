#!/usr/bin/env python3
"""Provider- and harness-agnostic CI drift review dispatcher (stdlib only).

Supports:
  - Direct API (zero npm/CLI install): OpenAI-compatible, OpenAI, Anthropic, Gemini
  - Agent CLIs: claude, codex, gemini, pi
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
FACTORIUM_CLI = SCRIPT_DIR.parent.parent / "factorium" / "scripts" / "factorium.py"
if str(FACTORIUM_CLI.parent) not in sys.path:
    sys.path.insert(0, str(FACTORIUM_CLI.parent))

import factorium  # noqa: E402


def detect_provider(env: Optional[Dict[str, str]] = None) -> Tuple[str, str]:
    """Return (provider_id, mode) where mode is 'cli' | 'api' | 'none'."""
    e = env if env is not None else os.environ
    harness = (e.get("FACTORIUM_AI_HARNESS") or "auto").strip().lower()

    has_custom = bool(e.get("FACTORIUM_LLM_API_KEY"))
    has_openai = bool(e.get("OPENAI_API_KEY"))
    has_anthropic = bool(e.get("ANTHROPIC_API_KEY"))
    has_gemini = bool(e.get("GEMINI_API_KEY"))

    if harness == "api" or (harness == "auto" and has_custom):
        if has_custom:
            return ("openai-compatible", "api")
        if has_openai:
            return ("openai", "api")
        if has_anthropic:
            return ("anthropic", "api")
        if has_gemini:
            return ("gemini", "api")
        return ("none", "none")

    if harness == "codex":
        return ("codex", "cli") if has_openai else ("none", "none")
    if harness == "claude":
        return ("claude", "cli") if has_anthropic else ("none", "none")
    if harness == "gemini":
        if not has_gemini:
            return ("none", "none")
        return ("gemini", "cli") if shutil.which("gemini") else ("gemini", "api")
    if harness == "pi":
        return ("pi", "cli")

    # auto resolution
    if has_openai:
        return ("codex", "cli") if shutil.which("codex") else ("openai", "api")
    if has_anthropic:
        return ("claude", "cli") if shutil.which("claude") else ("anthropic", "api")
    if has_gemini:
        return ("gemini", "cli") if shutil.which("gemini") else ("gemini", "api")
    return ("none", "none")


def _http_post_json(url: str, headers: Dict[str, str], payload: Dict[str, Any]) -> Dict[str, Any]:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", **headers},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=90) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _build_scoped_prompt(
    fdir: Path,
    base: str,
    files: Optional[List[str]],
    repo: Optional[str] = None,
    repo_path: Optional[str] = None,
) -> Tuple[str, Dict[str, Any]]:
    dl_args = [sys.executable, str(FACTORIUM_CLI), "diff-links", "--dir", str(fdir), "--base", base, "--json"]
    if files:
        dl_args.extend(["--files", *files])
    if repo:
        dl_args.extend(["--repo", repo])
    if repo_path:
        dl_args.extend(["--repo-path", repo_path])
    res = subprocess.run(dl_args, capture_output=True, text=True, check=True)
    diff_info = json.loads(res.stdout)

    ws = factorium.collect_workspace(fdir)
    bp_map = {d["fm"].get("id"): d for d in ws["blueprints"] if d["fm"].get("id")}
    frd_map = {d["fm"].get("id"): d for d in ws["feature_docs"] if d["fm"].get("id")}

    context_parts: List[str] = []
    for bp in diff_info.get("impacted_blueprints", []):
        bid = bp["id"]
        if bid in bp_map:
            context_parts.append(f"### Blueprint {bid}\n{bp_map[bid]['path'].read_text(encoding='utf-8')}")
    for fid in diff_info.get("impacted_requirements", []):
        if fid in frd_map:
            context_parts.append(f"### Requirement {fid}\n{frd_map[fid]['path'].read_text(encoding='utf-8')}")

    std_path = fdir / "knowledge-base" / "standards" / "architecture-standards.md"
    if std_path.is_file():
        context_parts.append(f"### Architecture Standards\n{std_path.read_text(encoding='utf-8')}")

    diff_cwd = Path(repo_path).resolve() if repo_path else fdir.parent
    if not repo_path and repo:
        repos = factorium.resolve_repositories(fdir, ws["config"])
        if repo in repos and repos[repo]["exists"] and repos[repo]["path"]:
            diff_cwd = repos[repo]["path"]

    git_diff = ""
    if not files:
        gd = subprocess.run(["git", "diff", f"{base}...HEAD"], cwd=str(diff_cwd), capture_output=True, text=True, check=False)
        if gd.returncode == 0:
            git_diff = gd.stdout[:24000]

    prompt = (
        "You are Factorium Drift Auditor. Review ONLY the changed code against the impacted Blueprints, "
        "Requirements, and Architecture Standards below.\n"
        "Rules:\n"
        "- Report ONLY contradictions or broken contracts (never flag unbuilt future-phase features).\n"
        "- Read-only: do not propose file edits; output concise Markdown findings (or state 'No drift found.').\n\n"
        f"Changed files: {', '.join(diff_info.get('changed_files', []))}\n"
        f"Uncovered files: {', '.join(diff_info.get('uncovered_files', []))}\n\n"
        + "\n\n".join(context_parts)[:60000]
        + (f"\n\n### Git Diff (truncated)\n```diff\n{git_diff}\n```\n" if git_diff else "")
    )
    return prompt, diff_info


def _invoke_provider(provider: str, mode: str, prompt: str, workdir: Path) -> str:
    if mode == "cli":
        if provider == "claude":
            r = subprocess.run(
                ["claude", "-p", "--permission-mode", "plan"],
                input=prompt, cwd=str(workdir), capture_output=True, text=True, check=True, timeout=180,
            )
            return r.stdout
        if provider == "codex":
            r = subprocess.run(
                ["codex", "exec", "--sandbox", "read-only", "-"],
                input=prompt, cwd=str(workdir), capture_output=True, text=True, check=True, timeout=180,
            )
            return r.stdout
        if provider == "gemini":
            r = subprocess.run(
                ["gemini", "-p", "Audit the diff and specs provided on stdin."],
                input=prompt, cwd=str(workdir), capture_output=True, text=True, check=True, timeout=180,
            )
            return r.stdout
        if provider == "pi":
            r = subprocess.run(
                ["pi", "-p", prompt],
                cwd=str(workdir), capture_output=True, text=True, check=True, timeout=180,
            )
            return r.stdout

    if provider in ("openai-compatible", "openai"):
        base_url = (os.environ.get("FACTORIUM_LLM_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
        api_key = os.environ.get("FACTORIUM_LLM_API_KEY") or os.environ.get("OPENAI_API_KEY", "")
        model = os.environ.get("FACTORIUM_LLM_MODEL") or "gpt-4.1-mini"
        body: Dict[str, Any] = {"model": model, "messages": [{"role": "user", "content": prompt}]}
        is_reasoning = any(model.lower().startswith(p) for p in ("o1", "o3", "o4", "gpt-5"))
        if os.environ.get("FACTORIUM_LLM_TEMPERATURE"):
            body["temperature"] = float(os.environ["FACTORIUM_LLM_TEMPERATURE"])
        elif not is_reasoning:
            body["temperature"] = 0.1
        data = _http_post_json(
            f"{base_url}/chat/completions",
            {"Authorization": f"Bearer {api_key}"},
            body,
        )
        return data["choices"][0]["message"]["content"]

    if provider == "anthropic":
        api_key = os.environ.get("ANTHROPIC_API_KEY", "")
        model = os.environ.get("FACTORIUM_LLM_MODEL") or "claude-sonnet-4-5"
        data = _http_post_json(
            "https://api.anthropic.com/v1/messages",
            {"x-api-key": api_key, "anthropic-version": "2023-06-01"},
            {"model": model, "max_tokens": 2048, "messages": [{"role": "user", "content": prompt}]},
        )
        return "\n".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")

    if provider == "gemini":
        api_key = os.environ.get("GEMINI_API_KEY", "")
        model = os.environ.get("FACTORIUM_LLM_MODEL") or "gemini-2.5-flash"
        data = _http_post_json(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            {"x-goog-api-key": api_key},
            {"contents": [{"parts": [{"text": prompt}]}]},
        )
        return data["candidates"][0]["content"]["parts"][0]["text"]

    raise RuntimeError(f"Unsupported provider/mode: {provider}/{mode}")


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(description="Provider-agnostic Factorium CI drift review")
    p.add_argument("--dir", default=".factorium", help="Target .factorium directory")
    p.add_argument("--base", default="origin/main", help="Git base ref")
    p.add_argument("--files", nargs="+", help="Explicit changed files")
    p.add_argument("--repo", help="Declared repository ID in config.yaml (for multi-repo control-plane workspaces)")
    p.add_argument("--repo-path", help="Local path to the repository checkout (overrides config.yaml)")
    p.add_argument("--out", help="Output Markdown path")
    p.add_argument("--dry-run", action="store_true", help="Print detected provider and prompt stats without calling LLM")
    args = p.parse_args(argv)

    fdir = factorium.resolve_factorium_dir(args.dir)
    provider, mode = detect_provider()

    if args.dry_run:
        prompt, diff_info = _build_scoped_prompt(fdir, args.base, args.files, repo=args.repo, repo_path=args.repo_path)
        print(json.dumps({
            "provider": provider,
            "mode": mode,
            "impacted_blueprints": [b["id"] for b in diff_info.get("impacted_blueprints", [])],
            "prompt_chars": len(prompt),
        }))
        return 0

    if provider == "none":
        print("No AI provider key configured; skipping AI drift review.")
        return 0

    prompt, _ = _build_scoped_prompt(fdir, args.base, args.files, repo=args.repo, repo_path=args.repo_path)
    invoke_workdir = Path(args.repo_path).resolve() if args.repo_path else fdir.parent
    if not args.repo_path and args.repo:
        repos = factorium.resolve_repositories(fdir, factorium.load_config(fdir))
        if args.repo in repos and repos[args.repo]["exists"] and repos[args.repo]["path"]:
            invoke_workdir = repos[args.repo]["path"]
    output = _invoke_provider(provider, mode, prompt, invoke_workdir)
    if args.out:
        Path(args.out).write_text(output, encoding="utf-8")
        print(f"Wrote drift review ({provider}/{mode}) to {args.out}")
    else:
        print(output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
