#!/usr/bin/env python3
"""Factorium CLI — zero-dependency local-first Software Factory manager.

Python 3.9+ standard library only. Manages `.factorium/` workspaces:
init, next-id, status, list, validate, init-wo, update-wo-context, export, dashboard.
"""

from __future__ import annotations

import argparse
import datetime
import html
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


def utc_now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def today_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")


def slugify(text: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "-", text.strip().lower()).strip("-")
    return s or "project"


def resolve_factorium_dir(dir_arg: Optional[str]) -> Path:
    if dir_arg:
        return Path(dir_arg).resolve()
    cur = Path.cwd().resolve()
    for candidate_root in [cur, *cur.parents]:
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


def collect_workspace(fdir: Path) -> Dict[str, Any]:
    cfg = load_config(fdir)
    phases_path = fdir / "work-orders" / "phases.yaml"
    phases: List[Dict[str, Any]] = []
    if phases_path.is_file():
        pdata = parse_yaml(phases_path.read_text(encoding="utf-8"))
        if isinstance(pdata, dict) and isinstance(pdata.get("phases"), list):
            phases = [x for x in pdata["phases"] if isinstance(x, dict)]

    overview_docs = load_markdown_records(fdir / "requirements" / "overview")
    feature_docs = load_markdown_records(fdir / "requirements" / "features")
    bp_containers = load_markdown_records(fdir / "blueprints" / "containers")
    bp_components = load_markdown_records(fdir / "blueprints" / "components")
    bp_features = load_markdown_records(fdir / "blueprints" / "features")
    blueprints = bp_containers + bp_components + bp_features
    work_orders = load_markdown_records(fdir / "work-orders", recursive=False)
    feedback_items = load_markdown_records(fdir / "feedback" / "inbox", recursive=False)
    themes = load_markdown_records(fdir / "feedback" / "themes", recursive=False)
    kb_docs = load_markdown_records(fdir / "knowledge-base")
    test_cases = load_markdown_records(fdir / "tests", recursive=False)
    reviews = load_markdown_records(fdir / "reviews", recursive=False)

    return {
        "config": cfg,
        "phases": phases,
        "overview_docs": overview_docs,
        "feature_docs": feature_docs,
        "blueprints": blueprints,
        "bp_containers": bp_containers,
        "bp_components": bp_components,
        "bp_features": bp_features,
        "work_orders": work_orders,
        "feedback_items": feedback_items,
        "themes": themes,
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


def cmd_init(args: argparse.Namespace) -> int:
    fdir = resolve_factorium_dir(args.dir)
    cfg_path = fdir / "config.yaml"
    if cfg_path.exists() and not args.force:
        print(f"Error: {cfg_path} already exists. Use --force to overwrite.", file=sys.stderr)
        return 1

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
        fdir / "work-orders" / "execution",
        fdir / "feedback" / "inbox" / "attachments",
        fdir / "feedback" / "themes",
        fdir / "tests",
        fdir / "reviews",
        fdir / "rules" / "custom-skills",
    ]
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
    (fdir / "work-orders" / "phases.yaml").write_text(render_tmpl("phases.yaml", ""), encoding="utf-8")
    (fdir / "AGENT-GUIDE.md").write_text(render_tmpl("AGENT-GUIDE.md", ""), encoding="utf-8")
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

    print(f"Initialized .factorium workspace at {fdir}")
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
    ws = collect_workspace(fdir)
    cfg = ws["config"]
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
            rows.append({"id": fm.get("id"), "status": fm.get("status"), "end_user": fm.get("end_user_email") or "", "themes": ",".join(fm.get("themes") or []), "title": fm.get("title")})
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


