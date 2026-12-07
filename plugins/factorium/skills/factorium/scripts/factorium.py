#!/usr/bin/env python3
"""Factorium CLI — zero-dependency local-first Software Factory manager.

Python 3.9+ standard library only. Manages `.factorium/` workspaces:
init, next-id, status, list, validate, doctor, init-wo, update-wo-context, export, diff-links, init-ci.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


# ---------------------------------------------------------------------------
# Mini YAML Parser & Serializer (stdlib-only)
# ---------------------------------------------------------------------------

def _strip_comment(line: str) -> str:
    in_quote: Optional[str] = None
    escaped = False
    for i, ch in enumerate(line):
        if escaped:
            escaped = False
            continue
        if ch == "\\" and in_quote == '"':
            escaped = True
            continue
        if ch in ('"', "'"):
            if in_quote is None:
                in_quote = ch
            elif in_quote == ch:
                in_quote = None
        elif ch == "#" and in_quote is None:
            if i == 0 or line[i - 1].isspace():
                return line[:i].rstrip()
    return line.rstrip()


def _split_inline_list(inner: str) -> List[str]:
    items: List[str] = []
    cur: List[str] = []
    in_quote: Optional[str] = None
    escaped = False
    depth = 0
    for ch in inner:
        if escaped:
            cur.append(ch)
            escaped = False
            continue
        if ch == "\\" and in_quote == '"':
            cur.append(ch)
            escaped = True
            continue
        if ch in ('"', "'"):
            if in_quote is None:
                in_quote = ch
            elif in_quote == ch:
                in_quote = None
            cur.append(ch)
        elif in_quote is None and ch in ("{", "["):
            depth += 1
            cur.append(ch)
        elif in_quote is None and ch in ("}", "]"):
            depth = max(0, depth - 1)
            cur.append(ch)
        elif ch == "," and in_quote is None and depth == 0:
            token = "".join(cur).strip()
            if token:
                items.append(token)
            cur = []
        else:
            cur.append(ch)
    tail = "".join(cur).strip()
    if tail:
        items.append(tail)
    return items


def _parse_scalar(raw: str) -> Any:
    s = raw.strip()
    if s == "" or s in ("null", "Null", "NULL", "~"):
        return None
    if s in ("true", "True", "TRUE"):
        return True
    if s in ("false", "False", "FALSE"):
        return False
    if (s.startswith('"') and s.endswith('"')) or (s.startswith("'") and s.endswith("'")):
        if len(s) >= 2:
            inner = s[1:-1]
            if s.startswith('"'):
                inner = inner.replace('\\"', '"').replace("\\\\", "\\")
            else:
                inner = inner.replace("''", "'")
            return inner
    if s.startswith("[") and s.endswith("]"):
        inner = s[1:-1].strip()
        if not inner:
            return []
        return [_parse_scalar(x) for x in _split_inline_list(inner)]
    if s.startswith("{") and s.endswith("}"):
        inner = s[1:-1].strip()
        if not inner:
            return {}
        out: Dict[str, Any] = {}
        for part in _split_inline_list(inner):
            dk, dv = _split_key_val(part)
            if dk is not None:
                out[dk] = _parse_scalar(dv or "")
        return out
    if re.fullmatch(r"-?\d+", s):
        return int(s)
    if re.fullmatch(r"-?\d+\.\d+", s):
        return float(s)
    return s


def _split_key_val(text: str) -> Tuple[Optional[str], Optional[str]]:
    in_quote: Optional[str] = None
    escaped = False
    for i, ch in enumerate(text):
        if escaped:
            escaped = False
            continue
        if ch == "\\" and in_quote == '"':
            escaped = True
            continue
        if ch in ('"', "'"):
            if in_quote is None:
                in_quote = ch
            elif in_quote == ch:
                in_quote = None
        elif ch == ":" and in_quote is None:
            if i + 1 == len(text) or text[i + 1].isspace():
                k = text[:i].strip().strip('"').strip("'")
                v = text[i + 1 :].strip()
                return k, v
    return None, None


def _fold_block_lines(block_lines: List[str], style: str) -> str:
    if style == "|":
        return "\n".join(block_lines)
    # Folded style (>): join consecutive non-indented non-empty lines with spaces
    out: List[str] = []
    para: List[str] = []

    def flush_para() -> None:
        if para:
            out.append(" ".join(para))
            para.clear()

    for ln in block_lines:
        if ln == "":
            flush_para()
            out.append("")
        elif ln.startswith(" ") or ln.startswith("\t"):
            flush_para()
            out.append(ln)
        else:
            para.append(ln)
    flush_para()
    return "\n".join(out)


def parse_yaml(text: str) -> Any:
    """Parse a clean indentation-based subset of YAML into Python objects."""
    raw_lines = text.splitlines()
    tokens: List[Tuple[int, str, int]] = []
    for raw_idx, raw in enumerate(raw_lines):
        cleaned = _strip_comment(raw)
        if not cleaned.strip():
            continue
        indent = len(cleaned) - len(cleaned.lstrip(" "))
        tokens.append((indent, cleaned.strip(), raw_idx))

    if not tokens:
        return {}

    def consume_block_scalar(after_raw_idx: int, key_indent: int, indicator: str, token_idx: int) -> Tuple[str, int]:
        style = indicator[0]
        chomp = indicator[1:]
        collected: List[str] = []
        r_idx = after_raw_idx + 1
        while r_idx < len(raw_lines):
            raw = raw_lines[r_idx]
            if raw.strip() == "":
                collected.append("")
                r_idx += 1
                continue
            cur_indent = len(raw) - len(raw.lstrip(" "))
            if cur_indent <= key_indent:
                break
            collected.append(raw)
            r_idx += 1

        trailing_blanks = 0
        while collected and collected[-1] == "":
            collected.pop()
            trailing_blanks += 1

        non_empty_indents = [len(ln) - len(ln.lstrip(" ")) for ln in collected if ln != ""]
        block_indent = min(non_empty_indents) if non_empty_indents else 0
        dedented = [ln[block_indent:] if ln != "" else "" for ln in collected]
        body = _fold_block_lines(dedented, style)
        if body:
            if chomp == "-":
                pass
            elif chomp == "+":
                body = body + "\n" * (1 + trailing_blanks)
            else:
                body = body + "\n"
        elif chomp == "+" and trailing_blanks:
            body = "\n" * trailing_blanks

        while token_idx < len(tokens) and tokens[token_idx][2] < r_idx:
            token_idx += 1
        return body, token_idx

    def parse_block(idx: int, min_indent: int) -> Tuple[Any, int]:
        if idx >= len(tokens):
            return {}, idx
        indent, content, _ = tokens[idx]
        if content.startswith("- ") or content == "-":
            return parse_list(idx, indent)
        return parse_dict(idx, indent)

    def parse_dict(idx: int, base_indent: int) -> Tuple[Dict[str, Any], int]:
        result: Dict[str, Any] = {}
        while idx < len(tokens):
            indent, content, raw_idx = tokens[idx]
            if indent < base_indent or content.startswith("- ") or content == "-":
                break
            if indent > base_indent:
                break
            key, val_str = _split_key_val(content)
            if key is None:
                idx += 1
                continue
            if val_str in ("|", ">", "|-", ">-", "|+", ">+"):
                result[key], idx = consume_block_scalar(raw_idx, indent, val_str, idx + 1)
            elif val_str == "" or val_str is None:
                if idx + 1 < len(tokens) and tokens[idx + 1][0] > indent:
                    child, idx = parse_block(idx + 1, tokens[idx + 1][0])
                    result[key] = child
                elif idx + 1 < len(tokens) and tokens[idx + 1][0] == indent and (
                    tokens[idx + 1][1].startswith("- ") or tokens[idx + 1][1] == "-"
                ):
                    child, idx = parse_list(idx + 1, indent)
                    result[key] = child
                else:
                    result[key] = None
                    idx += 1
            else:
                result[key] = _parse_scalar(val_str)
                idx += 1
        return result, idx

    def parse_list(idx: int, base_indent: int) -> Tuple[List[Any], int]:
        items: List[Any] = []
        while idx < len(tokens):
            indent, content, raw_idx = tokens[idx]
            if indent < base_indent or not (content.startswith("- ") or content == "-"):
                break
            if indent > base_indent:
                break
            after = content[1:].strip()
            if after == "":
                if idx + 1 < len(tokens) and tokens[idx + 1][0] > indent:
                    child, idx = parse_block(idx + 1, tokens[idx + 1][0])
                    items.append(child)
                else:
                    items.append(None)
                    idx += 1
            else:
                k, v = _split_key_val(after)
                if k is not None:
                    item_dict: Dict[str, Any] = {}
                    item_indent = indent + 2
                    if v in ("|", ">", "|-", ">-", "|+", ">+"):
                        item_dict[k], idx = consume_block_scalar(raw_idx, item_indent, v, idx + 1)
                    elif v == "" or v is None:
                        if idx + 1 < len(tokens) and tokens[idx + 1][0] > item_indent:
                            child, idx = parse_block(idx + 1, tokens[idx + 1][0])
                            item_dict[k] = child
                        else:
                            item_dict[k] = None
                            idx += 1
                    else:
                        item_dict[k] = _parse_scalar(v)
                        idx += 1
                    while idx < len(tokens) and tokens[idx][0] >= item_indent and not tokens[idx][1].startswith("- "):
                        sub_dict, idx = parse_dict(idx, tokens[idx][0])
                        item_dict.update(sub_dict)
                    items.append(item_dict)
                else:
                    items.append(_parse_scalar(after))
                    idx += 1
        return items, idx

    parsed, _ = parse_block(0, tokens[0][0])
    return parsed


def _format_scalar(val: Any) -> str:
    if val is None:
        return "null"
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, (int, float)):
        return str(val)
    s = str(val)
    if s == "" or any(ch in s for ch in (":", "#", '"', "'", "[", "]", "{", "}", "\n")) or s.strip() != s:
        escaped = s.replace("\\", "\\\\").replace('"', '\\"')
        return f'"{escaped}"'
    return s


def dump_yaml(data: Any, indent: int = 0) -> str:
    pad = " " * indent
    lines: List[str] = []
    if isinstance(data, dict):
        for k, v in data.items():
            if isinstance(v, dict):
                if not v:
                    lines.append(f"{pad}{k}: {{}}")
                else:
                    lines.append(f"{pad}{k}:")
                    lines.append(dump_yaml(v, indent + 2))
            elif isinstance(v, list):
                if not v:
                    lines.append(f"{pad}{k}: []")
                elif all(not isinstance(x, (dict, list)) for x in v):
                    lines.append(f"{pad}{k}:")
                    for x in v:
                        lines.append(f"{pad}  - {_format_scalar(x)}")
                else:
                    lines.append(f"{pad}{k}:")
                    lines.append(dump_yaml(v, indent + 2))
            else:
                lines.append(f"{pad}{k}: {_format_scalar(v)}")
    elif isinstance(data, list):
        for item in data:
            if isinstance(item, dict):
                keys = list(item.keys())
                if not keys:
                    lines.append(f"{pad}- {{}}")
                    continue
                first_k = keys[0]
                first_v = item[first_k]
                if isinstance(first_v, (dict, list)) and first_v:
                    lines.append(f"{pad}- {first_k}:")
                    lines.append(dump_yaml(first_v, indent + 4))
                else:
                    lines.append(f"{pad}- {first_k}: {_format_scalar(first_v)}")
                for k in keys[1:]:
                    v = item[k]
                    if isinstance(v, (dict, list)) and v:
                        lines.append(f"{pad}  {k}:")
                        lines.append(dump_yaml(v, indent + 4))
                    else:
                        lines.append(f"{pad}  {k}: {_format_scalar(v)}")
            else:
                lines.append(f"{pad}- {_format_scalar(item)}")
    return "\n".join(lines)


def split_frontmatter(text: str) -> Tuple[Optional[Dict[str, Any]], str, Optional[str]]:
    """Return (frontmatter_dict, body, error_message)."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None, text, None
    end_idx: Optional[int] = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end_idx = i
            break
    if end_idx is None:
        return None, text, "Unclosed YAML frontmatter delimiter '---'"
    fm_text = "\n".join(lines[1:end_idx])
    body = "\n".join(lines[end_idx + 1 :])
    try:
        parsed = parse_yaml(fm_text)
        if not isinstance(parsed, dict):
            return None, body, "Frontmatter must be a YAML mapping"
        return parsed, body, None
    except Exception as exc:
        return None, body, f"YAML parse error: {exc}"


# ---------------------------------------------------------------------------
# Helpers & Constants
# ---------------------------------------------------------------------------

VALID_PRIORITIES = {"no_priority", "urgent", "high", "medium", "low"}
VALID_WO_TYPES = {"build", "fix", "requirements", "blueprint", "knowledge_base", "other"}
VALID_FB_STATUSES = {"to_process", "processed", "ignored"}
VALID_THEME_STATUSES = {"unresolved", "planned", "declined", "resolved"}
VALID_THEME_TYPES = {"bug", "feature", "enhancement", "other"}
VALID_TEST_TYPES = {"unit", "integration", "e2e", "security", "performance"}
VALID_TEST_STATUSES = {"draft", "ready", "passing", "failing", "skipped"}
VALID_LABEL_COLORS = {"gray", "brown", "orange", "yellow", "green", "blue", "purple", "pink", "red"}

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPT_DIR.parent
SKILLS_PARENT = SKILL_ROOT.parent

if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
import work_stores  # noqa: E402
from work_stores import TrackerError  # noqa: E402


def _work_store(fdir: Path, cfg: Optional[Dict[str, Any]] = None) -> work_stores.WorkStore:
    return work_stores.get_work_store(fdir, cfg if cfg is not None else load_config(fdir), sys.modules[__name__])


def _rec_label(fdir: Path, rec: Dict[str, Any]) -> str:
    if rec.get("path"):
        try:
            return str(rec["path"].relative_to(fdir))
        except Exception:
            return str(rec["path"])
    return str(rec.get("ref") or rec["fm"].get("id") or "tracker")


def utc_now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def today_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")


def slugify(text: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "-", text.strip().lower()).strip("-")
    return s or "project"


def _read_pointer_file(candidate_root: Path) -> Optional[Path]:
    pointer = candidate_root / ".factorium.yaml"
    if not pointer.is_file():
        return None
    try:
        data = parse_yaml(pointer.read_text(encoding="utf-8"))
    except Exception:
        return None
    if not isinstance(data, dict):
        return None
    raw_dir = data.get("dir")
    if not isinstance(raw_dir, str) or not raw_dir.strip():
        return None
    target = Path(raw_dir.strip()).expanduser()
    if not target.is_absolute():
        target = candidate_root / target
    return target.resolve()


def resolve_factorium_dir(dir_arg: Optional[str]) -> Path:
    if dir_arg:
        return Path(dir_arg).expanduser().resolve()
    env_dir = os.environ.get("FACTORIUM_DIR", "").strip()
    if env_dir:
        p = Path(env_dir).expanduser()
        return p.resolve() if p.is_absolute() else (Path.cwd().resolve() / p).resolve()
    cur = Path.cwd().resolve()
    for candidate_root in [cur, *cur.parents]:
        pointed = _read_pointer_file(candidate_root)
        if pointed and pointed.is_dir():
            return pointed
        cand = candidate_root / ".factorium"
        if cand.is_dir():
            return cand
    return (cur / ".factorium").resolve()