def validate_workspace(fdir: Path, check_code_links: bool = False) -> Tuple[List[str], List[str]]:
    errors: List[str] = []
    warnings: List[str] = []

    try:
        ws = collect_workspace(fdir)
    except Exception as exc:
        return [str(exc)], []

    cfg = ws["config"]
    valid_statuses = set(valid_statuses_from_config(cfg))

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

    seen_ids: Dict[str, Path] = {}
    for d in all_docs:
        rel = d["path"].relative_to(fdir)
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
            errors.append(f"{rel}: Duplicate id '{eid}' (already defined in {seen_ids[eid].relative_to(fdir)})")
        else:
            seen_ids[str(eid)] = d["path"]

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
        rel = d["path"].relative_to(fdir)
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
        rel = d["path"].relative_to(fdir)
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
        rel = d["path"].relative_to(fdir)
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
            if wid not in wo_by_id:
                errors.append(f"{rel} ({tc_id}): Unknown work_order reference '{wid}'")
        if check_code_links:
            _check_repo_links(rel, tc_id, "test_link", fm.get("test_links"), repo_root, repos, errors, warnings)

    if tc_by_id and active_ac_ids_set:
        uncovered_acs = sorted(active_ac_ids_set - covered_acs)
        if uncovered_acs:
            warnings.append(f"tests/: Uncovered active acceptance criteria: {', '.join(uncovered_acs)}")

    return errors, warnings


def cmd_validate(args: argparse.Namespace) -> int:
    fdir = resolve_factorium_dir(args.dir)
    errors, warnings = validate_workspace(fdir, check_code_links=args.check_code_links)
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

def _find_wo_title(fdir: Path, wo_id: str) -> str:
    for d in load_markdown_records(fdir / "work-orders", recursive=False):
        if d["fm"].get("id") == wo_id:
            return str(d["fm"].get("title") or wo_id)
    return wo_id


def cmd_init_wo(args: argparse.Namespace) -> int:
    fdir = resolve_factorium_dir(args.dir)
    wo_id = args.work_order_id.upper()
    if not wo_id.startswith("WO-"):
        wo_id = f"WO-{wo_id}"
    wo_title = args.title or _find_wo_title(fdir, wo_id)
    exec_dir = fdir / "work-orders" / "execution" / wo_id
    exec_tmpl_dir = SKILLS_PARENT / "factorium-execute" / "templates"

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
    now = utc_now_iso()
    subs = {
        "{{WORK_ORDER_LABEL}}": wo_id,
        "{{WORK_ORDER_NUMBER}}": wo_id,
        "{{WORK_ORDER_TITLE}}": wo_title,
        "{{WORK_ORDER_ID}}": wo_id,
        "{{INITIALIZED_AT}}": now,
    }

    for tmpl_name, out_name in files_map:
        tpath = exec_tmpl_dir / tmpl_name
        if tpath.is_file():
            content = tpath.read_text(encoding="utf-8")
        else:
            content = f"# {out_name}: {wo_id}\n\nInitialized at {now}\n"
        for k, v in subs.items():
            content = content.replace(k, v)
        (exec_dir / out_name).write_text(content, encoding="utf-8")

    print(f"Initialized execution directory: {exec_dir}")
    return 0


def cmd_update_wo_context(args: argparse.Namespace) -> int:
    fdir = resolve_factorium_dir(args.dir)
    wo_id = args.work_order_id.upper()
    if not wo_id.startswith("WO-"):
        wo_id = f"WO-{wo_id}"
    ctx_path = fdir / "work-orders" / "execution" / wo_id / "context.md"
    ctx_path.parent.mkdir(parents=True, exist_ok=True)

    wo_title = args.title or _find_wo_title(fdir, wo_id)
    now = utc_now_iso()

    def fmt_items(items: List[str]) -> List[str]:
        out = []
        for raw in items:
            if "|" not in raw:
                raise ValueError(f"Expected 'Title|ID' format, got: {raw}")
            t, i = raw.split("|", 1)
            out.append(f"- {t.strip()} (`{i.strip()}`)")
        return out

    if args.reset or not ctx_path.is_file():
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
        ctx_path.write_text("\n".join(lines), encoding="utf-8")
        print(f"Context index written: {ctx_path}")
        return 0

    text = ctx_path.read_text(encoding="utf-8")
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
    ctx_path.write_text(text, encoding="utf-8")
    print(f"Context index updated: {ctx_path}")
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
# Subcommand: dashboard (100% self-contained single-file HTML)
# ---------------------------------------------------------------------------

def cmd_dashboard(args: argparse.Namespace) -> int:
    fdir = resolve_factorium_dir(args.dir)
    ws = collect_workspace(fdir)
    errors, warnings = validate_workspace(fdir, check_code_links=False)
    cfg = ws["config"]
    proj = cfg.get("project") or {}
    proj_name = str(proj.get("name") or "Factorium Project")
    generated_at = utc_now_iso()

    req_total = sum(
        len(re.findall(r"^###\s+REQ-[A-Z0-9-]+-\d+", d["body"], flags=re.MULTILINE))
        for d in ws["feature_docs"]
    )
    wo_list = [
        {
            "id": d["fm"].get("id", ""),
            "title": d["fm"].get("title", ""),
            "status": d["fm"].get("status", "backlog"),
            "priority": d["fm"].get("priority", "no_priority"),
            "type": d["fm"].get("type", "build"),
            "phase": d["fm"].get("phase"),
            "assignee": d["fm"].get("assignee") or "Unassigned",
            "labels": d["fm"].get("labels") or [],
            "requirements": d["fm"].get("requirements") or [],
            "blueprints": d["fm"].get("blueprints") or [],
            "blocked_by": d["fm"].get("blocked_by") or [],
        }
        for d in ws["work_orders"]
    ]
    wo_done = sum(1 for w in wo_list if w["status"] == "completed")

    frd_list = [
        {
            "id": d["fm"].get("id", ""),
            "title": d["fm"].get("title", ""),
            "prefix": d["fm"].get("prefix", ""),
            "status": d["fm"].get("status", "draft"),
            "blueprint": d["fm"].get("blueprint", ""),
            "req_count": len(re.findall(r"^###\s+REQ-[A-Z0-9-]+-\d+", d["body"], flags=re.MULTILINE)),
        }
        for d in ws["feature_docs"]
    ]

    bp_list = [
        {
            "id": d["fm"].get("id", ""),
            "title": d["fm"].get("title", ""),
            "category": d["fm"].get("category", ""),
            "feature_req": d["fm"].get("feature_req") or "",
            "code_links": len(d["fm"].get("code_links") or []),
            "components": re.findall(r"^name:\s*(\S+)", d["body"], flags=re.MULTILINE),
        }
        for d in ws["blueprints"]
    ]

    fb_list = [
        {
            "id": d["fm"].get("id", ""),
            "title": d["fm"].get("title", ""),
            "status": d["fm"].get("status", "to_process"),
            "email": d["fm"].get("end_user_email", ""),
            "themes": d["fm"].get("themes") or [],
        }
        for d in ws["feedback_items"]
    ]

    thm_list = [
        {
            "id": d["fm"].get("id", ""),
            "title": d["fm"].get("title", ""),
            "status": d["fm"].get("status", "unresolved"),
            "type": d["fm"].get("type", "other"),
            "priority": d["fm"].get("priority", "no_priority"),
            "feature_req": d["fm"].get("feature_req") or "",
            "quotes": len(d["fm"].get("feedback_items") or []),
            "work_orders": d["fm"].get("work_orders") or [],
        }
        for d in ws["themes"]
    ]

    kb_list = [
        {
            "id": d["fm"].get("id", ""),
            "title": d["fm"].get("title", ""),
            "category": d["fm"].get("category", ""),
            "date": d["fm"].get("date") or "",
            "file": str(d["path"].relative_to(fdir)),
        }
        for d in ws["kb_docs"]
    ]

    rev_list = [
        {
            "file": d["path"].name,
            "title": d["fm"].get("title", d["path"].stem),
            "date": d["fm"].get("date", ""),
            "status": d["fm"].get("status", "open"),
        }
        for d in ws["reviews"]
    ]

    tc_list = [
        {
            "id": d["fm"].get("id", ""),
            "title": d["fm"].get("title", ""),
            "type": d["fm"].get("type", "integration"),
            "status": d["fm"].get("status", "draft"),
            "acceptance_criteria": d["fm"].get("acceptance_criteria") or [],
            "blueprints": d["fm"].get("blueprints") or [],
            "test_links": len(d["fm"].get("test_links") or []),
            "last_run": d["fm"].get("last_run") or "",
        }
        for d in (ws.get("test_cases") or [])
    ]
    ac_cov = _compute_ac_coverage(ws)
    missions = compute_missions(ws)

    payload = {
        "project": proj_name,
        "generated_at": generated_at,
        "statuses": valid_statuses_from_config(cfg),
        "phases": ws["phases"],
        "missions": missions,
        "work_orders": wo_list,
        "frds": frd_list,
        "blueprints": bp_list,
        "tests": tc_list,
        "ac_coverage": ac_cov,
        "feedback": fb_list,
        "themes": thm_list,
        "kb": kb_list,
        "reviews": rev_list,
        "validation": {"errors": errors, "warnings": warnings},
    }

    safe_json = json.dumps(payload).replace("</", "<\\/")
    health_label = "Healthy" if not errors else f"{len(errors)} Error(s)"
    health_cls = "ok" if not errors else "err"

    html_doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>{html.escape(proj_name)} — Factorium Dashboard</title>