def load_config(fdir: Path) -> Dict[str, Any]:
    cfg_path = fdir / "config.yaml"
    if not cfg_path.is_file():
        raise FileNotFoundError(f"Missing config.yaml at {cfg_path}. Run `factorium.py init` first.")
    data = parse_yaml(cfg_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Invalid config.yaml at {cfg_path}")
    return data


def save_config(fdir: Path, cfg: Dict[str, Any]) -> None:
    (fdir / "config.yaml").write_text(dump_yaml(cfg) + "\n", encoding="utf-8")


def valid_statuses_from_config(cfg: Dict[str, Any]) -> List[str]:
    statuses_map = cfg.get("statuses") or {}
    out: List[str] = []
    if isinstance(statuses_map, dict):
        for vals in statuses_map.values():
            if isinstance(vals, list):
                for v in vals:
                    if v is not None:
                        out.append(str(v))
    if not out:
        out = ["backlog", "blocked", "ready", "in_progress", "in_review", "completed", "canceled"]
    return out


def load_markdown_records(folder: Path, recursive: bool = True) -> List[Dict[str, Any]]:
    records: List[Dict[str, Any]] = []
    if not folder.is_dir():
        return records
    pattern = "**/*.md" if recursive else "*.md"
    for p in sorted(folder.glob(pattern)):
        if "execution" in p.parts:
            continue
        text = p.read_text(encoding="utf-8")
        fm, body, err = split_frontmatter(text)
        records.append({"path": p, "fm": fm or {}, "body": body, "fm_error": err})
    return records


def collect_workspace(fdir: Path, *, allow_offline: bool = False) -> Dict[str, Any]:
    cfg = load_config(fdir)
    store = _work_store(fdir, cfg)
    tracker_skipped: Optional[str] = None
    try:
        work = store.load()
    except TrackerError as exc:
        if not allow_offline or not store.is_tracker:
            raise
        tracker_skipped = str(exc)
        work = {"work_orders": [], "feedback_items": [], "themes": [], "phases": []}

    overview_docs = load_markdown_records(fdir / "requirements" / "overview")
    feature_docs = load_markdown_records(fdir / "requirements" / "features")
    bp_containers = load_markdown_records(fdir / "blueprints" / "containers")
    bp_components = load_markdown_records(fdir / "blueprints" / "components")
    bp_features = load_markdown_records(fdir / "blueprints" / "features")
    blueprints = bp_containers + bp_components + bp_features
    kb_docs = load_markdown_records(fdir / "knowledge-base")
    test_cases = load_markdown_records(fdir / "tests", recursive=False)
    reviews = load_markdown_records(fdir / "reviews", recursive=False)

    return {
        "config": cfg,
        "work_store": store,
        "tracker_skipped": tracker_skipped,
        "phases": work["phases"],
        "overview_docs": overview_docs,
        "feature_docs": feature_docs,
        "blueprints": blueprints,
        "bp_containers": bp_containers,
        "bp_components": bp_components,
        "bp_features": bp_features,
        "work_orders": work["work_orders"],
        "feedback_items": work["feedback_items"],
        "themes": work["themes"],
        "kb_docs": kb_docs,
        "test_cases": test_cases,
        "reviews": reviews,
    }


# ---------------------------------------------------------------------------
# Subcommand: init
# ---------------------------------------------------------------------------

OVERVIEW_STARTERS = [
    ("01-business-problem.md", "OVR-01", "Business Problem", "Describe the core pain points this product addresses and why they matter."),
    ("02-current-state.md", "OVR-02", "Current State", "Describe the status quo, existing workarounds, and limitations."),
    ("03-product-description.md", "OVR-03", "Product Description", "Explain what the product is and how its major parts fit together."),
    ("04-personas.md", "OVR-04", "Personas", "Define primary user roles, their goals, and what success looks like for them."),
    ("05-success-metrics.md", "OVR-05", "Success Metrics", "List the measurable KPIs and targets that define product success."),
    ("06-technical-requirements.md", "OVR-06", "Technical Requirements", "Capture non-functional constraints, security, compliance, and platform targets."),
]


def _build_work_store_cfg(
    provider: str,
    github_repo: Optional[str] = None,
    linear_team: Optional[str] = None,
    linear_phases_as: str = "projects",
    allow_email: bool = False,
) -> Dict[str, Any]:
    if provider == "github":
        if not github_repo or "/" not in github_repo:
            raise TrackerError("--github-repo owner/name is required when provider is github")
        return {
            "provider": "github",
            "github": {
                "repo": github_repo.strip(),
                "allow_email_in_issues": bool(allow_email),
            },
        }
    if provider == "linear":
        if not linear_team or not linear_team.strip():
            raise TrackerError("--linear-team KEY is required when provider is linear")
        return {
            "provider": "linear",
            "linear": {
                "team": linear_team.strip().upper(),
                "phases_as": linear_phases_as or "projects",
            },
        }
    return {"provider": "local"}


def cmd_init(args: argparse.Namespace) -> int:
    fdir = resolve_factorium_dir(args.dir)
    cfg_path = fdir / "config.yaml"
    if cfg_path.exists() and not args.force:
        print(f"Error: {cfg_path} already exists. Use --force to overwrite.", file=sys.stderr)
        return 1

    work_provider = getattr(args, "work_provider", "local") or "local"
    work_store_cfg: Optional[Dict[str, Any]] = None
    if work_provider != "local":
        work_store_cfg = _build_work_store_cfg(
            work_provider,
            github_repo=getattr(args, "github_repo", None),
            linear_team=getattr(args, "linear_team", None),
            linear_phases_as=getattr(args, "linear_phases_as", "projects") or "projects",
            allow_email=bool(getattr(args, "allow_email", False)),
        )

    project_name = args.name or fdir.parent.name or "Factorium Project"
    project_slug = slugify(project_name)
    created_at = utc_now_iso()
    today = today_iso()

    dirs = [
        fdir / "knowledge-base" / "meeting-transcripts",
        fdir / "knowledge-base" / "product-research",
        fdir / "knowledge-base" / "release-notes",
        fdir / "knowledge-base" / "topics",
        fdir / "knowledge-base" / "standards",
        fdir / "knowledge-base" / "assets",
        fdir / "requirements" / "overview",
        fdir / "requirements" / "features",
        fdir / "blueprints" / "containers",
        fdir / "blueprints" / "components",
        fdir / "blueprints" / "features",
        fdir / "tests",
        fdir / "reviews",
        fdir / "rules" / "custom-skills",
    ]
    if work_provider == "local":
        dirs.extend([
            fdir / "work-orders" / "execution",
            fdir / "feedback" / "inbox" / "attachments",
            fdir / "feedback" / "themes",
        ])
    for d in dirs:
        d.mkdir(parents=True, exist_ok=True)

    tmpl_dir = SKILL_ROOT / "templates"
    replacements = {
        "{{PROJECT_NAME}}": project_name,
        "{{PROJECT_SLUG}}": project_slug,
        "{{PROJECT_DESCRIPTION}}": f"Local-first Software Factory workspace for {project_name}.",
        "{{CREATED_AT}}": created_at,
        "{{TODAY}}": today,
    }

    def render_tmpl(name: str, fallback: str) -> str:
        tpath = tmpl_dir / name
        content = tpath.read_text(encoding="utf-8") if tpath.is_file() else fallback
        for k, v in replacements.items():
            content = content.replace(k, v)
        return content

    (fdir / "config.yaml").write_text(render_tmpl("config.yaml", ""), encoding="utf-8")
    if work_store_cfg is not None:
        cfg_data = load_config(fdir)
        cfg_data["stores"] = {"work": work_store_cfg}
        save_config(fdir, cfg_data)

    if work_provider == "local":
        (fdir / "work-orders" / "phases.yaml").write_text(render_tmpl("phases.yaml", ""), encoding="utf-8")

    agent_guide = render_tmpl("AGENT-GUIDE.md", "")
    if work_provider != "local":
        target_desc = work_store_cfg["github"]["repo"] if work_provider == "github" else work_store_cfg["linear"]["team"]
        agent_guide += f"\n## Active Work Store\n\n- **Work Orders, Execution Artifacts, Feedback & Themes:** `{work_provider}` (`{target_desc}`)\n"
    (fdir / "AGENT-GUIDE.md").write_text(agent_guide, encoding="utf-8")
    (fdir / "README.md").write_text(render_tmpl("README.md", ""), encoding="utf-8")

    (fdir / "rules" / "README.md").write_text(
        "# Project Rules & Overrides\n\n"
        "Place project-specific overrides here (e.g., `requirements-rules.md`, "
        "`blueprints-rules.md`, `work-orders-rules.md`, or `custom-skills/*.md`).\n"
        "Agents read these before authoring records in `.factorium/`.\n",
        encoding="utf-8",
    )

    for fname, oid, title, prompt in OVERVIEW_STARTERS:
        target = fdir / "requirements" / "overview" / fname
        if not target.exists() or args.force:
            target.write_text(
                f"---\nid: {oid}\ntype: overview\ntitle: {title}\nstatus: draft\nupdated_at: {today}\n---\n\n"
                f"# {title}\n\n_{prompt}_\n",
                encoding="utf-8",
            )

    print(f"Initialized .factorium workspace at {fdir} (work_provider={work_provider})")
    if work_provider != "local":
        if getattr(args, "apply_setup", False):
            store = _work_store(fdir)
            applied = store.apply_setup()
            for item in applied:
                print(f"  setup: {item}")
        else:
            print("Next: run `factorium.py work setup --apply` to create tracker labels/states if needed.")
    return 0


# ---------------------------------------------------------------------------
# Subcommand: next-id
# ---------------------------------------------------------------------------

def _max_num_from_files(folder: Path, prefix: str) -> int:
    max_n = 0
    if not folder.is_dir():
        return 0
    pat = re.compile(rf"^{re.escape(prefix)}-(\d+)\b")
    for p in folder.glob("*.md"):
        m = pat.match(p.stem)
        if m:
            max_n = max(max_n, int(m.group(1)))
        text = p.read_text(encoding="utf-8")
        fm, _, _ = split_frontmatter(text)
        if fm and isinstance(fm.get("id"), str):
            m2 = pat.match(fm["id"])
            if m2:
                max_n = max(max_n, int(m2.group(1)))
    return max_n


def cmd_next_id(args: argparse.Namespace) -> int:
    fdir = resolve_factorium_dir(args.dir)
    kind = args.kind.upper()

    if kind in ("WO", "FB", "THM"):
        cfg = load_config(fdir)
        prov = work_stores.provider_of(cfg)
        if prov != "local":
            print(
                f"Error: Work Orders, Feedback, and Themes are stored in '{prov}' which assigns native IDs. "
                "Use 'factorium.py work create ...' instead of next-id.",
                file=sys.stderr,
            )
            return 1

    if kind in ("WO", "FB", "THM", "TC"):
        cfg = load_config(fdir)
        counters = cfg.setdefault("counters", {})
        if kind == "WO":
            cur = max(int(counters.get("work_order") or 0), _max_num_from_files(fdir / "work-orders", "WO"))
            nxt = cur + 1
            if args.bump:
                counters["work_order"] = nxt
                save_config(fdir, cfg)
            print(f"WO-{nxt:03d}")
            return 0
        if kind == "FB":
            cur = max(int(counters.get("feedback") or 0), _max_num_from_files(fdir / "feedback" / "inbox", "FB"))
            nxt = cur + 1
            if args.bump:
                counters["feedback"] = nxt
                save_config(fdir, cfg)
            print(f"FB-{nxt:03d}")
            return 0
        if kind == "THM":
            cur = max(int(counters.get("theme") or 0), _max_num_from_files(fdir / "feedback" / "themes", "THM"))
            nxt = cur + 1
            if args.bump:
                counters["theme"] = nxt
                save_config(fdir, cfg)
            print(f"THM-{nxt:03d}")
            return 0
        if kind == "TC":
            cur = max(int(counters.get("test_case") or 0), _max_num_from_files(fdir / "tests", "TC"))
            nxt = cur + 1
            if args.bump:
                counters["test_case"] = nxt
                save_config(fdir, cfg)
            print(f"TC-{nxt:03d}")
            return 0

    if kind == "REQ":
        if not args.prefix:
            print("Error: --prefix is required for REQ (e.g. --prefix INV)", file=sys.stderr)
            return 1
        pref = args.prefix.upper()
        pat = re.compile(rf"\bREQ-{re.escape(pref)}-(\d+)\b")
        max_n = 0
        search_root = Path(args.file) if args.file else (fdir / "requirements" / "features")
        files = [search_root] if search_root.is_file() else list(search_root.glob("**/*.md"))
        for fp in files:
            if fp.is_file():
                for m in pat.finditer(fp.read_text(encoding="utf-8")):
                    max_n = max(max_n, int(m.group(1)))
        print(f"REQ-{pref}-{max_n + 1:03d}")
        return 0

    if kind == "ADR":
        if not args.file:
            print("Error: --file is required for ADR", file=sys.stderr)
            return 1
        fp = Path(args.file)
        max_n = 0
        if fp.is_file():
            for m in re.finditer(r"\bADR-(\d+)\b", fp.read_text(encoding="utf-8")):
                max_n = max(max_n, int(m.group(1)))
        print(f"ADR-{max_n + 1:03d}")
        return 0

    print(f"Unknown ID kind: {kind}", file=sys.stderr)
    return 1


# ---------------------------------------------------------------------------
# Subcommand: status (plus AC coverage & Mission Control helpers)
# ---------------------------------------------------------------------------

def _compute_ac_coverage(ws: Dict[str, Any]) -> Dict[str, Any]:
    ac_pat = re.compile(r"\bAC-[A-Z0-9-]+-\d+(?:\.\d+)?\b")
    all_acs: set = set()
    active_acs: set = set()
    for doc in ws["feature_docs"]:
        found = ac_pat.findall(doc["body"])
        all_acs.update(found)
        if doc["fm"].get("status") == "active":
            active_acs.update(found)

    covered_acs: set = set()
    for tc in ws.get("test_cases") or []:
        for ac in tc["fm"].get("acceptance_criteria") or []:
            covered_acs.add(str(ac).strip())

    uncovered_active = sorted(active_acs - covered_acs)
    covered_active = sorted(active_acs & covered_acs)
    pct = round((len(covered_active) / len(active_acs)) * 100) if active_acs else 100
    return {
        "all_acs": sorted(all_acs),
        "active_acs": sorted(active_acs),
        "covered_acs": sorted(covered_acs),
        "uncovered_active_acs": uncovered_active,
        "coverage_pct": pct,
    }


def compute_missions(ws: Dict[str, Any]) -> List[Dict[str, Any]]:
    wos = ws["work_orders"]
    wo_by_id = {str(d["fm"].get("id")): d for d in wos if d["fm"].get("id")}
    bp_by_id = {str(d["fm"].get("id")): d for d in ws["blueprints"] if d["fm"].get("id")}
    children_map: Dict[str, List[Dict[str, Any]]] = {wid: [] for wid in wo_by_id}
    for d in wos:
        parent = d["fm"].get("parent")
        if parent and str(parent) in children_map:
            children_map[str(parent)].append(d)

    missions: List[Dict[str, Any]] = []
    for wid in sorted(wo_by_id):
        d = wo_by_id[wid]
        fm = d["fm"]
        children = sorted(children_map.get(wid, []), key=lambda x: str(x["fm"].get("id", "")))
        labels = [str(x).lower() for x in (fm.get("labels") or [])]
        if not children and "mission" not in labels:
            continue

        completed = sum(1 for c in children if c["fm"].get("status") == "completed")
        in_prog = sum(1 for c in children if c["fm"].get("status") in ("in_progress", "in_review"))
        blocked_count = 0
        blockers: set = set()
        repos_set: set = set()

        for node in [d, *children]:
            nfm = node["fm"]
            if nfm.get("repo"):
                repos_set.add(str(nfm["repo"]))
            for bid in nfm.get("blueprints") or []:
                if bid in bp_by_id:
                    for cl in bp_by_id[bid]["fm"].get("code_links") or []:
                        if isinstance(cl, dict) and cl.get("repo"):
                            repos_set.add(str(cl["repo"]))

        for c in children:
            c_blk = [
                str(b) for b in (c["fm"].get("blocked_by") or [])
                if b in wo_by_id and wo_by_id[b]["fm"].get("status") != "completed"
            ]
            if c_blk:
                blocked_count += 1
                blockers.update(c_blk)

        total = len(children)
        pct = round((completed / total) * 100) if total else (100 if fm.get("status") == "completed" else 0)
        missions.append({
            "id": wid,
            "title": str(fm.get("title") or ""),
            "status": str(fm.get("status") or "backlog"),
            "phase": fm.get("phase"),
            "children": [str(c["fm"].get("id")) for c in children],
            "total_children": total,
            "completed_children": completed,
            "in_progress_children": in_prog,
            "blocked_children": blocked_count,
            "progress_pct": pct,
            "repos": sorted(repos_set),
            "critical_blockers": sorted(blockers),
        })
    return missions


def cmd_status(args: argparse.Namespace) -> int:
    fdir = resolve_factorium_dir(args.dir)
    ws = collect_workspace(fdir, allow_offline=True)
    cfg = ws["config"]
    store = ws["work_store"]
    proj = cfg.get("project") or {}

    req_count = 0
    for doc in ws["feature_docs"]:
        req_count += len(re.findall(r"^###\s+REQ-[A-Z0-9-]+-\d+", doc["body"], flags=re.MULTILINE))

    wo_by_status: Dict[str, int] = {}
    for wo in ws["work_orders"]:
        st = str(wo["fm"].get("status") or "unknown")
        wo_by_status[st] = wo_by_status.get(st, 0) + 1

    fb_by_status: Dict[str, int] = {}
    for fb in ws["feedback_items"]:
        st = str(fb["fm"].get("status") or "unknown")
        fb_by_status[st] = fb_by_status.get(st, 0) + 1

    thm_by_status: Dict[str, int] = {}
    for thm in ws["themes"]:
        st = str(thm["fm"].get("status") or "unknown")
        thm_by_status[st] = thm_by_status.get(st, 0) + 1

    tc_by_status: Dict[str, int] = {}
    for tc in ws.get("test_cases") or []:
        st = str(tc["fm"].get("status") or "unknown")
        tc_by_status[st] = tc_by_status.get(st, 0) + 1
    ac_cov = _compute_ac_coverage(ws)
    missions = compute_missions(ws)

    gf_flow: Dict[str, Any] = {
        "status": cfg.get("interview_status", "not_started"),
        "current_round": None,
        "scope": None,
    }
    ob_path = fdir / "onboarding-state.md"
    if ob_path.is_file():
        ob_fm, _, ob_err = split_frontmatter(ob_path.read_text(encoding="utf-8"))
        if ob_fm and not ob_err:
            gf_flow = {
                "status": ob_fm.get("status", gf_flow["status"]),
                "current_round": ob_fm.get("current_round"),
                "scope": ob_fm.get("scope"),
            }

    bf_flow: Dict[str, Any] = {
        "status": "not_started",
        "mode": None,
        "scope": None,
        "current_stage": None,
    }
    re_path = fdir / "reverse-engineering-state.md"
    if re_path.is_file():
        re_fm, _, re_err = split_frontmatter(re_path.read_text(encoding="utf-8"))
        if re_fm and not re_err:
            bf_flow = {
                "status": re_fm.get("status", "in_progress"),
                "mode": re_fm.get("mode"),
                "scope": re_fm.get("scope"),
                "current_stage": re_fm.get("current_stage"),
            }

    summary = {
        "project": proj.get("name", "Unknown"),
        "slug": proj.get("slug", ""),
        "interview_status": cfg.get("interview_status", "not_started"),
        "flows": {
            "greenfield": gf_flow,
            "brownfield": bf_flow,
        },
        "requirements": {
            "overview_docs": len(ws["overview_docs"]),
            "feature_docs": len(ws["feature_docs"]),
            "requirements_count": req_count,
        },
        "blueprints": {
            "containers": len(ws["bp_containers"]),
            "components": len(ws["bp_components"]),
            "features": len(ws["bp_features"]),
            "total": len(ws["blueprints"]),
        },
        "work_store": {
            "provider": store.provider,
            "target": store.describe(),
            "skipped": ws["tracker_skipped"],
        },
        "work_orders": {
            "total": len(ws["work_orders"]),
            "by_status": wo_by_status,
            "phases": len(ws["phases"]),
        },
        "feedback": {
            "items": len(ws["feedback_items"]),
            "items_by_status": fb_by_status,
            "themes": len(ws["themes"]),
            "themes_by_status": thm_by_status,
        },
        "knowledge_base_docs": len(ws["kb_docs"]),
        "tests": {
            "total": len(ws.get("test_cases") or []),
            "by_status": tc_by_status,
            "ac_total": len(ac_cov["active_acs"]),
            "ac_covered": len(ac_cov["active_acs"]) - len(ac_cov["uncovered_active_acs"]),
            "ac_coverage_pct": ac_cov["coverage_pct"],
            "uncovered_active_acs": ac_cov["uncovered_active_acs"],
        },
        "missions": missions,
        "reviews": len(ws["reviews"]),
    }

    if args.json:
        print(json.dumps(summary, indent=2))
        return 0

    print(f"Project: {summary['project']} ({summary['slug']})")
    print(f"Work Store: {store.describe()}")
    if ws["tracker_skipped"]:
        print(f"WARN: tracker unreachable ({ws['tracker_skipped']})")
    print(f"Flows: greenfield={gf_flow['status']} | brownfield={bf_flow['status']}")
    print(f"Requirements: {summary['requirements']['overview_docs']} overview, {summary['requirements']['feature_docs']} feature docs ({req_count} REQ-* items)")
    print(f"Blueprints: {summary['blueprints']['total']} total ({summary['blueprints']['containers']} containers, {summary['blueprints']['components']} components, {summary['blueprints']['features']} features)")
    print(f"Work Orders: {summary['work_orders']['total']} total across {summary['work_orders']['phases']} phase(s) -> {wo_by_status}")
    if missions:
        print(f"Missions: {len(missions)} rollup(s) -> " + ", ".join(f"{m['id']} ({m['completed_children']}/{m['total_children']})" for m in missions))
    print(f"Tests: {summary['tests']['total']} case(s) {tc_by_status} | AC coverage: {summary['tests']['ac_covered']}/{summary['tests']['ac_total']} ({summary['tests']['ac_coverage_pct']}%)")
    print(f"Feedback: {summary['feedback']['items']} items {fb_by_status} | {summary['feedback']['themes']} themes {thm_by_status}")
    print(f"Knowledge Base: {summary['knowledge_base_docs']} docs | Reviews: {summary['reviews']} reports")
    return 0


# ---------------------------------------------------------------------------
# Subcommand: list
# ---------------------------------------------------------------------------

def cmd_list(args: argparse.Namespace) -> int:
    fdir = resolve_factorium_dir(args.dir)
    ws = collect_workspace(fdir)
    mod = args.module

    rows: List[Dict[str, Any]] = []
    if mod == "requirements":
        for d in ws["overview_docs"] + ws["feature_docs"]:
            fm = d["fm"]
            if args.type and fm.get("type") != args.type:
                continue
            if args.status and fm.get("status") != args.status:
                continue
            rows.append({"id": fm.get("id"), "type": fm.get("type"), "status": fm.get("status"), "title": fm.get("title"), "file": str(d["path"].relative_to(fdir))})
    elif mod == "blueprints":
        for d in ws["blueprints"]:
            fm = d["fm"]
            if args.category and fm.get("category") != args.category:
                continue
            rows.append({"id": fm.get("id"), "category": fm.get("category"), "feature_req": fm.get("feature_req") or "", "title": fm.get("title"), "file": str(d["path"].relative_to(fdir))})
    elif mod == "work-orders":
        for d in ws["work_orders"]:
            fm = d["fm"]
            if args.status and fm.get("status") != args.status:
                continue
            if args.phase is not None and str(fm.get("phase")) != str(args.phase):
                continue
            if args.priority and fm.get("priority") != args.priority:
                continue
            if args.type and fm.get("type") != args.type:
                continue
            if args.label and args.label not in (fm.get("labels") or []):
                continue
            rows.append({"id": fm.get("id"), "status": fm.get("status"), "priority": fm.get("priority"), "phase": fm.get("phase"), "assignee": fm.get("assignee") or "", "title": fm.get("title")})
    elif mod == "feedback":
        for d in ws["feedback_items"]:
            fm = d["fm"]
            if args.status and fm.get("status") != args.status:
                continue
            if args.label and args.label not in (fm.get("labels") or []):
                continue
            rows.append({"id": fm.get("id"), "status": fm.get("status"), "end_user": fm.get("end_user_email") or fm.get("end_user_ref") or "", "themes": ",".join(fm.get("themes") or []), "title": fm.get("title")})
    elif mod == "themes":
        for d in ws["themes"]:
            fm = d["fm"]
            if args.status and fm.get("status") != args.status:
                continue
            if args.priority and fm.get("priority") != args.priority:
                continue
            if args.type and fm.get("type") != args.type:
                continue
            rows.append({"id": fm.get("id"), "status": fm.get("status"), "type": fm.get("type"), "priority": fm.get("priority"), "feature": fm.get("feature_req") or "", "title": fm.get("title")})
    elif mod == "kb":
        for d in ws["kb_docs"]:
            fm = d["fm"]
            if args.category and fm.get("category") != args.category:
                continue
            rows.append({"id": fm.get("id"), "category": fm.get("category"), "date": fm.get("date") or "", "title": fm.get("title"), "file": str(d["path"].relative_to(fdir))})
    elif mod == "tests":
        for d in ws.get("test_cases") or []:
            fm = d["fm"]
            if args.status and fm.get("status") != args.status:
                continue
            if args.type and fm.get("type") != args.type:
                continue
            rows.append({
                "id": fm.get("id"),
                "type": fm.get("type"),
                "status": fm.get("status"),
                "ac_count": len(fm.get("acceptance_criteria") or []),
                "title": fm.get("title"),
                "file": str(d["path"].relative_to(fdir)),
            })
    elif mod == "missions":
        for m in compute_missions(ws):
            if args.status and m["status"] != args.status:
                continue
            rows.append({
                "id": m["id"],
                "status": m["status"],
                "progress": f"{m['completed_children']}/{m['total_children']} ({m['progress_pct']}%)",
                "blocked": m["blocked_children"],
                "repos": ",".join(m["repos"]) or "-",
                "title": m["title"],
            })

    if args.json:
        print(json.dumps(rows, indent=2))
        return 0

    if not rows:
        print("(no matching records)")
        return 0

    cols = list(rows[0].keys())
    widths = {c: max(len(c), max(len(str(r.get(c, ""))) for r in rows)) for c in cols}
    header = " | ".join(c.ljust(widths[c]) for c in cols)
    sep = "-+-".join("-" * widths[c] for c in cols)
    print(header)
    print(sep)
    for r in rows:
        print(" | ".join(str(r.get(c, "")).ljust(widths[c]) for c in cols))
    return 0


# ---------------------------------------------------------------------------
# Subcommand: validate
# ---------------------------------------------------------------------------

def _check_repo_links(
    rel: Path,
    owner_id: str,
    field_name: str,
    links: Any,
    repo_root: Path,
    repos: Dict[str, Dict[str, Any]],
    errors: List[str],
    warnings: List[str],
) -> None:
    for cl in links or []:
        if not isinstance(cl, dict) or not cl.get("path"):
            continue
        cl_repo = cl.get("repo")
        target: Optional[Path] = None
        label = str(cl["path"])
        if cl_repo:
            repo_id = str(cl_repo).strip()
            label = f"{repo_id}:{cl['path']}"
            if repo_id not in repos:
                errors.append(f"{rel} ({owner_id}): {field_name} references unknown repo '{repo_id}'")
            elif not repos[repo_id]["exists"]:
                warnings.append(
                    f"{rel} ({owner_id}): {field_name} repo '{repo_id}' is not cloned locally "
                    f"(skipped path check for '{cl['path']}')"
                )
            else:
                cand = repos[repo_id]["path"] / str(cl["path"])
                if not cand.is_file():
                    errors.append(f"{rel} ({owner_id}): Broken {field_name} path '{label}'")
                else:
                    target = cand
        else:
            cand = repo_root / str(cl["path"])
            if not cand.is_file():
                errors.append(f"{rel} ({owner_id}): Broken {field_name} path '{label}'")
            else:
                target = cand

        if target is not None and cl.get("lines") is not None and str(cl.get("lines")).strip() != "":
            lines_spec = str(cl["lines"]).strip()
            lm = re.fullmatch(r"(\d+)(?:-(\d+))?", lines_spec)
            if not lm:
                warnings.append(f"{rel} ({owner_id}): Malformed {field_name} lines '{lines_spec}' on '{label}'")
            else:
                start_ln = int(lm.group(1))
                end_ln = int(lm.group(2) or lm.group(1))
                total_lines = len(target.read_text(encoding="utf-8", errors="replace").splitlines())
                if start_ln < 1 or end_ln < start_ln or end_ln > total_lines:
                    warnings.append(
                        f"{rel} ({owner_id}): {field_name} lines '{lines_spec}' out of bounds for '{label}' ({total_lines} lines)"
                    )


def validate_workspace(fdir: Path, check_code_links: bool = False, strict: bool = False) -> Tuple[List[str], List[str]]:
    errors: List[str] = []
    warnings: List[str] = []

    try:
        ws = collect_workspace(fdir, allow_offline=True)
    except Exception as exc:
        return [str(exc)], []

    cfg = ws["config"]
    store = ws["work_store"]
    tracker_skipped = ws["tracker_skipped"]
    if tracker_skipped:
        if strict:
            errors.append(f"Tracker unreachable (--strict): {tracker_skipped}")
        else:
            warnings.append(f"Tracker checks SKIPPED ({tracker_skipped})")
    valid_statuses = set(store.valid_wo_statuses())

    valid_flow_statuses = {"not_started", "in_progress", "paused", "completed"}
    for state_name in ("onboarding-state.md", "reverse-engineering-state.md"):
        sp = fdir / state_name
        if sp.is_file():
            sfm, _, serr = split_frontmatter(sp.read_text(encoding="utf-8"))
            if serr:
                errors.append(f"{state_name}: {serr}")
            elif not sfm:
                errors.append(f"{state_name}: Missing YAML frontmatter")
            elif sfm.get("status") not in valid_flow_statuses:
                errors.append(f"{state_name}: Invalid status '{sfm.get('status')}'")

    all_docs = (
        ws["overview_docs"]
        + ws["feature_docs"]
        + ws["blueprints"]
        + ws["work_orders"]
        + ws["feedback_items"]
        + ws["themes"]
        + ws["kb_docs"]
        + (ws.get("test_cases") or [])
    )

    seen_ids: Dict[str, str] = {}
    for d in all_docs:
        rel = _rec_label(fdir, d)
        if d["fm_error"]:
            errors.append(f"{rel}: {d['fm_error']}")
            continue
        if not d["fm"]:
            errors.append(f"{rel}: Missing YAML frontmatter")
            continue
        eid = d["fm"].get("id")
        if not eid:
            errors.append(f"{rel}: Missing frontmatter 'id'")
        elif eid in seen_ids:
            errors.append(f"{rel}: Duplicate id '{eid}' (already defined in {seen_ids[eid]})")
        else:
            seen_ids[str(eid)] = rel

    frd_by_id = {str(d["fm"].get("id")): d for d in ws["feature_docs"] if d["fm"].get("id")}
    bp_by_id = {str(d["fm"].get("id")): d for d in ws["blueprints"] if d["fm"].get("id")}
    wo_by_id = {str(d["fm"].get("id")): d for d in ws["work_orders"] if d["fm"].get("id")}
    fb_by_id = {str(d["fm"].get("id")): d for d in ws["feedback_items"] if d["fm"].get("id")}
    thm_by_id = {str(d["fm"].get("id")): d for d in ws["themes"] if d["fm"].get("id")}
    tc_by_id = {str(d["fm"].get("id")): d for d in (ws.get("test_cases") or []) if d["fm"].get("id")}

    # Collect REQ-* and AC-* IDs across FRDs
    req_ids_set = set()
    ac_ids_set = set()
    active_ac_ids_set = set()
    for frd_id, d in frd_by_id.items():
        fm = d["fm"]
        rel = d["path"].relative_to(fdir)
        bp_id = fm.get("blueprint")
        if not bp_id or bp_id not in bp_by_id:
            errors.append(f"{rel} ({frd_id}): Missing or unknown paired Feature Blueprint '{bp_id}'")
        else:
            bp_fm = bp_by_id[bp_id]["fm"]
            if bp_fm.get("category") != "feature":
                errors.append(f"{rel} ({frd_id}): Linked blueprint '{bp_id}' is category '{bp_fm.get('category')}', expected 'feature'")
            if bp_fm.get("feature_req") != frd_id:
                errors.append(f"{rel} ({frd_id}): Paired blueprint '{bp_id}' has feature_req='{bp_fm.get('feature_req')}', expected '{frd_id}'")

        reqs_in_doc = re.findall(r"\bREQ-[A-Z0-9-]+-\d+\b", d["body"])
        req_ids_set.update(reqs_in_doc)
        acs_in_doc = re.findall(r"\bAC-[A-Z0-9-]+-\d+(?:\.\d+)?\b", d["body"])
        ac_ids_set.update(acs_in_doc)
        if fm.get("status") == "active":
            active_ac_ids_set.update(acs_in_doc)
        if fm.get("status") == "active" and not reqs_in_doc:
            warnings.append(f"{rel} ({frd_id}): Active FRD contains no REQ-[PREFIX]-NNN items")

    # Blueprint checks
    declared_components = set()
    for d in bp_by_id.values():
        for block in re.findall(r"```component\s*\n(.*?)```", d["body"], flags=re.S):
            m = re.search(r"^name:\s*([A-Za-z0-9_]+)", block, flags=re.MULTILINE)
            if m:
                declared_components.add(m.group(1))

    repo_root = fdir.parent
    repos = resolve_repositories(fdir, ws["config"])
    for bp_id, d in bp_by_id.items():
        fm = d["fm"]
        rel = d["path"].relative_to(fdir)
        if fm.get("category") == "feature":
            freq = fm.get("feature_req")
            if not freq or freq not in frd_by_id:
                errors.append(f"{rel} ({bp_id}): Feature Blueprint missing valid 'feature_req' ('{freq}')")
        if check_code_links:
            _check_repo_links(rel, bp_id, "code_link", fm.get("code_links"), repo_root, repos, errors, warnings)

        # Warn on unresolved `#ComponentName` mentions outside non-component fenced blocks
        cleaned_body = re.sub(r"```(?!component\b)[^\n]*\n.*?```", "", d["body"], flags=re.S)
        for comp in sorted(set(re.findall(r"`#([A-Z][A-Za-z0-9_]+)`", cleaned_body))):
            if comp not in declared_components:
                warnings.append(f"{rel} ({bp_id}): Unresolved component mention '#{comp}' (not declared in any ```component block)")

    # Work Order checks
    required_wo_sections = ("## Summary", "## In Scope", "## Out of Scope", "## Related Requirements", "## Relevant Blueprint References")
    for wo_id, d in wo_by_id.items():
        fm = d["fm"]
        rel = _rec_label(fdir, d)
        st = fm.get("status")
        if st not in valid_statuses:
            errors.append(f"{rel} ({wo_id}): Invalid status '{st}'")
        pr = fm.get("priority")
        if pr and pr not in VALID_PRIORITIES:
            errors.append(f"{rel} ({wo_id}): Invalid priority '{pr}'")
        wt = fm.get("type")
        if wt and wt not in VALID_WO_TYPES:
            errors.append(f"{rel} ({wo_id}): Invalid type '{wt}'")

        missing_secs = [sec for sec in required_wo_sections if not re.search(rf"^{re.escape(sec)}\b", d["body"], flags=re.MULTILINE)]
        if missing_secs:
            warnings.append(f"{rel} ({wo_id}): Missing mandatory section(s): {', '.join(missing_secs)}")

        for r in fm.get("requirements") or []:
            if r not in frd_by_id and r not in req_ids_set:
                errors.append(f"{rel} ({wo_id}): Unknown requirement reference '{r}'")
        for b in fm.get("blueprints") or []:
            if b not in bp_by_id:
                errors.append(f"{rel} ({wo_id}): Unknown blueprint reference '{b}'")
        for fb in fm.get("feedback") or []:
            if fb not in fb_by_id:
                errors.append(f"{rel} ({wo_id}): Unknown feedback reference '{fb}'")
        for thm in fm.get("themes") or []:
            if thm not in thm_by_id:
                errors.append(f"{rel} ({wo_id}): Unknown theme reference '{thm}'")
        parent = fm.get("parent")
        if parent and parent not in wo_by_id:
            errors.append(f"{rel} ({wo_id}): Unknown parent work order '{parent}'")
        for blk in fm.get("blocked_by") or []:
            if blk not in wo_by_id:
                errors.append(f"{rel} ({wo_id}): Unknown blocked_by work order '{blk}'")

        # Execution gate check
        if st in ("in_review", "completed"):
            if not store.is_tracker:
                exec_dir = fdir / "work-orders" / "execution" / wo_id
                chk = exec_dir / "checklist.md"
                rlog = exec_dir / "review-log.md"
                if chk.is_file():
                    unchecked = re.findall(r"^\s*-\s+\[\s\]\s+.+$", chk.read_text(encoding="utf-8"), flags=re.MULTILINE)
                    if unchecked:
                        errors.append(f"{rel} ({wo_id}): Status is '{st}' but execution checklist has {len(unchecked)} unchecked item(s)")
                if rlog.is_file():
                    if "APPROVED" not in rlog.read_text(encoding="utf-8"):
                        errors.append(f"{rel} ({wo_id}): Status is '{st}' but review-log.md does not contain APPROVED verdict")
            else:
                chk_text = store.get_artifact(wo_id, "checklist")
                reviews = store.list_reviews(wo_id)
                if chk_text is not None:
                    unchecked = re.findall(r"^\s*-\s+\[\s\]\s+.+$", chk_text, flags=re.MULTILINE)
                    if unchecked:
                        errors.append(f"{rel} ({wo_id}): Status is '{st}' but execution checklist has {len(unchecked)} unchecked item(s)")
                if store.has_execution(wo_id) or chk_text is not None or reviews:
                    if not reviews or (work_stores.review_verdict(reviews[-1]) != "APPROVED" and "APPROVED" not in reviews[-1]):
                        errors.append(f"{rel} ({wo_id}): Status is '{st}' but no APPROVED review comment found")

    # Cycle detection on blocked_by and parent
    def check_cycle(field: str) -> None:
        state: Dict[str, int] = {}  # 0=visiting, 1=done

        def dfs(node: str, stack: List[str]) -> Optional[List[str]]:
            state[node] = 0
            fm = wo_by_id[node]["fm"]
            nbrs = fm.get(field) or []
            if isinstance(nbrs, str):
                nbrs = [nbrs]
            for nxt in nbrs:
                if nxt not in wo_by_id:
                    continue
                if state.get(nxt) == 0:
                    return stack + [nxt]
                if nxt not in state:
                    res = dfs(nxt, stack + [nxt])
                    if res:
                        return res
            state[node] = 1
            return None

        for wid in wo_by_id:
            if wid not in state:
                cyc = dfs(wid, [wid])
                if cyc:
                    errors.append(f"Cycle detected in work order '{field}': {' -> '.join(cyc)}")
                    break

    check_cycle("blocked_by")
    check_cycle("parent")

    # Feedback & Theme checks
    for fb_id, d in fb_by_id.items():
        fm = d["fm"]
        rel = _rec_label(fdir, d)
        if fm.get("status") not in VALID_FB_STATUSES:
            errors.append(f"{rel} ({fb_id}): Invalid feedback status '{fm.get('status')}'")
        for thm in fm.get("themes") or []:
            if thm not in thm_by_id:
                errors.append(f"{rel} ({fb_id}): Unknown theme reference '{thm}'")
        for wid in fm.get("work_orders") or []:
            if wid not in wo_by_id:
                errors.append(f"{rel} ({fb_id}): Unknown work order reference '{wid}'")

    for thm_id, d in thm_by_id.items():
        fm = d["fm"]
        rel = _rec_label(fdir, d)
        if fm.get("status") not in VALID_THEME_STATUSES:
            errors.append(f"{rel} ({thm_id}): Invalid theme status '{fm.get('status')}'")
        if fm.get("type") not in VALID_THEME_TYPES:
            errors.append(f"{rel} ({thm_id}): Invalid theme type '{fm.get('type')}'")
        if fm.get("priority") and fm.get("priority") not in VALID_PRIORITIES:
            errors.append(f"{rel} ({thm_id}): Invalid theme priority '{fm.get('priority')}'")
        freq = fm.get("feature_req")
        if freq and freq not in frd_by_id:
            errors.append(f"{rel} ({thm_id}): Unknown feature_req '{freq}'")
        for fb in fm.get("feedback_items") or []:
            if fb not in fb_by_id:
                errors.append(f"{rel} ({thm_id}): Unknown feedback_item '{fb}'")
        for wid in fm.get("work_orders") or []:
            if wid not in wo_by_id:
                errors.append(f"{rel} ({thm_id}): Unknown work_order '{wid}'")

    # Test Case checks
    covered_acs: set = set()
    for tc_id, d in tc_by_id.items():
        fm = d["fm"]
        rel = d["path"].relative_to(fdir)
        if fm.get("status") not in VALID_TEST_STATUSES:
            errors.append(f"{rel} ({tc_id}): Invalid test status '{fm.get('status')}'")
        if fm.get("type") not in VALID_TEST_TYPES:
            errors.append(f"{rel} ({tc_id}): Invalid test type '{fm.get('type')}'")
        for r in fm.get("requirements") or []:
            if r not in frd_by_id and r not in req_ids_set:
                errors.append(f"{rel} ({tc_id}): Unknown requirement reference '{r}'")
        for ac in fm.get("acceptance_criteria") or []:
            acs = str(ac).strip()
            covered_acs.add(acs)
            if acs not in ac_ids_set:
                errors.append(f"{rel} ({tc_id}): Unknown acceptance_criteria '{acs}'")
        for b in fm.get("blueprints") or []:
            if b not in bp_by_id:
                errors.append(f"{rel} ({tc_id}): Unknown blueprint reference '{b}'")
        for wid in fm.get("work_orders") or []:
            if not tracker_skipped and wid not in wo_by_id:
                errors.append(f"{rel} ({tc_id}): Unknown work_order reference '{wid}'")
        if check_code_links:
            _check_repo_links(rel, tc_id, "test_link", fm.get("test_links"), repo_root, repos, errors, warnings)

    if tc_by_id and active_ac_ids_set:
        uncovered_acs = sorted(active_ac_ids_set - covered_acs)
        if uncovered_acs:
            warnings.append(f"tests/: Uncovered active acceptance criteria: {', '.join(uncovered_acs)}")

    # Tracker doc-mention check
    if store.is_tracker and not tracker_skipped:
        all_tracker_ids = set(wo_by_id) | set(fb_by_id) | set(thm_by_id)
        doc_groups = ws["overview_docs"] + ws["feature_docs"] + ws["blueprints"] + ws["kb_docs"] + (ws.get("test_cases") or [])
        for d in doc_groups:
            rel = _rec_label(fdir, d)
            cleaned = re.sub(r"```.*?```", "", d["body"], flags=re.S)
            if store.provider == "github":
                for m in re.findall(r"(?<![A-Za-z0-9_])@#(\d+)\b", cleaned):
                    ref = f"#{m}"
                    if ref not in all_tracker_ids:
                        errors.append(f"{rel}: Unknown tracker mention '@{ref}'")
            elif store.provider == "linear":
                pat = rf"(?<![A-Za-z0-9_])@({re.escape(store.team_key)}-\d+)\b"
                for m in re.findall(pat, cleaned):
                    if m not in all_tracker_ids:
                        errors.append(f"{rel}: Unknown tracker mention '@{m}'")

    return errors, warnings


def cmd_validate(args: argparse.Namespace) -> int:
    fdir = resolve_factorium_dir(args.dir)
    errors, warnings = validate_workspace(
        fdir,
        check_code_links=args.check_code_links,
        strict=bool(getattr(args, "strict", False)),
    )
    if args.json:
        print(json.dumps({"valid": len(errors) == 0, "errors": errors, "warnings": warnings}, indent=2))
    else:
        for w in warnings:
            print(f"WARN: {w}")
        for e in errors:
            print(f"ERROR: {e}", file=sys.stderr)
        print(f"Validation {'PASSED' if not errors else 'FAILED'}: {len(errors)} error(s), {len(warnings)} warning(s)")
    return 0 if not errors else 1


# ---------------------------------------------------------------------------
# Subcommands: init-wo & update-wo-context
# ---------------------------------------------------------------------------

def _find_wo_title(store: work_stores.WorkStore, wo_id: str) -> str:
    rec = store.get(wo_id)
    if rec:
        return str(rec["fm"].get("title") or wo_id)
    return wo_id


def cmd_init_wo(args: argparse.Namespace) -> int:
    fdir = resolve_factorium_dir(args.dir)
    store = _work_store(fdir)
    wo_id = store.normalize_ref(args.work_order_id)
    wo_title = args.title or _find_wo_title(store, wo_id)
    exec_tmpl_dir = SKILLS_PARENT / "factorium-execute" / "templates"

    now = utc_now_iso()
    subs = {
        "{{WORK_ORDER_LABEL}}": wo_id,
        "{{WORK_ORDER_NUMBER}}": wo_id,
        "{{WORK_ORDER_TITLE}}": wo_title,
        "{{WORK_ORDER_ID}}": wo_id,
        "{{INITIALIZED_AT}}": now,
    }

    def render_exec_tmpl(tmpl_name: str, out_name: str) -> str:
        tpath = exec_tmpl_dir / tmpl_name
        if tpath.is_file():
            content = tpath.read_text(encoding="utf-8")
        else:
            content = f"# {out_name}: {wo_id}\n\nInitialized at {now}\n"
        for k, v in subs.items():
            content = content.replace(k, v)
        return content

    if not store.is_tracker:
        exec_dir = fdir / "work-orders" / "execution" / wo_id
        files_map = [
            ("checklist.md", "checklist.md"),
            ("context.md", "context.md"),
            ("implementation-plan.md", "implementation-plan.md"),
            ("review-log.md", "review-log.md"),
        ]
        for _, out_name in files_map:
            if (exec_dir / out_name).exists():
                print(f"Error: {exec_dir / out_name} already exists. Refusing to overwrite.", file=sys.stderr)
                return 1
        exec_dir.mkdir(parents=True, exist_ok=True)
        for tmpl_name, out_name in files_map:
            (exec_dir / out_name).write_text(render_exec_tmpl(tmpl_name, out_name), encoding="utf-8")
        print(f"Initialized execution directory: {exec_dir}")
        return 0

    if store.has_execution(wo_id):
        print(f"Error: execution artifacts already exist for {wo_id} ({store.describe()}). Refusing to overwrite.", file=sys.stderr)
        return 1

    store.put_artifact(wo_id, "checklist", render_exec_tmpl("checklist.md", "checklist.md"))
    store.put_artifact(wo_id, "context", render_exec_tmpl("context.md", "context.md"))
    store.put_artifact(wo_id, "plan", render_exec_tmpl("implementation-plan.md", "implementation-plan.md"))
    print(f"Initialized execution artifacts for {wo_id} ({store.describe()})")
    return 0


def cmd_update_wo_context(args: argparse.Namespace) -> int:
    fdir = resolve_factorium_dir(args.dir)
    store = _work_store(fdir)
    wo_id = store.normalize_ref(args.work_order_id)
    wo_title = args.title or _find_wo_title(store, wo_id)
    now = utc_now_iso()

    def fmt_items(items: List[str]) -> List[str]:
        out = []
        for raw in items:
            if "|" not in raw:
                raise ValueError(f"Expected 'Title|ID' format, got: {raw}")
            t, i = raw.split("|", 1)
            out.append(f"- {t.strip()} (`{i.strip()}`)")
        return out

    existing_text = store.get_artifact(wo_id, "context")
    if args.reset or existing_text is None:
        lines = [
            f"# Work Order Entity Index: {wo_id}",
            "",
            f"**Initialized At (UTC):** {now}",
            f"**Current Status:** {args.status or ''}",
            "",
            "## Work Order",
            "",
            f"- {wo_id}: {wo_title} (`{wo_id}`)",
            "",
            "## Requirements",
            "",
            *(fmt_items(args.requirement or []) or ["- _None recorded yet_"]),
            "",
            "## Blueprints",
            "",
            *(fmt_items(args.blueprint or []) or ["- _None recorded yet_"]),
            "",
            "## Referenced Blueprints",
            "",
            "Blueprints reached through `@…` mentions and `#Component` references.",
            "",
            *(fmt_items(args.referenced_blueprint or []) or ["- _None recorded yet_"]),
            "",
            "## Delivery",
            "",
            f"- Branch: {args.branch or ''}",
            f"- Pull Request URL: {args.pr or ''}",
            "",
        ]
        new_text = "\n".join(lines)
        store.put_artifact(wo_id, "context", new_text)
        print(f"Context index written: {wo_id} ({store.describe()})")
        return 0

    text = existing_text
    if args.status:
        text = re.sub(r"^\*\*Current Status:\*\*.*$", f"**Current Status:** {args.status}", text, flags=re.MULTILINE)
    if args.branch:
        text = re.sub(r"^- Branch:.*$", f"- Branch: {args.branch}", text, flags=re.MULTILINE)
    if args.pr:
        text = re.sub(r"^- Pull Request URL:.*$", f"- Pull Request URL: {args.pr}", text, flags=re.MULTILINE)

    def append_to_section(src: str, heading: str, new_lines: List[str]) -> str:
        if not new_lines:
            return src
        src = src.replace("- _None recorded yet_\n", "")
        src = re.sub(r"^- \{\{.*?\}\}\s*\(`\{\{.*?\}\}`\)\n?", "", src, flags=re.MULTILINE)
        lines_list = src.splitlines()
        out_lines: List[str] = []
        in_sec = False
        inserted = False
        existing_set = set(lines_list)
        to_add = [ln for ln in new_lines if ln not in existing_set]
        for ln in lines_list:
            if ln.strip() == f"## {heading}":
                in_sec = True
                out_lines.append(ln)
                continue
            if in_sec and ln.startswith("## "):
                if to_add and not inserted:
                    if out_lines and out_lines[-1] != "":
                        out_lines.append("")
                    out_lines.extend(to_add)
                    out_lines.append("")
                    inserted = True
                in_sec = False
            out_lines.append(ln)
        if in_sec and to_add and not inserted:
            out_lines.extend(to_add)
        return "\n".join(out_lines) + "\n"

    text = append_to_section(text, "Requirements", fmt_items(args.requirement or []))
    text = append_to_section(text, "Blueprints", fmt_items(args.blueprint or []))
    text = append_to_section(text, "Referenced Blueprints", fmt_items(args.referenced_blueprint or []))
    store.put_artifact(wo_id, "context", text)
    print(f"Context index updated: {wo_id} ({store.describe()})")
    return 0


# ---------------------------------------------------------------------------
# Subcommand: export
# ---------------------------------------------------------------------------

def cmd_export(args: argparse.Namespace) -> int:
    fdir = resolve_factorium_dir(args.dir)
    ws = collect_workspace(fdir)
    proj_name = (ws["config"].get("project") or {}).get("name", "Factorium Project")

    sections: List[Tuple[str, str]] = []
    if args.scope in ("requirements", "all"):
        for d in ws["overview_docs"] + ws["feature_docs"]:
            sections.append((f"{d['fm'].get('id', '')}: {d['fm'].get('title', d['path'].stem)}", d["body"].strip()))
    if args.scope in ("blueprints", "all"):
        for d in ws["blueprints"]:
            sections.append((f"{d['fm'].get('id', '')}: {d['fm'].get('title', d['path'].stem)}", d["body"].strip()))

    toc = ["## Table of Contents", ""]
    for title, _ in sections:
        anchor = slugify(title)
        toc.append(f"- [{title}](#{anchor})")

    parts = [f"# {proj_name} — {args.scope.title()} Export", "", f"_Exported: {utc_now_iso()}_", "", *toc, "", "---", ""]
    for title, body in sections:
        parts.extend([f"## {title}", "", body, "", "---", ""])

    output = "\n".join(parts)
    if args.out:
        Path(args.out).write_text(output, encoding="utf-8")
        print(f"Exported {len(sections)} document(s) to {args.out}")
    else:
        print(output)
    return 0


# ---------------------------------------------------------------------------
# Subcommands: diff-links & init-ci
# ---------------------------------------------------------------------------

def resolve_repositories(fdir: Path, cfg: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """Resolve declared multi-repo entries from config.yaml and FACTORIUM_REPO_<ID> env vars."""
    raw_repos = cfg.get("repositories") or []
    repos: Dict[str, Dict[str, Any]] = {}
    entries: List[Dict[str, Any]] = []
    if isinstance(raw_repos, list):
        entries = [r for r in raw_repos if isinstance(r, dict) and r.get("id")]
    elif isinstance(raw_repos, dict):
        for rid, val in raw_repos.items():
            if isinstance(val, dict):
                entries.append({"id": rid, **val})
    for entry in entries:
        repo_id = str(entry["id"]).strip()
        env_key = f"FACTORIUM_REPO_{re.sub(r'[^A-Za-z0-9]+', '_', repo_id).upper()}"
        raw_path = os.environ.get(env_key) or entry.get("path") or ""
        resolved: Optional[Path] = None
        if raw_path:
            p = Path(str(raw_path))
            resolved = p.resolve() if p.is_absolute() else (fdir.parent / p).resolve()
        repos[repo_id] = {
            "id": repo_id,
            "path": resolved,
            "raw_path": str(raw_path),
            "exists": bool(resolved and resolved.is_dir()),
            "url": str(entry.get("url") or ""),
            "default_branch": str(entry.get("default_branch") or "main"),
        }
    return repos


def _norm_rel(path_str: str) -> str:
    s = path_str.strip().replace("\\", "/")
    while s.startswith("./"):
        s = s[2:]
    return s


def _git_changed_files(cwd: Path, base: str) -> List[str]:
    changed: List[str] = []
    res = subprocess.run(
        ["git", "diff", "--name-only", f"{base}...HEAD"],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode == 0 and res.stdout.strip():
        return [_norm_rel(line) for line in res.stdout.splitlines() if line.strip()]
    st = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=False,
    )
    if st.returncode == 0:
        for line in st.stdout.splitlines():
            if len(line) > 3:
                changed.append(_norm_rel(line[3:]))
    return changed


def cmd_diff_links(args: argparse.Namespace) -> int:
    fdir = resolve_factorium_dir(args.dir)
    ws = collect_workspace(fdir)
    repo_root = fdir.parent
    repos = resolve_repositories(fdir, ws["config"])

    target_repo: Optional[str] = getattr(args, "repo", None)
    repo_path_arg: Optional[str] = getattr(args, "repo_path", None)

    # Multi-repo sweep when repositories are declared and no single --repo/--repo-path/--files is given
    if repos and not target_repo and not repo_path_arg and not args.files:
        changed_keys: set = set()
        for rid, info in repos.items():
            if info["exists"] and info["path"]:
                for f in _git_changed_files(info["path"], args.base):
                    changed_keys.add((rid, f))
        covered_keys: set = set()
        impacted_blueprints: List[Dict[str, Any]] = []
        impacted_reqs: List[str] = []
        for bp in ws["blueprints"]:
            fm = bp["fm"]
            matched: List[Dict[str, Any]] = []
            for cl in fm.get("code_links") or []:
                if not isinstance(cl, dict) or not cl.get("path"):
                    continue
                cl_repo = str(cl.get("repo") or "").strip()
                cpath = _norm_rel(str(cl["path"]))
                if cl_repo and (cl_repo, cpath) in changed_keys:
                    covered_keys.add((cl_repo, cpath))
                    matched.append({"repo": cl_repo, "path": cpath, "lines": cl.get("lines", ""), "note": cl.get("note", "")})
            if matched:
                freq = fm.get("feature_req")
                if freq and freq not in impacted_reqs:
                    impacted_reqs.append(str(freq))
                impacted_blueprints.append({
                    "id": fm.get("id", ""),
                    "title": fm.get("title", ""),
                    "category": fm.get("category", ""),
                    "feature_req": freq,
                    "matched_links": matched,
                })
        uncovered = [
            f"{rid}:{f}" for rid, f in sorted(changed_keys)
            if (rid, f) not in covered_keys
            and not f.startswith((".factorium/", ".github/"))
            and not f.endswith(".md")
        ]
        changed_display = [f"{rid}:{f}" for rid, f in sorted(changed_keys)]
    else:
        scan_root = repo_root
        if repo_path_arg:
            scan_root = Path(repo_path_arg).resolve()
        elif target_repo:
            if target_repo not in repos:
                print(f"Error: Unknown repository '{target_repo}' in config.yaml", file=sys.stderr)
                return 1
            if not repos[target_repo]["exists"] or not repos[target_repo]["path"]:
                print(f"Error: Repository '{target_repo}' is not cloned locally; pass --repo-path or set FACTORIUM_REPO_*", file=sys.stderr)
                return 1
            scan_root = repos[target_repo]["path"]

        changed_files = [_norm_rel(f) for f in args.files] if args.files else _git_changed_files(scan_root, args.base)
        changed_set = set(changed_files)
        covered_files = set()
        impacted_blueprints = []
        impacted_reqs = []

        for bp in ws["blueprints"]:
            fm = bp["fm"]
            links = fm.get("code_links") or []
            matched = []
            for cl in links:
                if not isinstance(cl, dict) or not cl.get("path"):
                    continue
                cl_repo = str(cl.get("repo") or "").strip()
                if target_repo and cl_repo and cl_repo != target_repo:
                    continue
                if target_repo and not cl_repo and repos:
                    continue
                cpath = _norm_rel(str(cl["path"]))
                if cpath in changed_set:
                    covered_files.add(cpath)
                    item: Dict[str, Any] = {"path": cpath, "lines": cl.get("lines", ""), "note": cl.get("note", "")}
                    if cl_repo:
                        item["repo"] = cl_repo
                    matched.append(item)
            if matched:
                freq = fm.get("feature_req")
                if freq and freq not in impacted_reqs:
                    impacted_reqs.append(str(freq))
                impacted_blueprints.append({
                    "id": fm.get("id", ""),
                    "title": fm.get("title", ""),
                    "category": fm.get("category", ""),
                    "feature_req": freq,
                    "matched_links": matched,
                })

        uncovered = [
            f for f in sorted(changed_set)
            if f not in covered_files
            and not f.startswith((".factorium/", ".github/"))
            and not f.endswith(".md")
        ]
        changed_display = sorted(changed_set)

    impacted_bp_ids = {b["id"] for b in impacted_blueprints if b.get("id")}
    impacted_req_set = set(impacted_reqs)
    changed_file_set = set(changed_display)
    impacted_tests: List[str] = []
    for tc in ws.get("test_cases") or []:
        tfm = tc["fm"]
        tc_id = str(tfm.get("id") or "")
        if not tc_id:
            continue
        hit = False
        for tl in tfm.get("test_links") or []:
            if not isinstance(tl, dict) or not tl.get("path"):
                continue
            tl_repo = str(tl.get("repo") or "").strip()
            tpath = _norm_rel(str(tl["path"]))
            cand_key = f"{tl_repo}:{tpath}" if (repos and not target_repo and not repo_path_arg and not args.files and tl_repo) else tpath
            if cand_key in changed_file_set or tpath in changed_file_set:
                hit = True
                break
        if not hit and (set(tfm.get("blueprints") or []) & impacted_bp_ids or set(tfm.get("requirements") or []) & impacted_req_set):
            hit = True
        if hit and tc_id not in impacted_tests:
            impacted_tests.append(tc_id)

    result: Dict[str, Any] = {
        "changed_files": changed_display,
        "impacted_blueprints": impacted_blueprints,
        "impacted_requirements": impacted_reqs,
        "impacted_tests": sorted(impacted_tests),
        "uncovered_files": uncovered,
    }
    if target_repo:
        result["repo"] = target_repo
    if args.json:
        print(json.dumps(result, indent=2))
        return 0

    print(f"Changed files: {len(result['changed_files'])}")
    print(f"Impacted Blueprints: {', '.join(b['id'] for b in impacted_blueprints) or 'None'}")
    print(f"Impacted Requirements: {', '.join(impacted_reqs) or 'None'}")
    print(f"Impacted Tests: {', '.join(result['impacted_tests']) or 'None'}")
    print(f"Uncovered code files: {', '.join(uncovered) or 'None'}")
    return 0


def cmd_init_ci(args: argparse.Namespace) -> int:
    fdir = resolve_factorium_dir(args.dir)
    repo_root = Path(args.repo_root).resolve() if args.repo_root else fdir.parent
    drift_tmpl_dir = SKILLS_PARENT / "factorium-drift" / "templates"

    if args.target in ("github", "all"):
        src_yml = drift_tmpl_dir / "factorium-drift.yml"
        dst_yml = repo_root / ".github" / "workflows" / "factorium-drift.yml"
        if dst_yml.exists() and not args.force:
            print(f"Error: {dst_yml} already exists. Use --force to overwrite.", file=sys.stderr)
            return 1
        dst_yml.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src_yml, dst_yml)
        print(f"Installed GitHub Actions workflow: {dst_yml}")

    if args.target == "github-multirepo":
        src_yml = drift_tmpl_dir / "factorium-drift-multirepo.yml"
        dst_yml = repo_root / ".github" / "workflows" / "factorium-drift-multirepo.yml"
        if dst_yml.exists() and not args.force:
            print(f"Error: {dst_yml} already exists. Use --force to overwrite.", file=sys.stderr)
            return 1
        dst_yml.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src_yml, dst_yml)
        print(f"Installed multi-repo GitHub Actions workflow: {dst_yml}")

    if args.target in ("hook", "all"):
        src_hook = drift_tmpl_dir / "pre-push.sh"
        dst_hook = fdir / "hooks" / "pre-push"
        if dst_hook.exists() and not args.force:
            print(f"Error: {dst_hook} already exists. Use --force to overwrite.", file=sys.stderr)
            return 1
        dst_hook.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src_hook, dst_hook)
        os.chmod(dst_hook, 0o755)
        print(f"Installed pre-push hook: {dst_hook}")
        print("Enable with: git config core.hooksPath .factorium/hooks")

    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    fdir = resolve_factorium_dir(args.dir)
    repo_root = fdir.parent
    py_ver = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    py_ok = sys.version_info >= (3, 9)
    git_bin = shutil.which("git")
    git_available = bool(git_bin)
    in_git_repo = False
    hooks_path = ""
    if git_available:
        r_git = subprocess.run(
            ["git", "rev-parse", "--is-inside-work-tree"],
            cwd=str(repo_root), capture_output=True, text=True, check=False,
        )
        in_git_repo = r_git.returncode == 0 and r_git.stdout.strip() == "true"
        if in_git_repo:
            r_hk = subprocess.run(
                ["git", "config", "--get", "core.hooksPath"],
                cwd=str(repo_root), capture_output=True, text=True, check=False,
            )
            if r_hk.returncode == 0:
                hooks_path = r_hk.stdout.strip()

    fdir_exists = fdir.is_dir()
    errors: List[str] = []
    warnings: List[str] = []
    repos_out: List[Dict[str, Any]] = []
    work_store_info: Dict[str, Any] = {"provider": "local", "target": "local", "access": {"ok": True, "detail": "local files"}, "pending_setup": []}
    if fdir_exists:
        cfg = load_config(fdir)
        store = _work_store(fdir, cfg)
        access = store.check_access()
        pending_setup = store.setup_actions() if (store.is_tracker and access["ok"]) else []
        work_store_info = {
            "provider": store.provider,
            "target": store.describe(),
            "access": access,
            "pending_setup": pending_setup,
        }
        errors, warnings = validate_workspace(fdir, check_code_links=True)
        for rid, info in resolve_repositories(fdir, cfg).items():
            repos_out.append({
                "id": rid,
                "path": str(info["path"]) if info["path"] else info["raw_path"],
                "exists": info["exists"],
            })

    wf_dir = repo_root / ".github" / "workflows"
    ci_workflows = sorted(p.name for p in wf_dir.glob("factorium-drift*.yml")) if wf_dir.is_dir() else []

    report = {
        "python_version": py_ver,
        "python_ok": py_ok,
        "git_available": git_available,
        "in_git_repo": in_git_repo,
        "factorium_dir": str(fdir),
        "factorium_exists": fdir_exists,
        "work_store": work_store_info,
        "hooks_path": hooks_path or None,
        "ci_workflows": ci_workflows,
        "repositories": repos_out,
        "validation": {"errors": errors, "warnings": warnings},
    }
    store_ok = work_store_info["access"]["ok"] if work_store_info["provider"] != "local" else True
    healthy = py_ok and fdir_exists and len(errors) == 0 and store_ok

    if args.json:
        print(json.dumps(report, indent=2))
        return 0 if healthy else 1

    print(f"Factorium Doctor ({fdir})")
    print(f"- Python: {py_ver} ({'OK' if py_ok else 'REQUIRES 3.9+'})")
    print(f"- Git: {'OK' if git_available else 'MISSING'} | Work tree: {'yes' if in_git_repo else 'no'}")
    print(f"- Workspace: {'present' if fdir_exists else 'MISSING'}")
    print(f"- Work Store: {work_store_info['target']} ({'OK' if work_store_info['access']['ok'] else 'ERROR'}: {work_store_info['access']['detail']})")
    if work_store_info["pending_setup"]:
        print(f"- Work Store Setup: {len(work_store_info['pending_setup'])} pending item(s) (run `factorium.py work setup --apply`)")
    print(f"- Validation (--check-code-links): {len(errors)} error(s), {len(warnings)} warning(s)")
    print(f"- Git hooksPath: {hooks_path or 'not set'}")
    print(f"- CI workflows: {', '.join(ci_workflows) or 'none'}")
    if repos_out:
        print(f"- Declared repositories ({len(repos_out)}):")
        for r in repos_out:
            print(f"  - {r['id']}: {r['path']} ({'cloned' if r['exists'] else 'missing'})")
    return 0 if healthy else 1


def cmd_draft_release_notes(args: argparse.Namespace) -> int:
    fdir = resolve_factorium_dir(args.dir)
    ws = collect_workspace(fdir)
    ver = args.version.strip()
    safe_ver = re.sub(r"[^A-Za-z0-9._-]+", "-", ver).strip("-") or "release"
    today = today_iso()

    completed = []
    for wo in ws["work_orders"]:
        fm = wo["fm"]
        if fm.get("status") != "completed":
            continue
        if args.phase is not None and str(fm.get("phase")) != str(args.phase):
            continue
        completed.append(fm)

    features = [fm for fm in completed if fm.get("type") == "build"]
    fixes = [fm for fm in completed if fm.get("type") == "fix"]
    improvements = [fm for fm in completed if fm.get("type") not in ("build", "fix")]

    def fmt_items(items: List[Dict[str, Any]]) -> List[str]:
        if not items:
            return ["- _None in this release._"]
        out_lines: List[str] = []
        for fm in items:
            wid = fm.get("id", "")
            title = fm.get("title", "")
            refs = [str(x) for x in ((fm.get("requirements") or []) + (fm.get("blueprints") or []))]
            prs = [str(x) for x in (fm.get("pull_requests") or [])]
            suffix_parts = [wid]
            if refs:
                suffix_parts.append(", ".join(refs))
            if prs:
                suffix_parts.append("PR: " + ", ".join(prs))
            out_lines.append(f"- **{title}** (`{' | '.join(suffix_parts)}`)")
        return out_lines

    kb_id = f"KB-REL-{re.sub(r'[^A-Za-z0-9]+', '-', ver).strip('-').upper() or 'LATEST'}"
    lines = [
        "---",
        f"id: {kb_id}",
        "category: release-notes",
        f'title: "Release Notes — {ver}"',
        f'date: "{today}"',
        f'updated_at: "{today}"',
        "---",
        "",
        f"# Release {ver}",
        "",
        f"Summary of {len(completed)} completed Work Order(s)" + (f" in Phase {args.phase}" if args.phase is not None else "") + ".",
        "",
        "## New Features",
        *fmt_items(features),
        "",
        "## Bug Fixes",
        *fmt_items(fixes),
        "",
        "## Improvements & Documentation",
        *fmt_items(improvements),
        "",
    ]
    content = "\n".join(lines)

    out_path: Optional[Path] = None
    if args.out:
        out_path = Path(args.out)
    elif args.write:
        out_path = fdir / "knowledge-base" / "release-notes" / f"{safe_ver}.md"

    if out_path is not None:
        if out_path.exists() and not args.force:
            print(f"Error: {out_path} already exists. Use --force to overwrite.", file=sys.stderr)
            return 1
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(content, encoding="utf-8")
        print(f"Wrote release notes ({len(completed)} completed WO(s)) to {out_path}")
        return 0

    print(content)
    return 0