<style>
  :root {{
    --bg: #0f172a; --surface: #1e293b; --surface-2: #273549; --text: #f1f5f9;
    --muted: #94a3b8; --border: #334155; --accent: #38bdf8; --ok: #34d399;
    --warn: #fbbf24; --err: #f87171;
  }}
  body.light {{
    --bg: #f8fafc; --surface: #ffffff; --surface-2: #f1f5f9; --text: #0f172a;
    --muted: #475569; --border: #cbd5e1; --accent: #0284c7; --ok: #059669;
    --warn: #d97706; --err: #dc2626;
  }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; font-family: ui-sans-serif, system-ui, -apple-system, sans-serif; background: var(--bg); color: var(--text); line-height: 1.5; }}
  header {{ display: flex; flex-wrap: wrap; gap: 12px; justify-content: space-between; align-items: center; padding: 16px 24px; border-bottom: 1px solid var(--border); background: var(--surface); }}
  h1 {{ margin: 0; font-size: 20px; }}
  .meta {{ font-size: 12px; color: var(--muted); }}
  .controls {{ display: flex; gap: 8px; align-items: center; }}
  input[type=search], select {{ background: var(--surface-2); color: var(--text); border: 1px solid var(--border); border-radius: 6px; padding: 6px 10px; font-size: 13px; }}
  button {{ background: var(--surface-2); color: var(--text); border: 1px solid var(--border); border-radius: 6px; padding: 6px 12px; font-size: 13px; cursor: pointer; }}
  button.active {{ background: var(--accent); color: #0f172a; border-color: var(--accent); font-weight: 600; }}
  main {{ max-width: 1280px; margin: 0 auto; padding: 20px 24px 48px; }}
  .kpis {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 12px; margin-bottom: 20px; }}
  .kpi {{ background: var(--surface); border: 1px solid var(--border); border-radius: 10px; padding: 14px 16px; }}
  .kpi .label {{ font-size: 12px; color: var(--muted); text-transform: uppercase; letter-spacing: 0.04em; }}
  .kpi .val {{ font-size: 26px; font-weight: 700; margin-top: 4px; }}
  .kpi .sub {{ font-size: 12px; color: var(--muted); }}
  .ok {{ color: var(--ok); }} .warn {{ color: var(--warn); }} .err {{ color: var(--err); }}
  .tabs {{ display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 16px; }}
  .panel {{ display: none; }}
  .panel.active {{ display: block; }}
  .board {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 12px; }}
  .col {{ background: var(--surface); border: 1px solid var(--border); border-radius: 10px; padding: 12px; }}
  .col h3 {{ margin: 0 0 10px; font-size: 13px; text-transform: uppercase; color: var(--muted); display: flex; justify-content: space-between; }}
  .card {{ background: var(--surface-2); border: 1px solid var(--border); border-radius: 8px; padding: 10px; margin-bottom: 8px; font-size: 13px; }}
  .badge {{ display: inline-block; font-size: 11px; padding: 2px 7px; border-radius: 999px; background: var(--surface); border: 1px solid var(--border); margin-right: 4px; }}
  table {{ width: 100%; border-collapse: collapse; background: var(--surface); border: 1px solid var(--border); border-radius: 10px; overflow: hidden; font-size: 13px; }}
  th, td {{ text-align: left; padding: 10px 12px; border-bottom: 1px solid var(--border); }}
  th {{ background: var(--surface-2); font-size: 12px; color: var(--muted); text-transform: uppercase; }}
  .phase-bar {{ background: var(--surface); border: 1px solid var(--border); border-radius: 10px; padding: 14px; margin-bottom: 12px; }}
  .progress {{ height: 8px; background: var(--surface-2); border-radius: 999px; overflow: hidden; margin-top: 8px; }}
  .progress > div {{ height: 100%; background: var(--accent); }}
  svg.graph {{ width: 100%; background: var(--surface); border: 1px solid var(--border); border-radius: 10px; margin-bottom: 16px; }}
</style>
</head>
<body>
<header>
  <div>
    <h1>{html.escape(proj_name)} <span class="meta">— Factorium Local Dashboard</span></h1>
    <div class="meta">Generated: {html.escape(generated_at)} &bull; Local-first, zero-hosting workspace</div>
  </div>
  <div class="controls">
    <input id="searchBox" type="search" placeholder="Filter by ID or title..." />
    <button id="themeBtn" type="button">Light / Dark</button>
  </div>
</header>
<main>
  <section class="kpis">
    <div class="kpi"><div class="label">Requirements</div><div class="val">{len(frd_list)}</div><div class="sub">{req_total} REQ-* across {len(ws['overview_docs'])} overview docs</div></div>
    <div class="kpi"><div class="label">Blueprints</div><div class="val">{len(bp_list)}</div><div class="sub">{len(ws['bp_containers'])} cont / {len(ws['bp_components'])} comp / {len(ws['bp_features'])} feat</div></div>
    <div class="kpi"><div class="label">Work Orders</div><div class="val">{wo_done} / {len(wo_list)}</div><div class="sub">Completed across {len(ws['phases'])} phase(s)</div></div>
    <div class="kpi"><div class="label">Test Coverage</div><div class="val">{ac_cov['coverage_pct']}%</div><div class="sub">{len(ac_cov['active_acs']) - len(ac_cov['uncovered_active_acs'])} / {len(ac_cov['active_acs'])} AC-* &bull; {len(tc_list)} test(s)</div></div>
    <div class="kpi"><div class="label">Feedback &amp; Themes</div><div class="val">{len(thm_list)}</div><div class="sub">{len(fb_list)} inbox report(s)</div></div>
    <div class="kpi"><div class="label">Graph Health</div><div class="val {health_cls}">{html.escape(health_label)}</div><div class="sub">{len(warnings)} warning(s)</div></div>
  </section>

  <nav class="tabs" id="tabNav">
    <button class="active" data-tab="board">Work Orders Board</button>
    <button data-tab="roadmap">Phase Roadmap</button>
    <button data-tab="graph">Knowledge Graph</button>
    <button data-tab="tests">Tests &amp; Coverage</button>
    <button data-tab="feedback">Feedback &amp; Themes</button>
    <button data-tab="kb">Knowledge Base &amp; Reviews</button>
  </nav>

  <section id="panel-board" class="panel active"></section>
  <section id="panel-roadmap" class="panel"></section>
  <section id="panel-graph" class="panel"></section>
  <section id="panel-tests" class="panel"></section>
  <section id="panel-feedback" class="panel"></section>
  <section id="panel-kb" class="panel"></section>
</main>

<script>
const DATA = {safe_json};
let query = "";