# ---------------------------------------------------------------------------
# Subcommands: work & migrate-work
# ---------------------------------------------------------------------------

def _read_text_arg(text_arg: Optional[str], file_arg: Optional[str]) -> str:
    if file_arg is not None:
        if file_arg == "-":
            return sys.stdin.read()
        return Path(file_arg).read_text(encoding="utf-8")
    return text_arg or ""


def _build_fm_from_args(args: argparse.Namespace, kind: str, *, is_create: bool) -> Dict[str, Any]:
    fm: Dict[str, Any] = {}
    if getattr(args, "title", None) is not None:
        fm["title"] = args.title
    if getattr(args, "status", None) is not None:
        fm["status"] = args.status
    if getattr(args, "priority", None) is not None:
        fm["priority"] = args.priority
    if getattr(args, "type", None) is not None:
        fm["type"] = args.type
    if getattr(args, "clear_phase", False):
        fm["phase"] = None
    elif getattr(args, "phase", None) is not None:
        p = str(args.phase).strip()
        fm["phase"] = int(p) if p.isdigit() else p
    if getattr(args, "assignee", None) is not None:
        fm["assignee"] = args.assignee
    if getattr(args, "clear_parent", False):
        fm["parent"] = None
    elif getattr(args, "parent", None) is not None:
        fm["parent"] = args.parent
    if getattr(args, "clear_blocked_by", False):
        fm["blocked_by"] = []
    elif getattr(args, "blocked_by", None) is not None:
        fm["blocked_by"] = list(args.blocked_by)
    if getattr(args, "label", None) is not None:
        fm["labels"] = list(args.label)
    if getattr(args, "requirement", None) is not None:
        fm["requirements"] = list(args.requirement)
    if getattr(args, "blueprint", None) is not None:
        fm["blueprints"] = list(args.blueprint)
    if getattr(args, "kb", None) is not None:
        fm["knowledge_base"] = list(args.kb)
    if getattr(args, "feedback", None) is not None:
        if kind == work_stores.KIND_THM:
            fm["feedback_items"] = list(args.feedback)
        else:
            fm["feedback"] = list(args.feedback)
    if getattr(args, "theme", None) is not None:
        if kind == work_stores.KIND_FB:
            fm["themes"] = list(args.theme)
        else:
            fm["themes"] = list(args.theme)
    if getattr(args, "work_order", None) is not None:
        fm["work_orders"] = list(args.work_order)
    if getattr(args, "feature_req", None) is not None:
        fm["feature_req"] = args.feature_req
    if getattr(args, "end_user", None) is not None:
        fm["end_user_email"] = args.end_user
    if is_create:
        today = today_iso()
        fm.setdefault("created_at", today)
        if kind in (work_stores.KIND_WO, work_stores.KIND_THM):
            fm.setdefault("updated_at", today)
    return fm


def cmd_work_get(args: argparse.Namespace) -> int:
    fdir = resolve_factorium_dir(args.dir)
    store = _work_store(fdir)
    ref = store.normalize_ref(args.id)
    rec = store.get(ref)
    if not rec:
        raise TrackerError(f"Record '{ref}' not found in {store.describe()}")
    if args.json:
        print(json.dumps({"id": rec["ref"], "kind": rec["kind"], "url": rec.get("url", ""), "fm": rec["fm"], "body": rec["body"]}, indent=2))
        return 0
    print(f"ID: {rec['ref']} ({rec['kind']})")
    if rec.get("url"):
        print(f"URL: {rec['url']}")
    print(f"Title: {rec['fm'].get('title', '')}")
    print(f"Status: {rec['fm'].get('status', '')}")
    print("---")
    print(rec["body"])
    return 0


def cmd_work_create(args: argparse.Namespace) -> int:
    fdir = resolve_factorium_dir(args.dir)
    store = _work_store(fdir)
    kind = work_stores.normalize_kind(args.kind)
    fm = _build_fm_from_args(args, kind, is_create=True)
    body = _read_text_arg(args.body, args.body_file)
    new_id = store.create(kind, fm, body)
    if args.json:
        print(json.dumps({"id": new_id, "provider": store.provider}))
    else:
        print(new_id)
    return 0