function esc(s) {{
  return String(s ?? "").replace(/[&<>"]/g, c => ({{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}}[c]));
}}
function matches(text) {{
  return !query || String(text ?? "").toLowerCase().includes(query);
}}

function renderBoard() {{
  const el = document.getElementById("panel-board");
  const cols = DATA.statuses.map(st => {{
    const items = DATA.work_orders.filter(w => w.status === st && (matches(w.id) || matches(w.title)));
    const cards = items.map(w => `
      <div class="card">
        <div><strong>${{esc(w.id)}}</strong> &bull; <span class="badge">${{esc(w.priority)}}</span><span class="badge">${{esc(w.type)}}</span></div>
        <div style="margin:4px 0">${{esc(w.title)}}</div>
        <div class="meta">Phase ${{esc(w.phase ?? "-")}} &bull; ${{esc(w.assignee)}}</div>
        ${{w.blocked_by.length ? `<div class="meta err">Blocked by: ${{esc(w.blocked_by.join(", "))}}</div>` : ""}}
      </div>`).join("") || `<div class="meta">No items</div>`;
    return `<div class="col"><h3><span>${{esc(st)}}</span><span>${{items.length}}</span></h3>${{cards}}</div>`;
  }}).join("");
  el.innerHTML = `<div class="board">${{cols}}</div>`;
}}

function renderRoadmap() {{
  const el = document.getElementById("panel-roadmap");
  let out = "";
  if (DATA.missions && DATA.missions.length) {{
    out += "<h3>Mission Control</h3>";
    out += DATA.missions.filter(m => matches(m.id) || matches(m.title)).map(m => `
      <div class="phase-bar">
        <div style="display:flex;justify-content:space-between;align-items:center">
          <strong>${{esc(m.id)}}: ${{esc(m.title)}}</strong>
          <span class="badge">${{esc(m.status)}}</span>
        </div>
        <div class="meta">${{m.completed_children}}/${{m.total_children}} child WOs completed (${{m.progress_pct}}%) &bull; Blocked: ${{m.blocked_children}} ${{m.repos.length ? "&bull; Repos: " + esc(m.repos.join(", ")) : ""}}</div>
        <div class="progress"><div style="width:${{m.progress_pct}}%"></div></div>
        ${{m.critical_blockers.length ? `<div class="meta err" style="margin-top:6px">Critical blockers: ${{esc(m.critical_blockers.join(", "))}}</div>` : ""}}
      </div>`).join("");
    out += "<h3 style='margin-top:20px'>Phases</h3>";
  }}
  if (!DATA.phases.length) {{
    el.innerHTML = out + "<p class='meta'>No phases defined in phases.yaml.</p>";
    return;
  }}
  out += DATA.phases.map(p => {{
    const wos = DATA.work_orders.filter(w => String(w.phase) === String(p.number) && (matches(w.id) || matches(w.title)));
    const done = wos.filter(w => w.status === "completed").length;
    const pct = wos.length ? Math.round((done / wos.length) * 100) : 0;
    return `<div class="phase-bar">
      <div style="display:flex;justify-content:space-between;align-items:center">
        <strong>Phase ${{esc(p.number)}}: ${{esc(p.title)}}</strong>
        <span class="badge">${{esc(p.status)}}</span>
      </div>
      <div class="meta">${{esc(p.start_date || "")}} &rarr; ${{esc(p.end_date || "TBD")}} &bull; ${{done}}/${{wos.length}} completed (${{pct}}%)</div>
      <div class="progress"><div style="width:${{pct}}%"></div></div>
      <div style="margin-top:10px">${{wos.map(w => `<span class="badge">${{esc(w.id)}} (${{esc(w.status)}})</span>`).join(" ")}}</div>
    </div>`;
  }}).join("");
  el.innerHTML = out;
}}

function renderGraph() {{
  const el = document.getElementById("panel-graph");
  const svgHeight = Math.max(180, Math.max(DATA.frds.length, DATA.blueprints.length, DATA.work_orders.length) * 44 + 40);
  const colX = [20, 320, 640];
  let nodesSvg = "";
  DATA.frds.forEach((f, i) => {{
    const y = 30 + i * 44;
    nodesSvg += `<rect x="${{colX[0]}}" y="${{y}}" width="240" height="30" rx="6" fill="#1e3a5f" stroke="#38bdf8"/><text x="${{colX[0]+10}}" y="${{y+19}}" fill="#f1f5f9" font-size="12">${{esc(f.id)}} (${{f.req_count}} REQ)</text>`;
  }});
  DATA.blueprints.slice(0, 10).forEach((b, i) => {{
    const y = 30 + i * 44;
    nodesSvg += `<rect x="${{colX[1]}}" y="${{y}}" width="250" height="30" rx="6" fill="#2e1065" stroke="#a78bfa"/><text x="${{colX[1]+10}}" y="${{y+19}}" fill="#f1f5f9" font-size="12">${{esc(b.id)}} [${{esc(b.category)}}]</text>`;
  }});
  DATA.work_orders.forEach((w, i) => {{
    const y = 30 + i * 44;
    nodesSvg += `<rect x="${{colX[2]}}" y="${{y}}" width="240" height="30" rx="6" fill="#064e3b" stroke="#34d399"/><text x="${{colX[2]+10}}" y="${{y+19}}" fill="#f1f5f9" font-size="12">${{esc(w.id)}} (${{esc(w.status)}})</text>`;
  }});
  const rows = DATA.frds.filter(f => matches(f.id) || matches(f.title)).map(f => {{
    const linkedWos = DATA.work_orders.filter(w => w.requirements.includes(f.id) || w.blueprints.includes(f.blueprint)).map(w => w.id);
    return `<tr><td>${{esc(f.id)}}</td><td>${{esc(f.title)}}</td><td>${{f.req_count}}</td><td>${{esc(f.blueprint)}}</td><td>${{esc(linkedWos.join(", ") || "-")}}</td></tr>`;
  }}).join("");
  el.innerHTML = `<svg class="graph" viewBox="0 0 920 ${{svgHeight}}">${{nodesSvg}}</svg>
    <table><thead><tr><th>FRD</th><th>Title</th><th>REQ Count</th><th>Paired Blueprint</th><th>Work Orders</th></tr></thead><tbody>${{rows}}</tbody></table>`;
}}

function renderFeedback() {{
  const el = document.getElementById("panel-feedback");
  const thmRows = DATA.themes.filter(t => matches(t.id) || matches(t.title)).map(t =>
    `<tr><td>${{esc(t.id)}}</td><td>${{esc(t.title)}}</td><td>${{esc(t.type)}}</td><td>${{esc(t.priority)}}</td><td>${{esc(t.status)}}</td><td>${{t.quotes}}</td><td>${{esc(t.work_orders.join(", ") || "-")}}</td></tr>`
  ).join("");
  const fbRows = DATA.feedback.filter(f => matches(f.id) || matches(f.title)).map(f =>
    `<tr><td>${{esc(f.id)}}</td><td>${{esc(f.title)}}</td><td>${{esc(f.status)}}</td><td>${{esc(f.email)}}</td><td>${{esc(f.themes.join(", ") || "-")}}</td></tr>`
  ).join("");
  el.innerHTML = `<h3>Themes</h3><table><thead><tr><th>ID</th><th>Title</th><th>Type</th><th>Priority</th><th>Status</th><th>Quotes</th><th>Work Orders</th></tr></thead><tbody>${{thmRows}}</tbody></table>
    <h3 style="margin-top:20px">Feedback Inbox</h3><table><thead><tr><th>ID</th><th>Title</th><th>Status</th><th>Submitter</th><th>Themes</th></tr></thead><tbody>${{fbRows}}</tbody></table>`;
}}

function renderKb() {{
  const el = document.getElementById("panel-kb");
  const kbRows = DATA.kb.filter(k => matches(k.id) || matches(k.title)).map(k =>
    `<tr><td>${{esc(k.id)}}</td><td>${{esc(k.category)}}</td><td>${{esc(k.title)}}</td><td>${{esc(k.date)}}</td><td>${{esc(k.file)}}</td></tr>`
  ).join("");
  const revRows = DATA.reviews.map(r =>
    `<tr><td>${{esc(r.file)}}</td><td>${{esc(r.title)}}</td><td>${{esc(r.date)}}</td><td>${{esc(r.status)}}</td></tr>`
  ).join("") || "<tr><td colspan='4' class='meta'>No drift or review reports yet.</td></tr>";
  const valIssues = [...DATA.validation.errors.map(e => `<li class='err'>${{esc(e)}}</li>`), ...DATA.validation.warnings.map(w => `<li class='warn'>${{esc(w)}}</li>`)].join("") || "<li class='ok'>All graph validation checks passed.</li>";
  el.innerHTML = `<h3>Validation Summary</h3><ul>${{valIssues}}</ul>
    <h3>Knowledge Base</h3><table><thead><tr><th>ID</th><th>Category</th><th>Title</th><th>Date</th><th>Path</th></tr></thead><tbody>${{kbRows}}</tbody></table>
    <h3 style="margin-top:20px">Drift &amp; Architecture Reviews</h3><table><thead><tr><th>File</th><th>Title</th><th>Date</th><th>Status</th></tr></thead><tbody>${{revRows}}</tbody></table>`;
}}

function renderTests() {{
  const el = document.getElementById("panel-tests");
  const cov = DATA.ac_coverage || {{active_acs: [], uncovered_active_acs: [], coverage_pct: 100}};
  const uncoveredHtml = (cov.uncovered_active_acs || []).length
    ? `<div class="phase-bar"><strong class="warn">Uncovered Active Acceptance Criteria:</strong> <div style="margin-top:8px">${{cov.uncovered_active_acs.map(a => `<span class="badge warn">${{esc(a)}}</span>`).join(" ")}}</div></div>`
    : `<div class="phase-bar"><strong class="ok">All ${{cov.active_acs.length}} active AC-* criteria are covered by test cases.</strong></div>`;
  const tcRows = (DATA.tests || []).filter(t => matches(t.id) || matches(t.title)).map(t =>
    `<tr><td>${{esc(t.id)}}</td><td>${{esc(t.title)}}</td><td>${{esc(t.type)}}</td><td>${{esc(t.status)}}</td><td>${{esc((t.acceptance_criteria || []).join(", ") || "-")}}</td><td>${{t.test_links}}</td><td>${{esc(t.last_run || "-")}}</td></tr>`
  ).join("") || "<tr><td colspan='7' class='meta'>No test cases in .factorium/tests/ yet.</td></tr>";
  el.innerHTML = `${{uncoveredHtml}}<h3>Test Cases</h3><table><thead><tr><th>ID</th><th>Title</th><th>Type</th><th>Status</th><th>Acceptance Criteria</th><th>Links</th><th>Last Run</th></tr></thead><tbody>${{tcRows}}</tbody></table>`;
}}

function renderAll() {{ renderBoard(); renderRoadmap(); renderGraph(); renderTests(); renderFeedback(); renderKb(); }}
document.getElementById("tabNav").addEventListener("click", e => {{
  if (e.target.tagName !== "BUTTON") return;
  document.querySelectorAll("#tabNav button").forEach(b => b.classList.remove("active"));
  document.querySelectorAll(".panel").forEach(p => p.classList.remove("active"));
  e.target.classList.add("active");
  document.getElementById("panel-" + e.target.dataset.tab).classList.add("active");
}});
document.getElementById("searchBox").addEventListener("input", e => {{
  query = e.target.value.trim().toLowerCase();
  renderAll();
}});
document.getElementById("themeBtn").addEventListener("click", () => document.body.classList.toggle("light"));
renderAll();
</script>
</body>
</html>
"""

    out_path = Path(args.out) if args.out else (fdir / "dashboard.html")
    out_path.write_text(html_doc, encoding="utf-8")
    print(f"Generated dashboard at {out_path}")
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
    if fdir_exists:
        errors, warnings = validate_workspace(fdir, check_code_links=True)
        cfg = load_config(fdir)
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
        "hooks_path": hooks_path or None,
        "ci_workflows": ci_workflows,
        "repositories": repos_out,
        "validation": {"errors": errors, "warnings": warnings},
    }
    healthy = py_ok and fdir_exists and len(errors) == 0

    if args.json:
        print(json.dumps(report, indent=2))
        return 0 if healthy else 1

    print(f"Factorium Doctor ({fdir})")
    print(f"- Python: {py_ver} ({'OK' if py_ok else 'REQUIRES 3.9+'})")
    print(f"- Git: {'OK' if git_available else 'MISSING'} | Work tree: {'yes' if in_git_repo else 'no'}")
    print(f"- Workspace: {'present' if fdir_exists else 'MISSING'}")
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
# Argument Parser
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="factorium", description="Zero-dependency local-first Software Factory CLI")
    sub = p.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="Initialize a .factorium workspace")
    p_init.add_argument("--dir", help="Target .factorium directory")
    p_init.add_argument("--name", help="Project name")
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

    p_dash = sub.add_parser("dashboard", help="Generate self-contained HTML dashboard")
    p_dash.add_argument("--out", help="Output HTML path (defaults to .factorium/dashboard.html)")
    p_dash.add_argument("--dir", help="Target .factorium directory")
    p_dash.set_defaults(func=cmd_dashboard)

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

    return p


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except FileNotFoundError as exc:
        if getattr(args, "json", False):
            print(json.dumps({"error": str(exc)}))
        else:
            print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