def cmd_work_update(args: argparse.Namespace) -> int:
    fdir = resolve_factorium_dir(args.dir)
    store = _work_store(fdir)
    ref = store.normalize_ref(args.id)
    rec = store.get(ref)
    if not rec:
        raise TrackerError(f"Record '{ref}' not found in {store.describe()}")
    patch = _build_fm_from_args(args, rec["kind"], is_create=False)
    body = _read_text_arg(args.body, args.body_file) if (args.body is not None or args.body_file is not None) else None
    store.update(ref, patch, body=body)
    if args.json:
        print(json.dumps({"id": ref, "updated": True}))
    else:
        print(f"Updated {ref} ({store.describe()})")
    return 0


def cmd_work_artifact(args: argparse.Namespace) -> int:
    fdir = resolve_factorium_dir(args.dir)
    store = _work_store(fdir)
    ref = store.normalize_ref(args.id)
    if args.artifact_action == "get":
        txt = store.get_artifact(ref, args.name)
        if txt is None:
            print(f"Error: artifact '{args.name}' not found for {ref}", file=sys.stderr)
            return 1
        print(txt, end="" if txt.endswith("\n") else "\n")
        return 0
    txt = _read_text_arg(args.text, args.file)
    store.put_artifact(ref, args.name, txt)
    print(f"Saved {args.name} for {ref} ({store.describe()})")
    return 0


def cmd_work_review(args: argparse.Namespace) -> int:
    fdir = resolve_factorium_dir(args.dir)
    store = _work_store(fdir)
    ref = store.normalize_ref(args.id)
    txt = _read_text_arg(args.text, args.file)
    rnd = store.add_review(ref, txt)
    print(f"Recorded review round {rnd} for {ref}")
    return 0


def cmd_work_phase(args: argparse.Namespace) -> int:
    fdir = resolve_factorium_dir(args.dir)
    store = _work_store(fdir)
    res = store.upsert_phase(
        number=int(args.number),
        title=args.title,
        goal=args.goal or "",
        start_date=args.start or "",
        end_date=args.end or "",
        status=args.status or "",
    )
    print(f"Phase {res} saved ({store.describe()})")
    return 0


def cmd_work_setup(args: argparse.Namespace) -> int:
    fdir = resolve_factorium_dir(args.dir)
    store = _work_store(fdir)
    if args.apply:
        done = store.apply_setup()
        if not done:
            print(f"No setup actions needed for {store.describe()}.")
        else:
            for d in done:
                print(f"Applied: {d}")
        return 0
    actions = store.setup_actions()
    if not actions:
        print(f"Setup up to date for {store.describe()}.")
    else:
        for a in actions:
            print(f"- {a}")
    return 0


def _rewrite_ids(text: str, id_map: Dict[str, str]) -> str:
    if not id_map:
        return text
    out = text
    for old_id in sorted(id_map, key=len, reverse=True):
        new_id = id_map[old_id]
        out = re.sub(rf"(?<![A-Za-z0-9_-]){re.escape(old_id)}(?![A-Za-z0-9_-])", new_id, out)
    return out


def _split_review_rounds(text: str) -> List[str]:
    parts = re.split(r"(?=^## Round \d+\b)", text, flags=re.MULTILINE)
    rounds = [p.strip() for p in parts if re.match(r"^## Round \d+\b", p.strip())]
    if rounds:
        return rounds
    stripped = text.strip()
    return [stripped] if stripped else []


def cmd_migrate_work(args: argparse.Namespace) -> int:
    fdir = resolve_factorium_dir(args.dir)
    cfg = load_config(fdir)
    local = work_stores.LocalWorkStore(fdir, cfg, sys.modules[__name__])
    ws_local = local.load()

    target_work_cfg = _build_work_store_cfg(
        args.to,
        github_repo=args.github_repo,
        linear_team=args.linear_team,
        linear_phases_as=args.linear_phases_as or "projects",
        allow_email=bool(args.allow_email),
    )
    target_cfg = dict(cfg)
    target_cfg["stores"] = {"work": target_work_cfg}
    target = work_stores.get_work_store(fdir, target_cfg, sys.modules[__name__])

    wos = ws_local["work_orders"]
    fbs = ws_local["feedback_items"]
    thms = ws_local["themes"]
    phases = ws_local["phases"]

    exec_root = fdir / "work-orders" / "execution"
    exec_count = sum(1 for wo in wos if (exec_root / str(wo["fm"].get("id") or wo["ref"])).is_dir())

    legacy_ids = [str(r["fm"].get("id") or r["ref"]) for r in (wos + fbs + thms)]
    doc_folders = [fdir / "requirements", fdir / "blueprints", fdir / "knowledge-base", fdir / "reviews", fdir / "tests"]
    doc_files: List[Path] = []
    for folder in doc_folders:
        if folder.is_dir():
            for fp in sorted(folder.rglob("*.md")):
                txt = fp.read_text(encoding="utf-8")
                if any(re.search(rf"(?<![A-Za-z0-9_-]){re.escape(lid)}(?![A-Za-z0-9_-])", txt) for lid in legacy_ids):
                    doc_files.append(fp)

    if args.dry_run:
        redacted_count = 0
        if args.to == "github" and not args.allow_email:
            redacted_count = sum(1 for fb in fbs if fb["fm"].get("end_user_email"))
        print(f"Dry run: migrate local -> {target.describe()}")
        print(f"- Phases: {len(phases)}")
        print(f"- Feedback items: {len(fbs)} ({redacted_count} email(s) would be redacted to opaque refs)")
        print(f"- Themes: {len(thms)}")
        print(f"- Work Orders: {len(wos)} ({exec_count} with execution artifacts)")
        print(f"- Doc/test files with legacy IDs to rewrite: {len(doc_files)}")
        return 0

    if args.delete_local and not args.yes:
        print("Error: --delete-local requires --yes to confirm deleting local work-orders/ and feedback/.", file=sys.stderr)
        return 1

    target.apply_setup()
    for ph in phases:
        target.upsert_phase(
            number=int(ph.get("number") or 1),
            title=str(ph.get("title") or f"Phase {ph.get('number')}"),
            goal=str(ph.get("goal") or ""),
            start_date=str(ph.get("start_date") or ""),
            end_date=str(ph.get("end_date") or ""),
            status=str(ph.get("status") or ""),
        )

    id_map: Dict[str, str] = {}

    def _create_migrated(kind: str, fm: Dict[str, Any], body: str, old_id: str) -> str:
        try:
            return target.create(kind, fm, body)
        except TrackerError as exc:
            if "user" in str(exc).lower() and "not found" in str(exc).lower() and fm.get("assignee"):
                print(f"WARN: {exc}; clearing assignee for {old_id}", file=sys.stderr)
                fm["assignee"] = ""
                return target.create(kind, fm, body)
            raise

    for fb in fbs:
        old_id = str(fb["fm"].get("id") or fb["ref"])
        fm = dict(fb["fm"])
        fm.pop("themes", None)
        fm.pop("work_orders", None)
        id_map[old_id] = _create_migrated(work_stores.KIND_FB, fm, fb["body"], old_id)

    for thm in thms:
        old_id = str(thm["fm"].get("id") or thm["ref"])
        fm = dict(thm["fm"])
        fm["feedback_items"] = [id_map.get(str(x), str(x)) for x in (fm.get("feedback_items") or [])]
        fm["work_orders"] = []
        id_map[old_id] = _create_migrated(work_stores.KIND_THM, fm, _rewrite_ids(thm["body"], id_map), old_id)

    for wo in wos:
        old_id = str(wo["fm"].get("id") or wo["ref"])
        fm = dict(wo["fm"])
        fm["feedback"] = [id_map.get(str(x), str(x)) for x in (fm.get("feedback") or [])]
        fm["themes"] = [id_map.get(str(x), str(x)) for x in (fm.get("themes") or [])]
        fm["parent"] = None
        fm["blocked_by"] = []
        id_map[old_id] = _create_migrated(work_stores.KIND_WO, fm, _rewrite_ids(wo["body"], id_map), old_id)

    # Second pass: link cross-references, parent, and blocked_by using populated id_map
    for fb in fbs:
        old_id = str(fb["fm"].get("id") or fb["ref"])
        fm = fb["fm"]
        new_thms = [id_map.get(str(x), str(x)) for x in (fm.get("themes") or [])]
        new_wos = [id_map.get(str(x), str(x)) for x in (fm.get("work_orders") or [])]
        if new_thms or new_wos:
            target.update(id_map[old_id], {"themes": new_thms, "work_orders": new_wos})

    for thm in thms:
        old_id = str(thm["fm"].get("id") or thm["ref"])
        new_wos = [id_map.get(str(x), str(x)) for x in (thm["fm"].get("work_orders") or [])]
        if new_wos:
            target.update(id_map[old_id], {"work_orders": new_wos})

    for wo in wos:
        old_id = str(wo["fm"].get("id") or wo["ref"])
        fm = wo["fm"]
        patch: Dict[str, Any] = {}
        if fm.get("parent"):
            patch["parent"] = id_map.get(str(fm["parent"]), str(fm["parent"]))
        if fm.get("blocked_by"):
            patch["blocked_by"] = [id_map.get(str(x), str(x)) for x in (fm.get("blocked_by") or [])]
        if patch:
            target.update(id_map[old_id], patch)

    # Migrate execution artifacts
    for wo in wos:
        old_id = str(wo["fm"].get("id") or wo["ref"])
        new_id = id_map[old_id]
        ed = exec_root / old_id
        if not ed.is_dir():
            continue
        if (ed / "checklist.md").is_file():
            target.put_artifact(new_id, "checklist", _rewrite_ids((ed / "checklist.md").read_text(encoding="utf-8"), id_map))
        if (ed / "context.md").is_file():
            target.put_artifact(new_id, "context", _rewrite_ids((ed / "context.md").read_text(encoding="utf-8"), id_map))
        if (ed / "implementation-plan.md").is_file():
            target.put_artifact(new_id, "plan", _rewrite_ids((ed / "implementation-plan.md").read_text(encoding="utf-8"), id_map))
        if (ed / "review-log.md").is_file():
            for rnd_txt in _split_review_rounds((ed / "review-log.md").read_text(encoding="utf-8")):
                target.add_review(new_id, _rewrite_ids(rnd_txt, id_map))

    # Rewrite @mentions and test work_orders references in local docs
    def _rewrite_obj(obj: Any) -> Any:
        if isinstance(obj, str):
            return _rewrite_ids(obj, id_map)
        if isinstance(obj, list):
            return [_rewrite_obj(x) for x in obj]
        if isinstance(obj, dict):
            return {k: _rewrite_obj(v) for k, v in obj.items()}
        return obj

    for fp in doc_files:
        orig = fp.read_text(encoding="utf-8")
        fm, body, err = split_frontmatter(orig)
        if fm is not None and not err:
            new_fm = _rewrite_obj(fm)
            new_body = _rewrite_ids(body, id_map)
            updated = f"---\n{dump_yaml(new_fm)}\n---\n{new_body}"
        else:
            updated = _rewrite_ids(orig, id_map)
        if updated != orig:
            fp.write_text(updated, encoding="utf-8")

    # Write migration report
    today = today_iso()
    rev_path = fdir / "reviews" / f"migration-{today}.md"
    rev_path.parent.mkdir(parents=True, exist_ok=True)
    rows = [f"| `{old}` | `{new}` |" for old, new in sorted(id_map.items())]
    rev_path.write_text(
        "---\n"
        f"id: REV-MIGRATION-{today}\n"
        "type: review\n"
        f'title: "Work Store Migration ({target.describe()})"\n'
        f'date: "{today}"\n'
        "---\n\n"
        f"# Work Store Migration to `{target.describe()}`\n\n"
        "| Legacy ID | Tracker ID |\n|---|---|\n" + "\n".join(rows) + "\n",
        encoding="utf-8",
    )

    cfg["stores"] = {"work": target_work_cfg}
    save_config(fdir, cfg)

    if args.delete_local and args.yes:
        for dname in ("work-orders", "feedback"):
            dp = fdir / dname
            if dp.is_dir():
                shutil.rmtree(dp)

    print(f"Migrated {len(wos)} WO(s), {len(fbs)} FB(s), {len(thms)} THM(s), {len(phases)} phase(s) -> {target.describe()}")
    print(f"Mapping report: {rev_path}")
    return 0


# ---------------------------------------------------------------------------
# Argument Parser
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="factorium", description="Zero-dependency local-first Software Factory CLI")
    sub = p.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="Initialize a .factorium workspace")
    p_init.add_argument("--dir", help="Target .factorium directory")
    p_init.add_argument("--name", help="Project name")
    p_init.add_argument("--work-provider", choices=["local", "github", "linear"], default="local", help="Where Work Orders, Feedback, and Themes live")
    p_init.add_argument("--github-repo", help="GitHub repo (owner/name) when --work-provider github")
    p_init.add_argument("--linear-team", help="Linear team key (e.g. ENG) when --work-provider linear")
    p_init.add_argument("--linear-phases-as", choices=["projects", "cycles"], default="projects", help="Linear phase mapping")
    p_init.add_argument("--allow-email", action="store_true", help="Allow raw end_user_email in GitHub issues (default redacts)")
    p_init.add_argument("--apply-setup", action="store_true", help="Create tracker labels/setup immediately")
    p_init.add_argument("--force", action="store_true", help="Overwrite existing config.yaml")
    p_init.set_defaults(func=cmd_init)

    p_nid = sub.add_parser("next-id", help="Compute the next sequential ID")
    p_nid.add_argument("kind", choices=["WO", "FB", "THM", "TC", "REQ", "ADR", "wo", "fb", "thm", "tc", "req", "adr"])
    p_nid.add_argument("--prefix", help="Feature prefix for REQ")
    p_nid.add_argument("--file", help="Target file for ADR or REQ")
    p_nid.add_argument("--bump", action="store_true", help="Persist updated counter in config.yaml")
    p_nid.add_argument("--dir", help="Target .factorium directory")
    p_nid.set_defaults(func=cmd_next_id)

    p_st = sub.add_parser("status", help="Show workspace summary")
    p_st.add_argument("--json", action="store_true")
    p_st.add_argument("--dir", help="Target .factorium directory")
    p_st.set_defaults(func=cmd_status)

    p_ls = sub.add_parser("list", help="List records in a module")
    p_ls.add_argument("module", choices=["requirements", "blueprints", "work-orders", "missions", "tests", "feedback", "themes", "kb"])
    p_ls.add_argument("--status")
    p_ls.add_argument("--phase")
    p_ls.add_argument("--priority")
    p_ls.add_argument("--type")
    p_ls.add_argument("--label")
    p_ls.add_argument("--category")
    p_ls.add_argument("--json", action="store_true")
    p_ls.add_argument("--dir", help="Target .factorium directory")
    p_ls.set_defaults(func=cmd_list)

    p_val = sub.add_parser("validate", help="Validate knowledge graph integrity")
    p_val.add_argument("--check-code-links", action="store_true")
    p_val.add_argument("--strict", action="store_true", help="Fail if remote tracker is unreachable")
    p_val.add_argument("--json", action="store_true")
    p_val.add_argument("--dir", help="Target .factorium directory")
    p_val.set_defaults(func=cmd_validate)

    p_iwo = sub.add_parser("init-wo", help="Initialize execution artifacts for a Work Order")
    p_iwo.add_argument("work_order_id", help="e.g. WO-001")
    p_iwo.add_argument("--title", help="Override Work Order title")
    p_iwo.add_argument("--dir", help="Target .factorium directory")
    p_iwo.set_defaults(func=cmd_init_wo)

    p_uwo = sub.add_parser("update-wo-context", help="Idempotently update execution context.md")
    p_uwo.add_argument("work_order_id", help="e.g. WO-001")
    p_uwo.add_argument("--title")
    p_uwo.add_argument("--status")
    p_uwo.add_argument("--requirement", action="append", help="Title|ID")
    p_uwo.add_argument("--blueprint", action="append", help="Title|ID")
    p_uwo.add_argument("--referenced-blueprint", action="append", help="Title|ID")
    p_uwo.add_argument("--branch")
    p_uwo.add_argument("--pr")
    p_uwo.add_argument("--reset", action="store_true")
    p_uwo.add_argument("--dir", help="Target .factorium directory")
    p_uwo.set_defaults(func=cmd_update_wo_context)

    p_exp = sub.add_parser("export", help="Export requirements and/or blueprints as Markdown")
    p_exp.add_argument("scope", choices=["requirements", "blueprints", "all"])
    p_exp.add_argument("--out", help="Output Markdown file")
    p_exp.add_argument("--dir", help="Target .factorium directory")
    p_exp.set_defaults(func=cmd_export)

    p_dl = sub.add_parser("diff-links", help="Map changed files to Blueprints and Requirements")
    p_dl.add_argument("--base", default="origin/main", help="Git base ref for diff (default: origin/main)")
    p_dl.add_argument("--files", nargs="+", help="Explicit changed file paths (bypasses git diff)")
    p_dl.add_argument("--repo", help="Declared repository ID in config.yaml (for multi-repo workspaces)")
    p_dl.add_argument("--repo-path", help="Local path to the repository checkout (overrides config.yaml)")
    p_dl.add_argument("--json", action="store_true")
    p_dl.add_argument("--dir", help="Target .factorium directory")
    p_dl.set_defaults(func=cmd_diff_links)

    p_ci = sub.add_parser("init-ci", help="Install GitHub Actions drift workflow and/or pre-push git hook")
    p_ci.add_argument("--target", choices=["github", "github-multirepo", "hook", "all"], default="all")
    p_ci.add_argument("--repo-root", help="Repository root for .github/workflows/ (defaults to .factorium parent)")
    p_ci.add_argument("--force", action="store_true", help="Overwrite existing files")
    p_ci.add_argument("--dir", help="Target .factorium directory")
    p_ci.set_defaults(func=cmd_init_ci)

    p_doc = sub.add_parser("doctor", help="Check Python, git, workspace health, hooks, CI, and multi-repo paths")
    p_doc.add_argument("--json", action="store_true")
    p_doc.add_argument("--dir", help="Target .factorium directory")
    p_doc.set_defaults(func=cmd_doctor)

    p_rel = sub.add_parser("draft-release-notes", help="Draft KB release notes from completed Work Orders")
    p_rel.add_argument("--version", required=True, help="Release version label (e.g. v0.2.0)")
    p_rel.add_argument("--phase", help="Optional phase filter")
    p_rel.add_argument("--out", help="Output Markdown path")
    p_rel.add_argument("--write", action="store_true", help="Write to .factorium/knowledge-base/release-notes/<version>.md")
    p_rel.add_argument("--force", action="store_true", help="Overwrite existing output file")
    p_rel.add_argument("--dir", help="Target .factorium directory")
    p_rel.set_defaults(func=cmd_draft_release_notes)

    p_work = sub.add_parser("work", help="Create, update, and manage work items, artifacts, reviews, and phases")
    wsub = p_work.add_subparsers(dest="work_cmd", required=True)

    def _add_work_fields(sp: argparse.ArgumentParser, req_title: bool) -> None:
        sp.add_argument("--title", required=req_title)
        sp.add_argument("--status")
        sp.add_argument("--priority")
        sp.add_argument("--type")
        sp.add_argument("--phase")
        sp.add_argument("--assignee")
        sp.add_argument("--parent")
        sp.add_argument("--blocked-by", action="append")
        sp.add_argument("--label", action="append")
        sp.add_argument("--requirement", action="append")
        sp.add_argument("--blueprint", action="append")
        sp.add_argument("--kb", action="append")
        sp.add_argument("--feedback", action="append")
        sp.add_argument("--theme", action="append")
        sp.add_argument("--work-order", action="append")
        sp.add_argument("--feature-req")
        sp.add_argument("--end-user")
        sp.add_argument("--body")
        sp.add_argument("--body-file")
        sp.add_argument("--json", action="store_true")
        sp.add_argument("--dir", help="Target .factorium directory")

    pw_get = wsub.add_parser("get", help="Get a work item, feedback, or theme")
    pw_get.add_argument("id")
    pw_get.add_argument("--json", action="store_true")
    pw_get.add_argument("--dir", help="Target .factorium directory")
    pw_get.set_defaults(func=cmd_work_get)

    pw_cr = wsub.add_parser("create", help="Create a work order, feedback item, or theme")
    pw_cr.add_argument("kind", choices=["work-order", "feedback", "theme", "wo", "fb", "thm"])
    _add_work_fields(pw_cr, req_title=True)
    pw_cr.set_defaults(func=cmd_work_create)

    pw_up = wsub.add_parser("update", help="Update a work order, feedback item, or theme")
    pw_up.add_argument("id")
    _add_work_fields(pw_up, req_title=False)
    pw_up.add_argument("--clear-phase", action="store_true")
    pw_up.add_argument("--clear-parent", action="store_true")
    pw_up.add_argument("--clear-blocked-by", action="store_true")
    pw_up.set_defaults(func=cmd_work_update)

    pw_art = wsub.add_parser("artifact", help="Get or set execution artifacts")
    asub = pw_art.add_subparsers(dest="artifact_action", required=True)
    pa_get = asub.add_parser("get", help="Get execution artifact")
    pa_get.add_argument("id")
    pa_get.add_argument("name", choices=["checklist", "context", "plan", "review-log"])
    pa_get.add_argument("--dir", help="Target .factorium directory")
    pa_get.set_defaults(func=cmd_work_artifact)

    pa_set = asub.add_parser("set", help="Set execution artifact")
    pa_set.add_argument("id")
    pa_set.add_argument("name", choices=["checklist", "context", "plan"])
    pa_set.add_argument("--text")
    pa_set.add_argument("--file")
    pa_set.add_argument("--dir", help="Target .factorium directory")
    pa_set.set_defaults(func=cmd_work_artifact)

    pw_rev = wsub.add_parser("review", help="Append a review round")
    pw_rev.add_argument("id")
    pw_rev.add_argument("--text")
    pw_rev.add_argument("--file")
    pw_rev.add_argument("--dir", help="Target .factorium directory")
    pw_rev.set_defaults(func=cmd_work_review)

    pw_ph = wsub.add_parser("phase", help="Create or update a delivery phase")
    pw_ph.add_argument("--number", required=True, type=int)
    pw_ph.add_argument("--title", required=True)
    pw_ph.add_argument("--goal")
    pw_ph.add_argument("--start")
    pw_ph.add_argument("--end")
    pw_ph.add_argument("--status")
    pw_ph.add_argument("--dir", help="Target .factorium directory")
    pw_ph.set_defaults(func=cmd_work_phase)

    pw_su = wsub.add_parser("setup", help="Inspect or apply tracker label/state setup")
    pw_su.add_argument("--apply", action="store_true")
    pw_su.add_argument("--dir", help="Target .factorium directory")
    pw_su.set_defaults(func=cmd_work_setup)

    p_mig = sub.add_parser("migrate-work", help="Migrate local work-orders and feedback into GitHub Issues or Linear")
    p_mig.add_argument("--to", required=True, choices=["github", "linear"])
    p_mig.add_argument("--github-repo", help="GitHub repo (owner/name)")
    p_mig.add_argument("--linear-team", help="Linear team key (e.g. ENG)")
    p_mig.add_argument("--linear-phases-as", choices=["projects", "cycles"], default="projects")
    p_mig.add_argument("--allow-email", action="store_true", help="Allow raw end_user_email in GitHub issues")
    p_mig.add_argument("--dry-run", action="store_true")
    p_mig.add_argument("--delete-local", action="store_true", help="Delete local work-orders/ and feedback/ after migration")
    p_mig.add_argument("--yes", action="store_true", help="Confirm destructive --delete-local")
    p_mig.add_argument("--dir", help="Target .factorium directory")
    p_mig.set_defaults(func=cmd_migrate_work)

    return p


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except (FileNotFoundError, TrackerError) as exc:
        if getattr(args, "json", False):
            print(json.dumps({"error": str(exc)}))
        else:
            print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
