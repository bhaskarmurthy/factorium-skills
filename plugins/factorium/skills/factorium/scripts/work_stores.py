#!/usr/bin/env python3
"""Factorium work stores — where Work Orders, Feedback, Themes, phases and execution artifacts live.

Providers:
  - local   : Markdown files under `.factorium/` (default, unchanged behavior)
  - github  : GitHub Issues (REST + GraphQL, token from GH_TOKEN / GITHUB_TOKEN / `gh auth token`)
  - linear  : Linear (GraphQL, token from LINEAR_API_KEY)

Python 3.9+ standard library only. Project docs (requirements, blueprints, KB, tests) always stay local.

Offline testing: set FACTORIUM_FAKE_TRACKER=/path/state.json to replace the network clients with
JSON-file-backed fakes that behave like the GitHub / Linear APIs.
"""

from __future__ import annotations

import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

KIND_WO = "work_order"
KIND_FB = "feedback"
KIND_THM = "theme"

KIND_ALIASES = {
    "work-order": KIND_WO, "work_order": KIND_WO, "wo": KIND_WO,
    "feedback": KIND_FB, "fb": KIND_FB,
    "theme": KIND_THM, "thm": KIND_THM,
}

ARTIFACTS = ("checklist", "context", "plan", "review-log")
LOCAL_ARTIFACT_FILES = {
    "checklist": "checklist.md",
    "context": "context.md",
    "plan": "implementation-plan.md",
    "review-log": "review-log.md",
}

# Fields stored in the visible "Factorium links" block of a tracker issue body.
LINK_FIELDS: Dict[str, List[str]] = {
    KIND_WO: ["requirements", "blueprints", "knowledge_base", "feedback", "themes"],
    KIND_FB: ["themes", "work_orders", "end_user_ref"],
    KIND_THM: ["feature_req", "feedback_items", "work_orders"],
}
SCALAR_LINK_FIELDS = {"feature_req", "end_user_ref"}
DEP_FIELDS = ["parent", "blocked_by"]

LABEL_FEEDBACK = "factorium:feedback"
LABEL_THEME = "factorium:theme"
STATUS_PREFIX = "status:"
PRIORITY_PREFIX = "priority:"
TYPE_PREFIX = "type:"
MANAGED_PREFIXES = (STATUS_PREFIX, PRIORITY_PREFIX, TYPE_PREFIX, "factorium:")

LINKS_START = "<!-- factorium:links:start -->"
LINKS_END = "<!-- factorium:links:end -->"
CHECK_START = "<!-- factorium:checklist:start -->"
CHECK_END = "<!-- factorium:checklist:end -->"
COMMENT_LIMIT = 60000

WO_STATUSES_DEFAULT = ["backlog", "blocked", "ready", "in_progress", "in_review", "completed", "canceled"]
PRIORITIES = ["no_priority", "urgent", "high", "medium", "low"]
LINEAR_PRIORITY = {"no_priority": 0, "urgent": 1, "high": 2, "medium": 3, "low": 4}
LINEAR_PRIORITY_REV = {v: k for k, v in LINEAR_PRIORITY.items()}
WO_TYPES = ["build", "fix", "requirements", "blueprint", "knowledge_base", "other"]
THEME_TYPES = ["bug", "feature", "enhancement", "other"]
FB_STATUSES = ["to_process", "processed", "ignored"]
THEME_STATUSES = ["unresolved", "planned", "declined", "resolved"]

LABEL_COLORS = {"status": "c5def5", "priority": "fbca04", "type": "0e8a16", "factorium": "5319e7"}
PHASE_TITLE_RE = re.compile(r"^\s*Phase\s+(\d+)\s*[:\-–—]?\s*(.*)$", re.IGNORECASE)
REVIEW_VERDICT_RE = re.compile(r"Verdict:?\**:?\s*[\*_]*\s*(APPROVED|CHANGES_REQUESTED)(?![A-Za-z0-9])")


class TrackerError(Exception):
    """Raised when a tracker is unreachable, misconfigured, or rejects a request."""


def utc_now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def normalize_kind(raw: str) -> str:
    k = KIND_ALIASES.get(str(raw).strip().lower())
    if not k:
        raise ValueError(f"Unknown record kind '{raw}' (expected work-order, feedback, or theme)")
    return k


def make_record(kind: str, ref: str, fm: Dict[str, Any], body: str, url: str = "", path: Optional[Path] = None) -> Dict[str, Any]:
    return {"path": path, "ref": ref, "url": url, "kind": kind, "fm": fm, "body": body, "fm_error": None}


def review_verdict(text: str) -> Optional[str]:
    found = REVIEW_VERDICT_RE.findall(text or "")
    return found[-1] if found else None


def redact_email(email: str) -> str:
    digest = hashlib.sha256(email.strip().lower().encode("utf-8")).hexdigest()
    return f"user-{digest[:8]}"


# ---------------------------------------------------------------------------
# Issue body helpers (links block + checklist block)
# ---------------------------------------------------------------------------

def _extract_block(body: str, start: str, end: str) -> Tuple[Optional[str], str]:
    si = body.find(start)
    if si < 0:
        return None, body
    ei = body.find(end, si + len(start))
    if ei < 0:
        return None, body
    inner = body[si + len(start):ei].strip("\n")
    rest = (body[:si].rstrip() + "\n\n" + body[ei + len(end):].lstrip()).strip()
    return inner, rest


def _fmt_link_value(v: Any) -> str:
    if v is None or v == "" or v == []:
        return ""
    if isinstance(v, list):
        return ", ".join(str(x) for x in v if str(x).strip())
    return str(v)


def render_links(kind: str, fm: Dict[str, Any], extra_fields: Optional[List[str]] = None) -> str:
    fields = list(LINK_FIELDS[kind]) + list(extra_fields or [])
    lines = []
    for f in fields:
        val = _fmt_link_value(fm.get(f))
        if val:
            lines.append(f"- **{f}:** {val}")
    if not lines:
        return ""
    return "\n".join([LINKS_START, "### Factorium links", "", *lines, LINKS_END])


def parse_links(inner: Optional[str]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    if not inner:
        return out
    for ln in inner.splitlines():
        m = re.match(r"^\s*-\s+\**([a-z_]+):?\**:?\s*(.*)$", ln)
        if not m:
            continue
        key, raw = m.group(1), m.group(2).strip()
        if raw.lower() in ("", "_none_", "none", "-"):
            vals: List[str] = []
        else:
            vals = [x.strip().strip("`") for x in raw.split(",") if x.strip()]
        out[key] = (vals[0] if vals else None) if key in SCALAR_LINK_FIELDS or key == "parent" else vals
    return out


def split_body(body: str) -> Tuple[str, Dict[str, Any], Optional[str]]:
    body = body or ""
    links_inner, rest = _extract_block(body, LINKS_START, LINKS_END)
    checklist, rest = _extract_block(rest, CHECK_START, CHECK_END)
    return rest.strip(), parse_links(links_inner), checklist


def compose_body(visible: str, links_md: str, checklist: Optional[str]) -> str:
    parts = [visible.strip()] if visible and visible.strip() else []
    if links_md:
        parts.append(links_md)
    if checklist is not None:
        parts.append(f"{CHECK_START}\n{checklist.strip()}\n{CHECK_END}")
    return "\n\n".join(parts).strip() + "\n"


def demote_headings(md: str) -> str:
    return re.sub(r"^(#{1,5}) ", lambda m: "#" + m.group(1) + " ", md, flags=re.MULTILINE)


def comment_marker(name: str, extra: str = "") -> str:
    return f"<!-- factorium:{name}{(' ' + extra) if extra else ''} -->"


def _comment_kind(body: str) -> Optional[str]:
    m = re.match(r"^\s*<!-- factorium:(context|plan|review)\b", body or "")
    return m.group(1) if m else None


def _strip_marker(body: str) -> str:
    return re.sub(r"^\s*<!-- factorium:[^>]*-->\s*\n?", "", body or "", count=1)


# ---------------------------------------------------------------------------
# Base store
# ---------------------------------------------------------------------------

class WorkStore:
    provider = "local"
    is_tracker = False

    def __init__(self, fdir: Path, cfg: Dict[str, Any], H: Any) -> None:
        self.fdir = fdir
        self.cfg = cfg
        self.H = H
        self.store_cfg = ((cfg.get("stores") or {}).get("work") or {}) if isinstance(cfg.get("stores"), dict) else {}

    # --- identity ---------------------------------------------------------
    def normalize_ref(self, raw: str) -> str:
        raise NotImplementedError

    def describe(self) -> str:
        return self.provider

    def valid_wo_statuses(self) -> List[str]:
        return list(self.H.valid_statuses_from_config(self.cfg))

    def default_status(self) -> str:
        return str(self.cfg.get("default_status") or "backlog")

    def sanitize_feedback_fm(self, fm: Dict[str, Any]) -> Tuple[Dict[str, Any], bool]:
        return dict(fm), False

    # --- records ----------------------------------------------------------
    def load(self) -> Dict[str, List[Dict[str, Any]]]:
        raise NotImplementedError

    def get(self, ref: str) -> Optional[Dict[str, Any]]:
        raise NotImplementedError

    def create(self, kind: str, fm: Dict[str, Any], body: str) -> str:
        raise NotImplementedError

    def update(self, ref: str, patch: Dict[str, Any], body: Optional[str] = None) -> None:
        raise NotImplementedError

    # --- execution artifacts -----------------------------------------------
    def get_artifact(self, ref: str, name: str) -> Optional[str]:
        raise NotImplementedError

    def put_artifact(self, ref: str, name: str, text: str) -> None:
        raise NotImplementedError

    def add_review(self, ref: str, text: str) -> int:
        raise NotImplementedError

    def list_reviews(self, ref: str) -> List[str]:
        raise NotImplementedError

    def has_execution(self, ref: str) -> bool:
        return any(self.get_artifact(ref, a) is not None for a in ("checklist", "context", "plan"))

    # --- phases -------------------------------------------------------------
    def upsert_phase(self, number: int, title: str, goal: str = "", start_date: str = "", end_date: str = "", status: str = "") -> str:
        raise NotImplementedError

    # --- health -------------------------------------------------------------
    def check_access(self) -> Dict[str, Any]:
        return {"ok": True, "detail": "local files"}

    def setup_actions(self) -> List[str]:
        return []

    def apply_setup(self) -> List[str]:
        return []


# ---------------------------------------------------------------------------
# Local store (files under .factorium/)
# ---------------------------------------------------------------------------

class LocalWorkStore(WorkStore):
    provider = "local"

    KIND_DIRS = {KIND_WO: ("work-orders",), KIND_FB: ("feedback", "inbox"), KIND_THM: ("feedback", "themes")}
    KIND_PREFIX = {KIND_WO: "WO", KIND_FB: "FB", KIND_THM: "THM"}
    KIND_COUNTER = {KIND_WO: "work_order", KIND_FB: "feedback", KIND_THM: "theme"}

    def normalize_ref(self, raw: str) -> str:
        up = str(raw).strip().upper()
        if re.match(r"^(WO|FB|THM)-", up):
            return up
        return f"WO-{up}"

    def _dir(self, kind: str) -> Path:
        return self.fdir.joinpath(*self.KIND_DIRS[kind])

    def _records(self, kind: str) -> List[Dict[str, Any]]:
        recs = self.H.load_markdown_records(self._dir(kind), recursive=False)
        for r in recs:
            r["kind"] = kind
            r["ref"] = str(r["fm"].get("id") or r["path"].stem)
            r["url"] = ""
        return recs

    def load(self) -> Dict[str, List[Dict[str, Any]]]:
        phases: List[Dict[str, Any]] = []
        phases_path = self.fdir / "work-orders" / "phases.yaml"
        if phases_path.is_file():
            pdata = self.H.parse_yaml(phases_path.read_text(encoding="utf-8"))
            if isinstance(pdata, dict) and isinstance(pdata.get("phases"), list):
                phases = [x for x in pdata["phases"] if isinstance(x, dict)]
        return {
            "work_orders": self._records(KIND_WO),
            "feedback_items": self._records(KIND_FB),
            "themes": self._records(KIND_THM),
            "phases": phases,
        }

    def get(self, ref: str) -> Optional[Dict[str, Any]]:
        ref = self.normalize_ref(ref)
        for kind in (KIND_WO, KIND_FB, KIND_THM):
            for r in self._records(kind):
                if r["ref"] == ref:
                    return r
        return None

    def _next_id(self, kind: str) -> str:
        prefix = self.KIND_PREFIX[kind]
        counters = self.cfg.setdefault("counters", {})
        key = self.KIND_COUNTER[kind]
        cur = max(int(counters.get(key) or 0), self.H._max_num_from_files(self._dir(kind), prefix))
        nxt = cur + 1
        counters[key] = nxt
        self.H.save_config(self.fdir, self.cfg)
        return f"{prefix}-{nxt:03d}"

    def create(self, kind: str, fm: Dict[str, Any], body: str) -> str:
        new_id = self._next_id(kind)
        title = str(fm.get("title") or new_id)
        out_fm = {"id": new_id, **{k: v for k, v in fm.items() if k != "id"}}
        target_dir = self._dir(kind)
        target_dir.mkdir(parents=True, exist_ok=True)
        path = target_dir / f"{new_id}-{self.H.slugify(title)[:60]}.md"
        path.write_text(f"---\n{self.H.dump_yaml(out_fm)}\n---\n\n{(body or '').strip()}\n", encoding="utf-8")
        return new_id

    def update(self, ref: str, patch: Dict[str, Any], body: Optional[str] = None) -> None:
        rec = self.get(ref)
        if not rec:
            raise TrackerError(f"Record '{ref}' not found")
        fm = dict(rec["fm"])
        fm.update(patch)
        if "updated_at" in fm or rec["kind"] in (KIND_WO, KIND_THM):
            fm["updated_at"] = datetime.date.today().isoformat()
        new_body = rec["body"] if body is None else body
        rec["path"].write_text(f"---\n{self.H.dump_yaml(fm)}\n---\n\n{new_body.strip()}\n", encoding="utf-8")

    def _exec_dir(self, ref: str) -> Path:
        return self.fdir / "work-orders" / "execution" / self.normalize_ref(ref)

    def get_artifact(self, ref: str, name: str) -> Optional[str]:
        p = self._exec_dir(ref) / LOCAL_ARTIFACT_FILES[name]
        return p.read_text(encoding="utf-8") if p.is_file() else None

    def put_artifact(self, ref: str, name: str, text: str) -> None:
        if name == "review-log":
            raise TrackerError("Use add-review to append review rounds")
        d = self._exec_dir(ref)
        d.mkdir(parents=True, exist_ok=True)
        (d / LOCAL_ARTIFACT_FILES[name]).write_text(text, encoding="utf-8")

    def add_review(self, ref: str, text: str) -> int:
        d = self._exec_dir(ref)
        d.mkdir(parents=True, exist_ok=True)
        p = d / LOCAL_ARTIFACT_FILES["review-log"]
        existing = p.read_text(encoding="utf-8") if p.is_file() else f"# Review Log: {self.normalize_ref(ref)}\n"
        p.write_text(existing.rstrip() + "\n\n---\n\n" + text.strip() + "\n", encoding="utf-8")
        return len(re.findall(r"^## Round \d+", p.read_text(encoding="utf-8"), flags=re.MULTILINE)) or 1

    def list_reviews(self, ref: str) -> List[str]:
        t = self.get_artifact(ref, "review-log")
        return [t] if t else []

    def upsert_phase(self, number: int, title: str, goal: str = "", start_date: str = "", end_date: str = "", status: str = "") -> str:
        p = self.fdir / "work-orders" / "phases.yaml"
        data = self.H.parse_yaml(p.read_text(encoding="utf-8")) if p.is_file() else {}
        phases = data.get("phases") if isinstance(data, dict) and isinstance(data.get("phases"), list) else []
        entry = next((x for x in phases if isinstance(x, dict) and str(x.get("number")) == str(number)), None)
        if entry is None:
            entry = {"number": int(number), "title": title, "status": status or "planned", "start_date": start_date, "end_date": end_date, "goal": goal}
            phases.append(entry)
        else:
            for k, v in (("title", title), ("goal", goal), ("start_date", start_date), ("end_date", end_date), ("status", status)):
                if v:
                    entry[k] = v
        phases.sort(key=lambda x: int(x.get("number") or 0))
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(self.H.dump_yaml({"phases": phases}) + "\n", encoding="utf-8")
        return str(number)


# ---------------------------------------------------------------------------
# Tracker store base (shared by GitHub & Linear)
# ---------------------------------------------------------------------------

class TrackerWorkStore(WorkStore):
    is_tracker = True
    deps_native = True

    def __init__(self, fdir: Path, cfg: Dict[str, Any], H: Any) -> None:
        super().__init__(fdir, cfg, H)
        self._cache: Optional[Dict[str, List[Dict[str, Any]]]] = None
        self._raw_by_ref: Dict[str, Dict[str, Any]] = {}

    # Provider hooks ---------------------------------------------------------
    def _list_raw(self) -> List[Dict[str, Any]]:
        raise NotImplementedError

    def _get_raw(self, ref: str) -> Optional[Dict[str, Any]]:
        raise NotImplementedError

    def _map_raw(self, raw: Dict[str, Any]) -> Tuple[str, str, Dict[str, Any], str, str]:
        """Return (kind, ref, native_fm, body, url)."""
        raise NotImplementedError

    def _create_raw(self, kind: str, fm: Dict[str, Any], body: str) -> Dict[str, Any]:
        raise NotImplementedError

    def _update_raw(self, raw: Dict[str, Any], kind: str, fm: Dict[str, Any], body: str) -> None:
        raise NotImplementedError

    def _set_parent(self, raw: Dict[str, Any], current: Optional[str], new: Optional[str]) -> None:
        raise NotImplementedError

    def _set_blocked_by(self, raw: Dict[str, Any], current: List[str], new: List[str]) -> None:
        raise NotImplementedError

    def _list_comments(self, raw: Dict[str, Any]) -> List[Dict[str, Any]]:
        raise NotImplementedError

    def _create_comment(self, raw: Dict[str, Any], body: str) -> None:
        raise NotImplementedError

    def _update_comment(self, raw: Dict[str, Any], comment_id: Any, body: str) -> None:
        raise NotImplementedError

    def _update_body(self, raw: Dict[str, Any], body: str) -> None:
        raise NotImplementedError

    def _phases(self) -> List[Dict[str, Any]]:
        raise NotImplementedError

    # Shared logic -------------------------------------------------------------
    def _link_fields(self, kind: str) -> List[str]:
        extra = [] if (self.deps_native or kind != KIND_WO) else DEP_FIELDS
        return list(LINK_FIELDS[kind]) + extra

    def _to_record(self, raw: Dict[str, Any]) -> Dict[str, Any]:
        kind, ref, fm, body, url = self._map_raw(raw)
        _, links, _ = split_body(body)
        for f in self._link_fields(kind):
            if f in links:
                fm[f] = links[f]
            elif f not in fm:
                fm[f] = None if (f in SCALAR_LINK_FIELDS or f == "parent") else []
        self._raw_by_ref[ref] = raw
        return make_record(kind, ref, fm, body, url=url)

    def load(self) -> Dict[str, List[Dict[str, Any]]]:
        if self._cache is not None:
            return self._cache
        out: Dict[str, List[Dict[str, Any]]] = {"work_orders": [], "feedback_items": [], "themes": [], "phases": []}
        for raw in self._list_raw():
            rec = self._to_record(raw)
            key = {KIND_WO: "work_orders", KIND_FB: "feedback_items", KIND_THM: "themes"}[rec["kind"]]
            out[key].append(rec)
        out["phases"] = self._phases()
        self._cache = out
        return out

    def get(self, ref: str) -> Optional[Dict[str, Any]]:
        ref = self.normalize_ref(ref)
        raw = self._get_raw(ref)
        return self._to_record(raw) if raw else None

    def _require(self, ref: str) -> Dict[str, Any]:
        rec = self.get(ref)
        if not rec:
            raise TrackerError(f"{self.provider}: record '{ref}' not found")
        return rec

    def _norm_list(self, vals: Any) -> List[str]:
        if vals is None or vals == "":
            return []
        if not isinstance(vals, list):
            vals = [vals]
        return [self.normalize_ref(v) for v in vals if str(v).strip()]

    def _norm_deps(self, fm: Dict[str, Any]) -> None:
        if fm.get("parent") not in (None, ""):
            fm["parent"] = self.normalize_ref(fm["parent"])
        else:
            fm["parent"] = None
        fm["blocked_by"] = self._norm_list(fm.get("blocked_by"))

    def _compose(self, kind: str, fm: Dict[str, Any], visible: str, checklist: Optional[str]) -> str:
        return compose_body(visible, render_links(kind, fm, [] if self.deps_native or kind != KIND_WO else DEP_FIELDS), checklist)

    def create(self, kind: str, fm: Dict[str, Any], body: str) -> str:
        fm = dict(fm)
        fm.pop("id", None)
        if kind == KIND_WO:
            self._norm_deps(fm)
        elif kind == KIND_FB:
            fm, _ = self.sanitize_feedback_fm(fm)
        visible, _, checklist = split_body(body or "")
        raw = self._create_raw(kind, fm, self._compose(kind, fm, visible, checklist))
        rec = self._to_record(raw)
        if kind == KIND_WO and self.deps_native:
            if fm.get("parent"):
                self._set_parent(raw, None, fm["parent"])
            if fm.get("blocked_by"):
                self._set_blocked_by(raw, [], fm["blocked_by"])
        self._cache = None
        return rec["ref"]

    def update(self, ref: str, patch: Dict[str, Any], body: Optional[str] = None) -> None:
        rec = self._require(ref)
        raw = self._raw_by_ref[rec["ref"]]
        kind = rec["kind"]
        old = dict(rec["fm"])
        fm = dict(old)
        fm.update({k: v for k, v in patch.items() if k != "id"})
        if kind == KIND_WO:
            self._norm_deps(fm)
        elif kind == KIND_FB:
            fm, _ = self.sanitize_feedback_fm(fm)
        visible, _, checklist = split_body(rec["body"])
        if body is not None:
            new_visible, _, new_check = split_body(body)
            visible = new_visible
            if new_check is not None:
                checklist = new_check
        self._update_raw(raw, kind, fm, self._compose(kind, fm, visible, checklist))
        if kind == KIND_WO and self.deps_native:
            if "parent" in patch and (old.get("parent") or None) != (fm.get("parent") or None):
                self._set_parent(raw, old.get("parent") or None, fm.get("parent") or None)
            if "blocked_by" in patch and sorted(old.get("blocked_by") or []) != sorted(fm["blocked_by"]):
                self._set_blocked_by(raw, list(old.get("blocked_by") or []), fm["blocked_by"])
        self._cache = None

    # Execution artifacts ---------------------------------------------------------
    def _factorium_comments(self, raw: Dict[str, Any]) -> List[Dict[str, Any]]:
        return [c for c in self._list_comments(raw) if _comment_kind(c.get("body", ""))]

    def get_artifact(self, ref: str, name: str) -> Optional[str]:
        rec = self._require(ref)
        raw = self._raw_by_ref[rec["ref"]]
        if name == "checklist":
            return split_body(rec["body"])[2]
        if name == "review-log":
            reviews = self.list_reviews(ref)
            return ("\n\n---\n\n".join(reviews) + "\n") if reviews else None
        want = "context" if name == "context" else "plan"
        for c in self._factorium_comments(raw):
            if _comment_kind(c["body"]) == want:
                return _strip_marker(c["body"])
        return None

    def put_artifact(self, ref: str, name: str, text: str) -> None:
        if name == "review-log":
            raise TrackerError("Use add-review to append review rounds")
        if len(text) > COMMENT_LIMIT:
            raise TrackerError(f"{name} is {len(text)} characters; trackers limit this to {COMMENT_LIMIT}. Trim it.")
        rec = self._require(ref)
        raw = self._raw_by_ref[rec["ref"]]
        if name == "checklist":
            visible, _, _ = split_body(rec["body"])
            self._update_body(raw, self._compose(rec["kind"], rec["fm"], visible, text))
            self._cache = None
            return
        want = "context" if name == "context" else "plan"
        extra = ""
        if want == "plan":
            pm = re.findall(r"\b(PLAN_APPROVED|PLAN_CHANGES_REQUESTED)\b", text)
            if pm:
                extra = f"verdict={pm[-1]}"
        body = comment_marker(want, extra) + "\n" + text.strip() + "\n"
        for c in self._factorium_comments(raw):
            if _comment_kind(c["body"]) == want:
                self._update_comment(raw, c["id"], body)
                self._cache = None
                return
        self._create_comment(raw, body)
        self._cache = None

    def list_reviews(self, ref: str) -> List[str]:
        rec = self._require(ref)
        raw = self._raw_by_ref[rec["ref"]]
        return [_strip_marker(c["body"]) for c in self._factorium_comments(raw) if _comment_kind(c["body"]) == "review"]

    def add_review(self, ref: str, text: str) -> int:
        if len(text) > COMMENT_LIMIT:
            raise TrackerError(f"Review round is {len(text)} characters; limit is {COMMENT_LIMIT}. Trim it.")
        rec = self._require(ref)
        raw = self._raw_by_ref[rec["ref"]]
        n = len(self.list_reviews(ref)) + 1
        verdict = review_verdict(text) or "PENDING"
        self._create_comment(raw, comment_marker("review", f"round={n} verdict={verdict}") + "\n" + text.strip() + "\n")
        self._cache = None
        return n

    def has_execution(self, ref: str) -> bool:
        rec = self._require(ref)
        if split_body(rec["body"])[2] is not None:
            return True
        return bool(self._factorium_comments(self._raw_by_ref[rec["ref"]]))


# ---------------------------------------------------------------------------
# HTTP helpers
# ---------------------------------------------------------------------------

def _http_json(method: str, url: str, headers: Dict[str, str], body: Optional[Dict[str, Any]] = None, timeout: int = 30) -> Any:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={**headers, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw.strip() else None
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:500]
        raise TrackerError(f"{method} {url} -> HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise TrackerError(f"{method} {url} -> unreachable: {exc.reason}") from exc


# ---------------------------------------------------------------------------
# GitHub client (normalized issue dicts)
# ---------------------------------------------------------------------------

GH_ISSUE_FIELDS = """
  id number title body url state stateReason createdAt updatedAt
  labels(first: 50) { nodes { name } }
  assignees(first: 5) { nodes { login } }
  milestone { number title }
  closedByPullRequestsReferences(first: 10, includeClosedPrs: true) { nodes { url } }
"""
GH_DEP_FIELDS = """
  parent { number }
  blockedBy(first: 50) { nodes { number } }
"""


class GitHubClient:
    def __init__(self, repo: str) -> None:
        if not repo or "/" not in repo:
            raise TrackerError("stores.work.github.repo must be 'owner/name'")
        self.owner, self.name = repo.split("/", 1)
        self.api = os.environ.get("GITHUB_API_URL", "https://api.github.com").rstrip("/")
        self.deps_supported = True
        self._token: Optional[str] = None

    def token(self) -> str:
        if self._token:
            return self._token
        tok = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
        if not tok and shutil.which("gh"):
            res = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, check=False)
            if res.returncode == 0:
                tok = res.stdout.strip()
        if not tok:
            raise TrackerError("No GitHub token: set GH_TOKEN/GITHUB_TOKEN or run `gh auth login`")
        self._token = tok
        return tok

    def _headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.token()}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "factorium-cli",
        }

    def rest(self, method: str, path: str, body: Optional[Dict[str, Any]] = None) -> Any:
        return _http_json(method, f"{self.api}{path}", self._headers(), body)

    def graphql(self, query: str, variables: Dict[str, Any]) -> Dict[str, Any]:
        res = _http_json("POST", f"{self.api}/graphql", self._headers(), {"query": query, "variables": variables})
        if res and res.get("errors"):
            raise TrackerError("GitHub GraphQL: " + "; ".join(str(e.get("message")) for e in res["errors"]))
        return (res or {}).get("data") or {}

    @staticmethod
    def _norm(node: Dict[str, Any]) -> Dict[str, Any]:
        ms = node.get("milestone")
        return {
            "number": node["number"],
            "node_id": node["id"],
            "title": node.get("title") or "",
            "body": node.get("body") or "",
            "url": node.get("url") or "",
            "state": str(node.get("state") or "OPEN").lower(),
            "state_reason": str(node.get("stateReason") or "").lower(),
            "labels": [l["name"] for l in ((node.get("labels") or {}).get("nodes") or [])],
            "assignees": [a["login"] for a in ((node.get("assignees") or {}).get("nodes") or [])],
            "milestone": {"number": ms["number"], "title": ms["title"]} if ms else None,
            "parent": (node.get("parent") or {}).get("number"),
            "blocked_by": [b["number"] for b in ((node.get("blockedBy") or {}).get("nodes") or [])],
            "pull_requests": [p["url"] for p in ((node.get("closedByPullRequestsReferences") or {}).get("nodes") or [])],
            "created_at": node.get("createdAt") or "",
            "updated_at": node.get("updatedAt") or "",
        }

    def _fields(self) -> str:
        return GH_ISSUE_FIELDS + (GH_DEP_FIELDS if self.deps_supported else "")

    def _with_dep_fallback(self, fn: Callable[[], Any]) -> Any:
        try:
            return fn()
        except TrackerError as exc:
            msg = str(exc)
            if self.deps_supported and ("blockedBy" in msg or "parent" in msg):
                self.deps_supported = False
                return fn()
            raise

    def list_issues(self) -> List[Dict[str, Any]]:
        def run() -> List[Dict[str, Any]]:
            q = (
                "query($owner:String!,$name:String!,$after:String){ repository(owner:$owner,name:$name){ "
                "issues(first:50, after:$after, states:[OPEN,CLOSED], orderBy:{field:CREATED_AT,direction:ASC}){ "
                "pageInfo{ hasNextPage endCursor } nodes{ " + self._fields() + " } } } }"
            )
            out: List[Dict[str, Any]] = []
            after = None
            while True:
                data = self.graphql(q, {"owner": self.owner, "name": self.name, "after": after})
                conn = ((data.get("repository") or {}).get("issues")) or {}
                out.extend(self._norm(n) for n in conn.get("nodes") or [])
                page = conn.get("pageInfo") or {}
                if not page.get("hasNextPage"):
                    return out
                after = page.get("endCursor")
        return self._with_dep_fallback(run)

    def get_issue(self, number: int) -> Optional[Dict[str, Any]]:
        def run() -> Optional[Dict[str, Any]]:
            q = "query($owner:String!,$name:String!,$n:Int!){ repository(owner:$owner,name:$name){ issue(number:$n){ " + self._fields() + " } } }"
            try:
                data = self.graphql(q, {"owner": self.owner, "name": self.name, "n": int(number)})
            except TrackerError as exc:
                if "Could not resolve to an Issue" in str(exc):
                    return None
                raise
            node = (data.get("repository") or {}).get("issue")
            return self._norm(node) if node else None
        return self._with_dep_fallback(run)

    def create_issue(self, title: str, body: str, labels: List[str], assignees: List[str], milestone: Optional[int]) -> Dict[str, Any]:
        payload: Dict[str, Any] = {"title": title, "body": body, "labels": labels, "assignees": assignees}
        if milestone is not None:
            payload["milestone"] = milestone
        res = self.rest("POST", f"/repos/{self.owner}/{self.name}/issues", payload)
        return self.get_issue(int(res["number"])) or {}

    def update_issue(self, number: int, fields: Dict[str, Any]) -> None:
        self.rest("PATCH", f"/repos/{self.owner}/{self.name}/issues/{int(number)}", fields)

    def list_comments(self, number: int) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        page = 1
        while True:
            res = self.rest("GET", f"/repos/{self.owner}/{self.name}/issues/{int(number)}/comments?per_page=100&page={page}") or []
            out.extend({"id": c["id"], "body": c.get("body") or ""} for c in res)
            if len(res) < 100:
                return out
            page += 1

    def create_comment(self, number: int, body: str) -> None:
        self.rest("POST", f"/repos/{self.owner}/{self.name}/issues/{int(number)}/comments", {"body": body})

    def update_comment(self, comment_id: Any, body: str) -> None:
        self.rest("PATCH", f"/repos/{self.owner}/{self.name}/issues/comments/{comment_id}", {"body": body})

    def node_id(self, number: int) -> str:
        res = self.rest("GET", f"/repos/{self.owner}/{self.name}/issues/{int(number)}")
        return str(res["node_id"])

    def set_parent(self, child_node: str, old_parent: Optional[int], new_parent: Optional[int]) -> None:
        if old_parent is not None:
            self.graphql(
                "mutation($p:ID!,$c:ID!){ removeSubIssue(input:{issueId:$p, subIssueId:$c}){ clientMutationId } }",
                {"p": self.node_id(old_parent), "c": child_node},
            )
        if new_parent is not None:
            self.graphql(
                "mutation($p:ID!,$c:ID!){ addSubIssue(input:{issueId:$p, subIssueId:$c, replaceParent:true}){ clientMutationId } }",
                {"p": self.node_id(new_parent), "c": child_node},
            )

    def add_blocked_by(self, issue_node: str, blocker: int) -> None:
        self.graphql(
            "mutation($i:ID!,$b:ID!){ addBlockedBy(input:{issueId:$i, blockingIssueId:$b}){ clientMutationId } }",
            {"i": issue_node, "b": self.node_id(blocker)},
        )

    def remove_blocked_by(self, issue_node: str, blocker: int) -> None:
        self.graphql(
            "mutation($i:ID!,$b:ID!){ removeBlockedBy(input:{issueId:$i, blockingIssueId:$b}){ clientMutationId } }",
            {"i": issue_node, "b": self.node_id(blocker)},
        )

    def list_milestones(self) -> List[Dict[str, Any]]:
        res = self.rest("GET", f"/repos/{self.owner}/{self.name}/milestones?state=all&per_page=100") or []
        return [
            {"number": m["number"], "title": m["title"], "state": m.get("state", "open"), "due_on": m.get("due_on") or "", "description": m.get("description") or ""}
            for m in res
        ]

    def create_milestone(self, title: str, description: str, due_on: str, state: str = "open") -> int:
        payload: Dict[str, Any] = {"title": title, "description": description, "state": state}
        if due_on:
            payload["due_on"] = f"{due_on}T00:00:00Z" if len(due_on) == 10 else due_on
        return int(self.rest("POST", f"/repos/{self.owner}/{self.name}/milestones", payload)["number"])

    def update_milestone(self, number: int, fields: Dict[str, Any]) -> None:
        if fields.get("due_on") and len(fields["due_on"]) == 10:
            fields = {**fields, "due_on": f"{fields['due_on']}T00:00:00Z"}
        self.rest("PATCH", f"/repos/{self.owner}/{self.name}/milestones/{int(number)}", fields)

    def list_labels(self) -> List[str]:
        out: List[str] = []
        page = 1
        while True:
            res = self.rest("GET", f"/repos/{self.owner}/{self.name}/labels?per_page=100&page={page}") or []
            out.extend(l["name"] for l in res)
            if len(res) < 100:
                return out
            page += 1

    def create_label(self, name: str, color: str) -> None:
        self.rest("POST", f"/repos/{self.owner}/{self.name}/labels", {"name": name, "color": color})

    def check(self) -> str:
        res = self.rest("GET", f"/repos/{self.owner}/{self.name}")
        perms = res.get("permissions") or {}
        if perms and not (perms.get("push") or perms.get("triage") or perms.get("maintain") or perms.get("admin")):
            raise TrackerError(f"Token can read {self.owner}/{self.name} but cannot write issues")
        return f"{res.get('full_name')} (issues {'enabled' if res.get('has_issues', True) else 'DISABLED'})"


# ---------------------------------------------------------------------------
# GitHub store
# ---------------------------------------------------------------------------

class GitHubWorkStore(TrackerWorkStore):
    provider = "github"

    def __init__(self, fdir: Path, cfg: Dict[str, Any], H: Any, client: Any = None) -> None:
        super().__init__(fdir, cfg, H)
        gh_cfg = self.store_cfg.get("github") or {}
        self.repo = str(gh_cfg.get("repo") or "")
        self.allow_email_in_issues = bool(gh_cfg.get("allow_email_in_issues", False))
        self.client = client or _make_client("github", self.repo)
        self._milestones: Optional[List[Dict[str, Any]]] = None

    def sanitize_feedback_fm(self, fm: Dict[str, Any]) -> Tuple[Dict[str, Any], bool]:
        out = dict(fm)
        email = str(out.pop("end_user_email", "") or "").strip()
        if email:
            if self.allow_email_in_issues:
                if not out.get("end_user_ref"):
                    out["end_user_ref"] = email
                return out, False
            if not out.get("end_user_ref"):
                out["end_user_ref"] = redact_email(email)
            return out, True
        return out, False

    @property
    def deps_native(self) -> bool:  # type: ignore[override]
        return bool(getattr(self.client, "deps_supported", True))

    def describe(self) -> str:
        return f"github:{self.repo}"

    def normalize_ref(self, raw: str) -> str:
        s = str(raw).strip()
        m = re.fullmatch(r"(?:(?:https?://[^/]+/)?([\w.-]+/[\w.-]+)(?:#|/issues/))?#?(\d+)", s)
        if not m:
            raise TrackerError(f"'{raw}' is not a GitHub issue reference (expected #123)")
        if m.group(1) and m.group(1).lower() != self.repo.lower():
            raise TrackerError(f"'{raw}' belongs to {m.group(1)}, not {self.repo}")
        return f"#{int(m.group(2))}"

    @staticmethod
    def _num(ref: str) -> int:
        return int(str(ref).lstrip("#"))

    # mapping -----------------------------------------------------------------
    def _map_raw(self, raw: Dict[str, Any]) -> Tuple[str, str, Dict[str, Any], str, str]:
        labels = list(raw.get("labels") or [])
        kind = KIND_FB if LABEL_FEEDBACK in labels else KIND_THM if LABEL_THEME in labels else KIND_WO
        closed = raw.get("state") == "closed"
        not_planned = raw.get("state_reason") in ("not_planned", "duplicate")
        status_lbl = next((l[len(STATUS_PREFIX):] for l in labels if l.startswith(STATUS_PREFIX)), None)
        prio_lbl = next((l[len(PRIORITY_PREFIX):] for l in labels if l.startswith(PRIORITY_PREFIX)), None)
        type_lbl = next((l[len(TYPE_PREFIX):] for l in labels if l.startswith(TYPE_PREFIX)), None)
        other = [l for l in labels if not l.startswith(MANAGED_PREFIXES)]
        ref = f"#{raw['number']}"
        title = raw.get("title") or ""
        assignee = (raw.get("assignees") or [""])[0] if raw.get("assignees") else ""

        if kind == KIND_WO:
            if closed:
                status = "canceled" if not_planned else "completed"
            else:
                status = status_lbl if status_lbl in self.valid_wo_statuses() else self.default_status()
            ms = raw.get("milestone")
            phase: Any = None
            if ms:
                pm = PHASE_TITLE_RE.match(ms["title"])
                phase = int(pm.group(1)) if pm else ms["title"]
            fm: Dict[str, Any] = {
                "id": ref, "title": title, "status": status,
                "priority": prio_lbl if prio_lbl in PRIORITIES else "no_priority",
                "type": type_lbl if type_lbl in WO_TYPES else "other",
                "phase": phase, "assignee": assignee,
                "labels": other, "pull_requests": list(raw.get("pull_requests") or []),
                "created_at": raw.get("created_at", ""), "updated_at": raw.get("updated_at", ""),
            }
            if self.deps_native:
                fm["parent"] = f"#{raw['parent']}" if raw.get("parent") else None
                fm["blocked_by"] = [f"#{n}" for n in raw.get("blocked_by") or []]
        elif kind == KIND_FB:
            status = ("ignored" if not_planned else "processed") if closed else "to_process"
            fm = {"id": ref, "title": title, "status": status, "labels": other, "created_at": raw.get("created_at", "")}
        else:
            if closed:
                status = "declined" if not_planned else "resolved"
            else:
                status = status_lbl if status_lbl in ("unresolved", "planned") else "unresolved"
            fm = {
                "id": ref, "title": title, "status": status,
                "type": type_lbl if type_lbl in THEME_TYPES else "other",
                "priority": prio_lbl if prio_lbl in PRIORITIES else "no_priority",
                "assignee": assignee, "labels": other,
                "created_at": raw.get("created_at", ""), "updated_at": raw.get("updated_at", ""),
            }
        return kind, ref, fm, raw.get("body") or "", raw.get("url") or ""

    def _labels_for(self, kind: str, fm: Dict[str, Any]) -> List[str]:
        labels = [str(l) for l in (fm.get("labels") or []) if not str(l).startswith(MANAGED_PREFIXES)]
        st = str(fm.get("status") or "")
        if kind == KIND_WO:
            if st and st not in ("completed", "canceled"):
                labels.append(STATUS_PREFIX + st)
            if fm.get("priority") and fm.get("priority") != "no_priority":
                labels.append(PRIORITY_PREFIX + str(fm["priority"]))
            if fm.get("type"):
                labels.append(TYPE_PREFIX + str(fm["type"]))
        elif kind == KIND_FB:
            labels.append(LABEL_FEEDBACK)
        else:
            labels.append(LABEL_THEME)
            if st in ("unresolved", "planned"):
                labels.append(STATUS_PREFIX + st)
            if fm.get("type"):
                labels.append(TYPE_PREFIX + str(fm["type"]))
            if fm.get("priority") and fm.get("priority") != "no_priority":
                labels.append(PRIORITY_PREFIX + str(fm["priority"]))
        return sorted(set(labels), key=labels.index)

    @staticmethod
    def _state_for(kind: str, status: str) -> Tuple[str, Optional[str]]:
        done = {KIND_WO: "completed", KIND_FB: "processed", KIND_THM: "resolved"}[kind]
        dropped = {KIND_WO: "canceled", KIND_FB: "ignored", KIND_THM: "declined"}[kind]
        if status == done:
            return "closed", "completed"
        if status == dropped:
            return "closed", "not_planned"
        return "open", None

    def _milestone_list(self) -> List[Dict[str, Any]]:
        if self._milestones is None:
            self._milestones = self.client.list_milestones()
        return self._milestones

    def _milestone_for(self, phase: Any) -> Optional[int]:
        if phase in (None, ""):
            return None
        for m in self._milestone_list():
            pm = PHASE_TITLE_RE.match(m["title"])
            if (pm and str(int(pm.group(1))) == str(phase)) or m["title"] == str(phase):
                return int(m["number"])
        raise TrackerError(f"No GitHub milestone for phase {phase}. Run `factorium.py work phase --number {phase} --title ...` first.")

    def _assignees(self, fm: Dict[str, Any]) -> List[str]:
        a = str(fm.get("assignee") or "").strip().lstrip("@")
        return [a] if a else []

    # provider hooks ---------------------------------------------------------------
    def _list_raw(self) -> List[Dict[str, Any]]:
        return self.client.list_issues()

    def _get_raw(self, ref: str) -> Optional[Dict[str, Any]]:
        return self.client.get_issue(self._num(ref))

    def _create_raw(self, kind: str, fm: Dict[str, Any], body: str) -> Dict[str, Any]:
        st = fm.get("status") or {KIND_WO: self.default_status(), KIND_FB: "to_process", KIND_THM: "unresolved"}[kind]
        fm["status"] = st
        raw = self.client.create_issue(
            str(fm.get("title") or "Untitled"), body, self._labels_for(kind, fm), self._assignees(fm),
            self._milestone_for(fm.get("phase")) if kind == KIND_WO else None,
        )
        state, reason = self._state_for(kind, st)
        if state == "closed":
            self.client.update_issue(raw["number"], {"state": "closed", "state_reason": reason})
            raw = self.client.get_issue(raw["number"]) or raw
        return raw

    def _update_raw(self, raw: Dict[str, Any], kind: str, fm: Dict[str, Any], body: str) -> None:
        state, reason = self._state_for(kind, str(fm.get("status") or ""))
        fields: Dict[str, Any] = {
            "title": str(fm.get("title") or raw.get("title") or ""),
            "body": body,
            "labels": self._labels_for(kind, fm),
            "assignees": self._assignees(fm),
            "state": state,
        }
        if reason:
            fields["state_reason"] = reason
        if kind == KIND_WO:
            fields["milestone"] = self._milestone_for(fm.get("phase"))
        self.client.update_issue(raw["number"], fields)

    def _update_body(self, raw: Dict[str, Any], body: str) -> None:
        self.client.update_issue(raw["number"], {"body": body})

    def _set_parent(self, raw: Dict[str, Any], current: Optional[str], new: Optional[str]) -> None:
        self.client.set_parent(raw["node_id"], self._num(current) if current else None, self._num(new) if new else None)

    def _set_blocked_by(self, raw: Dict[str, Any], current: List[str], new: List[str]) -> None:
        cur = {self._num(x) for x in current}
        nxt = {self._num(x) for x in new}
        for n in sorted(nxt - cur):
            self.client.add_blocked_by(raw["node_id"], n)
        for n in sorted(cur - nxt):
            self.client.remove_blocked_by(raw["node_id"], n)

    def _list_comments(self, raw: Dict[str, Any]) -> List[Dict[str, Any]]:
        return self.client.list_comments(raw["number"])

    def _create_comment(self, raw: Dict[str, Any], body: str) -> None:
        self.client.create_comment(raw["number"], body)

    def _update_comment(self, raw: Dict[str, Any], comment_id: Any, body: str) -> None:
        self.client.update_comment(comment_id, body)

    def _phases(self) -> List[Dict[str, Any]]:
        out = []
        for m in self._milestone_list():
            pm = PHASE_TITLE_RE.match(m["title"])
            if not pm:
                continue
            out.append({
                "number": int(pm.group(1)), "title": pm.group(2).strip() or m["title"],
                "status": "completed" if m.get("state") == "closed" else "planned",
                "start_date": "", "end_date": (m.get("due_on") or "")[:10], "goal": m.get("description") or "",
            })
        return sorted(out, key=lambda x: x["number"])

    def upsert_phase(self, number: int, title: str, goal: str = "", start_date: str = "", end_date: str = "", status: str = "") -> str:
        full = f"Phase {int(number)}: {title}".strip()
        state = "closed" if status == "completed" else "open"
        for m in self._milestone_list():
            pm = PHASE_TITLE_RE.match(m["title"])
            if pm and int(pm.group(1)) == int(number):
                fields: Dict[str, Any] = {"title": full if title else m["title"], "state": state}
                if goal:
                    fields["description"] = goal
                if end_date:
                    fields["due_on"] = end_date
                self.client.update_milestone(m["number"], fields)
                self._milestones = None
                return str(number)
        self.client.create_milestone(full, goal, end_date, state)
        self._milestones = None
        return str(number)

    # health / setup ---------------------------------------------------------------------
    def check_access(self) -> Dict[str, Any]:
        try:
            detail = self.client.check()
            return {"ok": True, "detail": detail + ("" if self.deps_native else " — native dependencies unavailable; using body links")}
        except TrackerError as exc:
            return {"ok": False, "detail": str(exc)}

    def _wanted_labels(self) -> Dict[str, str]:
        want: Dict[str, str] = {LABEL_FEEDBACK: LABEL_COLORS["factorium"], LABEL_THEME: LABEL_COLORS["factorium"]}
        for s in self.valid_wo_statuses():
            if s not in ("completed", "canceled"):
                want[STATUS_PREFIX + s] = LABEL_COLORS["status"]
        for s in ("unresolved", "planned"):
            want[STATUS_PREFIX + s] = LABEL_COLORS["status"]
        for p in PRIORITIES[1:]:
            want[PRIORITY_PREFIX + p] = LABEL_COLORS["priority"]
        for t in WO_TYPES + THEME_TYPES:
            want[TYPE_PREFIX + t] = LABEL_COLORS["type"]
        return want

    def setup_actions(self) -> List[str]:
        have = set(self.client.list_labels())
        return [f"create label '{n}'" for n in self._wanted_labels() if n not in have]

    def apply_setup(self) -> List[str]:
        have = set(self.client.list_labels())
        done = []
        for n, color in self._wanted_labels().items():
            if n not in have:
                self.client.create_label(n, color)
                done.append(f"created label '{n}'")
        return done


# ---------------------------------------------------------------------------
# Linear client (normalized issue dicts)
# ---------------------------------------------------------------------------

LN_ISSUE_FIELDS = """
  id identifier url title description priority createdAt updatedAt
  state { id name type }
  labels(first: 20) { nodes { id name } }
  assignee { id name email displayName }
  cycle { id number name }
  project { id name }
  parent { id identifier }
  inverseRelations(first: 20) { nodes { id type issue { id identifier } } }
  attachments(first: 10) { nodes { url } }
"""


class LinearClient:
    def __init__(self) -> None:
        self.api = os.environ.get("LINEAR_API_URL", "https://api.linear.app/graphql")

    def _headers(self) -> Dict[str, str]:
        key = os.environ.get("LINEAR_API_KEY")
        if not key:
            raise TrackerError("No Linear token: set LINEAR_API_KEY (Settings → Security & access → Personal API keys)")
        return {"Authorization": key, "User-Agent": "factorium-cli"}

    def gql(self, query: str, variables: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        res = _http_json("POST", self.api, self._headers(), {"query": query, "variables": variables or {}})
        if res and res.get("errors"):
            raise TrackerError("Linear GraphQL: " + "; ".join(str(e.get("message")) for e in res["errors"]))
        return (res or {}).get("data") or {}

    @staticmethod
    def _norm(n: Dict[str, Any]) -> Dict[str, Any]:
        rels = [r for r in ((n.get("inverseRelations") or {}).get("nodes") or []) if r.get("type") == "blocks"]
        a = n.get("assignee")
        return {
            "id": n["id"], "identifier": n["identifier"], "url": n.get("url") or "",
            "title": n.get("title") or "", "description": n.get("description") or "",
            "priority": int(n.get("priority") or 0),
            "state": n.get("state") or {"id": "", "name": "", "type": "backlog"},
            "labels": [l["name"] for l in ((n.get("labels") or {}).get("nodes") or [])],
            "assignee": {"id": a["id"], "email": a.get("email") or "", "name": a.get("displayName") or a.get("name") or ""} if a else None,
            "cycle": n.get("cycle"), "project": n.get("project"),
            "parent": (n.get("parent") or {}).get("identifier"),
            "blocked_by": [{"identifier": r["issue"]["identifier"], "relation_id": r["id"]} for r in rels],
            "pull_requests": [x["url"] for x in ((n.get("attachments") or {}).get("nodes") or []) if "/pull/" in (x.get("url") or "")],
            "created_at": n.get("createdAt") or "", "updated_at": n.get("updatedAt") or "",
        }

    def team(self, key: str) -> Dict[str, Any]:
        data = self.gql(
            "query($key:String!){ teams(first:1, filter:{key:{eq:$key}}){ nodes{ id key name "
            "states(first:50){ nodes{ id name type position } } "
            "cycles(first:50){ nodes{ id number name startsAt endsAt description } } "
            "projects(first:50){ nodes{ id name description startDate targetDate state } } "
            "labels(first:100){ nodes{ id name } } } } "
            "issueLabels(first:100, filter:{team:{null:true}}){ nodes{ id name } } }",
            {"key": key},
        )
        nodes = (data.get("teams") or {}).get("nodes") or []
        if not nodes:
            raise TrackerError(f"Linear team '{key}' not found or not accessible")
        t = nodes[0]
        seen_ids = set()
        labels: List[Dict[str, Any]] = []
        for src in (((t.get("labels") or {}).get("nodes") or []), ((data.get("issueLabels") or {}).get("nodes") or [])):
            for l in src:
                if l["id"] not in seen_ids:
                    seen_ids.add(l["id"])
                    labels.append({"id": l["id"], "name": l["name"]})
        return {
            "id": t["id"], "key": t["key"], "name": t.get("name", ""),
            "states": sorted(((t.get("states") or {}).get("nodes") or []), key=lambda s: s.get("position", 0)),
            "cycles": (t.get("cycles") or {}).get("nodes") or [],
            "projects": (t.get("projects") or {}).get("nodes") or [],
            "labels": labels,
        }

    def list_issues(self, team_id: str) -> List[Dict[str, Any]]:
        q = (
            "query($team:ID!,$after:String){ issues(first:25, after:$after, filter:{team:{id:{eq:$team}}}){ "
            "pageInfo{ hasNextPage endCursor } nodes{ " + LN_ISSUE_FIELDS + " } } }"
        )
        out: List[Dict[str, Any]] = []
        after = None
        while True:
            data = self.gql(q, {"team": team_id, "after": after})
            conn = data.get("issues") or {}
            out.extend(self._norm(n) for n in conn.get("nodes") or [])
            page = conn.get("pageInfo") or {}
            if not page.get("hasNextPage"):
                return out
            after = page.get("endCursor")

    def get_issue(self, identifier: str) -> Optional[Dict[str, Any]]:
        try:
            data = self.gql("query($id:String!){ issue(id:$id){ " + LN_ISSUE_FIELDS + " } }", {"id": identifier})
        except TrackerError as exc:
            if "not found" in str(exc).lower() or "Entity not found" in str(exc):
                return None
            raise
        n = data.get("issue")
        return self._norm(n) if n else None

    def create_issue(self, inp: Dict[str, Any]) -> Dict[str, Any]:
        data = self.gql("mutation($i:IssueCreateInput!){ issueCreate(input:$i){ success issue{ identifier } } }", {"i": inp})
        ident = ((data.get("issueCreate") or {}).get("issue") or {}).get("identifier")
        if not ident:
            raise TrackerError("Linear issueCreate returned no issue")
        return self.get_issue(ident) or {}

    def update_issue(self, issue_id: str, inp: Dict[str, Any]) -> None:
        self.gql("mutation($id:String!,$i:IssueUpdateInput!){ issueUpdate(id:$id, input:$i){ success } }", {"id": issue_id, "i": inp})

    def list_comments(self, issue_id: str) -> List[Dict[str, Any]]:
        data = self.gql("query($id:String!){ issue(id:$id){ comments(first:250){ nodes{ id body createdAt } } } }", {"id": issue_id})
        nodes = (((data.get("issue") or {}).get("comments") or {}).get("nodes")) or []
        return [{"id": c["id"], "body": c.get("body") or ""} for c in sorted(nodes, key=lambda c: c.get("createdAt") or "")]

    def create_comment(self, issue_id: str, body: str) -> None:
        self.gql("mutation($i:CommentCreateInput!){ commentCreate(input:$i){ success } }", {"i": {"issueId": issue_id, "body": body}})

    def update_comment(self, comment_id: str, body: str) -> None:
        self.gql("mutation($id:String!,$i:CommentUpdateInput!){ commentUpdate(id:$id, input:$i){ success } }", {"id": comment_id, "i": {"body": body}})

    def create_relation(self, blocker_id: str, blocked_id: str) -> None:
        self.gql(
            "mutation($i:IssueRelationCreateInput!){ issueRelationCreate(input:$i){ success } }",
            {"i": {"issueId": blocker_id, "relatedIssueId": blocked_id, "type": "blocks"}},
        )

    def delete_relation(self, relation_id: str) -> None:
        self.gql("mutation($id:String!){ issueRelationDelete(id:$id){ success } }", {"id": relation_id})

    def create_label(self, team_id: str, name: str, color: str) -> Dict[str, Any]:
        data = self.gql(
            "mutation($i:IssueLabelCreateInput!){ issueLabelCreate(input:$i){ issueLabel{ id name } } }",
            {"i": {"name": name, "teamId": team_id, "color": f"#{color}"}},
        )
        return (data.get("issueLabelCreate") or {}).get("issueLabel") or {}

    def find_user(self, q: str) -> Optional[str]:
        data = self.gql(
            "query($q:String!){ users(filter:{or:[{email:{eq:$q}},{displayName:{eq:$q}},{name:{eq:$q}}]}){ nodes{ id } } }",
            {"q": q},
        )
        nodes = (data.get("users") or {}).get("nodes") or []
        return nodes[0]["id"] if nodes else None

    def create_project(self, team_id: str, name: str, description: str, start: str, target: str) -> None:
        inp: Dict[str, Any] = {"name": name, "teamIds": [team_id], "description": description}
        if start:
            inp["startDate"] = start
        if target:
            inp["targetDate"] = target
        self.gql("mutation($i:ProjectCreateInput!){ projectCreate(input:$i){ success } }", {"i": inp})

    def update_project(self, project_id: str, fields: Dict[str, Any]) -> None:
        self.gql("mutation($id:String!,$i:ProjectUpdateInput!){ projectUpdate(id:$id, input:$i){ success } }", {"id": project_id, "i": fields})

    def create_cycle(self, team_id: str, name: str, description: str, start: str, end: str) -> None:
        if not (start and end):
            raise TrackerError("Linear cycles need --start and --end dates")
        self.gql(
            "mutation($i:CycleCreateInput!){ cycleCreate(input:$i){ success } }",
            {"i": {"teamId": team_id, "name": name, "description": description, "startsAt": start, "endsAt": end}},
        )

    def update_cycle(self, cycle_id: str, fields: Dict[str, Any]) -> None:
        self.gql("mutation($id:String!,$i:CycleUpdateInput!){ cycleUpdate(id:$id, input:$i){ success } }", {"id": cycle_id, "i": fields})

    def check(self) -> str:
        v = (self.gql("query{ viewer{ name email } }").get("viewer")) or {}
        return f"authenticated as {v.get('email') or v.get('name') or 'unknown'}"


# ---------------------------------------------------------------------------
# Linear store
# ---------------------------------------------------------------------------

def _norm_state_name(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(name).lower()).strip("_")


class LinearWorkStore(TrackerWorkStore):
    provider = "linear"
    deps_native = True

    WO_TYPE_BY_STATE = {"triage": "backlog", "backlog": "backlog", "unstarted": "ready", "started": "in_progress", "completed": "completed", "canceled": "canceled"}
    STATE_TYPE_FOR_WO = {"backlog": "backlog", "blocked": "unstarted", "ready": "unstarted", "in_progress": "started", "in_review": "started", "completed": "completed", "canceled": "canceled"}

    def __init__(self, fdir: Path, cfg: Dict[str, Any], H: Any, client: Any = None) -> None:
        super().__init__(fdir, cfg, H)
        ln_cfg = self.store_cfg.get("linear") or {}
        self.team_key = str(ln_cfg.get("team") or "").upper()
        self.phases_as = str(ln_cfg.get("phases_as") or "projects")
        self.allow_email_in_issues = ln_cfg.get("allow_email_in_issues")
        if not self.team_key:
            raise TrackerError("stores.work.linear.team must be set (e.g. ENG)")
        fmap = (self.store_cfg.get("field_map") or {}).get("status") or {}
        self.status_to_state = {str(k): str(v) for k, v in fmap.items()} if isinstance(fmap, dict) else {}
        self.state_to_status = {_norm_state_name(v): k for k, v in self.status_to_state.items()}
        self.client = client or _make_client("linear", self.team_key)
        self._team: Optional[Dict[str, Any]] = None

    def sanitize_feedback_fm(self, fm: Dict[str, Any]) -> Tuple[Dict[str, Any], bool]:
        out = dict(fm)
        email = str(out.pop("end_user_email", "") or "").strip()
        if email:
            if self.allow_email_in_issues is False:
                if not out.get("end_user_ref"):
                    out["end_user_ref"] = redact_email(email)
                return out, True
            if not out.get("end_user_ref"):
                out["end_user_ref"] = email
        return out, False

    def describe(self) -> str:
        return f"linear:{self.team_key}"

    def team(self) -> Dict[str, Any]:
        if self._team is None:
            self._team = self.client.team(self.team_key)
        return self._team

    def normalize_ref(self, raw: str) -> str:
        s = str(raw).strip().upper()
        m = re.fullmatch(r"(?:HTTPS?://LINEAR\.APP/[^/]+/ISSUE/)?([A-Z][A-Z0-9]*)-(\d+)(?:/.*)?", s)
        if m:
            return f"{m.group(1)}-{int(m.group(2))}"
        if s.isdigit():
            return f"{self.team_key}-{int(s)}"
        raise TrackerError(f"'{raw}' is not a Linear issue reference (expected {self.team_key}-123)")

    # mapping -----------------------------------------------------------------
    def _map_raw(self, raw: Dict[str, Any]) -> Tuple[str, str, Dict[str, Any], str, str]:
        labels = list(raw.get("labels") or [])
        kind = KIND_FB if LABEL_FEEDBACK in labels else KIND_THM if LABEL_THEME in labels else KIND_WO
        st = raw.get("state") or {}
        stype = str(st.get("type") or "backlog")
        sname = _norm_state_name(st.get("name") or "")
        type_lbl = next((l[len(TYPE_PREFIX):] for l in labels if l.startswith(TYPE_PREFIX)), None)
        other = [l for l in labels if not l.startswith(MANAGED_PREFIXES)]
        a = raw.get("assignee")
        assignee = (a.get("email") or a.get("name") or "") if a else ""
        ref = raw["identifier"]
        title = raw.get("title") or ""
        prio = LINEAR_PRIORITY_REV.get(int(raw.get("priority") or 0), "no_priority")

        if kind == KIND_WO:
            if sname in self.state_to_status:
                status = self.state_to_status[sname]
            elif sname in self.valid_wo_statuses():
                status = sname
            else:
                status = self.WO_TYPE_BY_STATE.get(stype, self.default_status())
            phase: Any = None
            if self.phases_as == "cycles" and raw.get("cycle"):
                phase = raw["cycle"].get("number")
            elif self.phases_as == "projects" and raw.get("project"):
                pm = PHASE_TITLE_RE.match(raw["project"].get("name") or "")
                phase = int(pm.group(1)) if pm else raw["project"].get("name")
            fm: Dict[str, Any] = {
                "id": ref, "title": title, "status": status, "priority": prio,
                "type": type_lbl if type_lbl in WO_TYPES else "other",
                "phase": phase, "assignee": assignee,
                "parent": raw.get("parent") or None,
                "blocked_by": [b["identifier"] for b in raw.get("blocked_by") or []],
                "labels": other, "pull_requests": list(raw.get("pull_requests") or []),
                "created_at": raw.get("created_at", ""), "updated_at": raw.get("updated_at", ""),
            }
        elif kind == KIND_FB:
            status = {"completed": "processed", "canceled": "ignored"}.get(stype, "to_process")
            fm = {"id": ref, "title": title, "status": status, "labels": other, "created_at": raw.get("created_at", "")}
        else:
            status = {"completed": "resolved", "canceled": "declined", "started": "planned", "unstarted": "planned"}.get(stype, "unresolved")
            fm = {
                "id": ref, "title": title, "status": status,
                "type": type_lbl if type_lbl in THEME_TYPES else "other",
                "priority": prio, "assignee": assignee, "labels": other,
                "created_at": raw.get("created_at", ""), "updated_at": raw.get("updated_at", ""),
            }
        return kind, ref, fm, raw.get("description") or "", raw.get("url") or ""

    def _state_id(self, kind: str, status: str) -> Optional[str]:
        states = self.team()["states"]
        if not status:
            return None
        if kind == KIND_WO:
            if status in self.status_to_state:
                want = _norm_state_name(self.status_to_state[status])
                for s in states:
                    if _norm_state_name(s["name"]) == want:
                        return s["id"]
                raise TrackerError(f"field_map.status maps '{status}' to unknown Linear state '{self.status_to_state[status]}'")
            for s in states:
                if _norm_state_name(s["name"]) == status:
                    return s["id"]
            stype = self.STATE_TYPE_FOR_WO.get(status)
        elif kind == KIND_FB:
            stype = {"processed": "completed", "ignored": "canceled"}.get(status)
            if stype is None:
                stype = "triage" if any(s["type"] == "triage" for s in states) else "backlog"
        else:
            stype = {"unresolved": "backlog", "planned": "unstarted", "resolved": "completed", "declined": "canceled"}.get(status)
        for s in states:
            if s["type"] == stype:
                return s["id"]
        raise TrackerError(f"Linear team {self.team_key} has no workflow state of type '{stype}' for status '{status}'")

    def _label_ids(self, kind: str, fm: Dict[str, Any]) -> List[str]:
        names = [str(l) for l in (fm.get("labels") or []) if not str(l).startswith(MANAGED_PREFIXES)]
        if kind == KIND_FB:
            names.append(LABEL_FEEDBACK)
        elif kind == KIND_THM:
            names.append(LABEL_THEME)
        if kind in (KIND_WO, KIND_THM) and fm.get("type"):
            names.append(TYPE_PREFIX + str(fm["type"]))
        team = self.team()
        by_name = {l["name"]: l["id"] for l in team["labels"]}
        ids = []
        for n in dict.fromkeys(names):
            if n not in by_name:
                created = self.client.create_label(team["id"], n, LABEL_COLORS["factorium" if n.startswith("factorium:") else "type"])
                by_name[n] = created["id"]
                team["labels"].append({"id": created["id"], "name": n})
            ids.append(by_name[n])
        return ids

    def _phase_input(self, phase: Any) -> Dict[str, Any]:
        if phase in (None, ""):
            return {"cycleId": None} if self.phases_as == "cycles" else {"projectId": None}
        team = self.team()
        if self.phases_as == "cycles":
            for c in team["cycles"]:
                if str(c.get("number")) == str(phase):
                    return {"cycleId": c["id"]}
        else:
            for p in team["projects"]:
                pm = PHASE_TITLE_RE.match(p.get("name") or "")
                if (pm and str(int(pm.group(1))) == str(phase)) or p.get("name") == str(phase):
                    return {"projectId": p["id"]}
        raise TrackerError(f"No Linear {self.phases_as[:-1]} for phase {phase}. Run `factorium.py work phase --number {phase} --title ...` first.")

    def _input_for(self, kind: str, fm: Dict[str, Any], body: str) -> Dict[str, Any]:
        inp: Dict[str, Any] = {"title": str(fm.get("title") or "Untitled"), "description": body, "labelIds": self._label_ids(kind, fm)}
        sid = self._state_id(kind, str(fm.get("status") or ""))
        if sid:
            inp["stateId"] = sid
        if kind in (KIND_WO, KIND_THM):
            inp["priority"] = LINEAR_PRIORITY.get(str(fm.get("priority") or "no_priority"), 0)
            a = str(fm.get("assignee") or "").strip()
            inp["assigneeId"] = self.client.find_user(a) if a else None
            if a and not inp["assigneeId"]:
                raise TrackerError(f"Linear user '{a}' not found")
        if kind == KIND_WO:
            inp.update(self._phase_input(fm.get("phase")))
        return inp

    # provider hooks ---------------------------------------------------------------
    def _list_raw(self) -> List[Dict[str, Any]]:
        return self.client.list_issues(self.team()["id"])

    def _get_raw(self, ref: str) -> Optional[Dict[str, Any]]:
        return self.client.get_issue(ref)

    def _create_raw(self, kind: str, fm: Dict[str, Any], body: str) -> Dict[str, Any]:
        fm["status"] = fm.get("status") or {KIND_WO: self.default_status(), KIND_FB: "to_process", KIND_THM: "unresolved"}[kind]
        inp = self._input_for(kind, fm, body)
        inp["teamId"] = self.team()["id"]
        inp = {k: v for k, v in inp.items() if v is not None}
        return self.client.create_issue(inp)

    def _update_raw(self, raw: Dict[str, Any], kind: str, fm: Dict[str, Any], body: str) -> None:
        self.client.update_issue(raw["id"], self._input_for(kind, fm, body))

    def _update_body(self, raw: Dict[str, Any], body: str) -> None:
        self.client.update_issue(raw["id"], {"description": body})

    def _set_parent(self, raw: Dict[str, Any], current: Optional[str], new: Optional[str]) -> None:
        if new:
            parent = self.client.get_issue(new)
            if not parent:
                raise TrackerError(f"Parent '{new}' not found")
            self.client.update_issue(raw["id"], {"parentId": parent["id"]})
        else:
            self.client.update_issue(raw["id"], {"parentId": None})

    def _set_blocked_by(self, raw: Dict[str, Any], current: List[str], new: List[str]) -> None:
        fresh = self.client.get_issue(raw["identifier"]) or raw
        rel_by = {b["identifier"]: b["relation_id"] for b in fresh.get("blocked_by") or []}
        for ident in [x for x in new if x not in rel_by]:
            blocker = self.client.get_issue(ident)
            if not blocker:
                raise TrackerError(f"blocked_by '{ident}' not found")
            self.client.create_relation(blocker["id"], raw["id"])
        for ident, rid in rel_by.items():
            if ident not in new:
                self.client.delete_relation(rid)

    def _list_comments(self, raw: Dict[str, Any]) -> List[Dict[str, Any]]:
        return self.client.list_comments(raw["id"])

    def _create_comment(self, raw: Dict[str, Any], body: str) -> None:
        self.client.create_comment(raw["id"], body)

    def _update_comment(self, raw: Dict[str, Any], comment_id: Any, body: str) -> None:
        self.client.update_comment(comment_id, body)

    def _phases(self) -> List[Dict[str, Any]]:
        team = self.team()
        out = []
        if self.phases_as == "cycles":
            for c in team["cycles"]:
                out.append({
                    "number": int(c["number"]), "title": c.get("name") or f"Cycle {c['number']}", "status": "planned",
                    "start_date": (c.get("startsAt") or "")[:10], "end_date": (c.get("endsAt") or "")[:10], "goal": c.get("description") or "",
                })
        else:
            for p in team["projects"]:
                pm = PHASE_TITLE_RE.match(p.get("name") or "")
                if not pm:
                    continue
                out.append({
                    "number": int(pm.group(1)), "title": pm.group(2).strip(),
                    "status": "completed" if p.get("state") == "completed" else "planned",
                    "start_date": p.get("startDate") or "", "end_date": p.get("targetDate") or "", "goal": p.get("description") or "",
                })
        return sorted(out, key=lambda x: x["number"])

    def upsert_phase(self, number: int, title: str, goal: str = "", start_date: str = "", end_date: str = "", status: str = "") -> str:
        team = self.team()
        if self.phases_as == "cycles":
            for c in team["cycles"]:
                if int(c["number"]) == int(number):
                    fields = {k: v for k, v in (("name", title), ("description", goal), ("startsAt", start_date), ("endsAt", end_date)) if v}
                    self.client.update_cycle(c["id"], fields)
                    self._team = None
                    return str(number)
            self.client.create_cycle(team["id"], title, goal, start_date, end_date)
            self._team = None
            created = [c for c in self.team()["cycles"] if (c.get("name") or "") == title]
            return str(created[-1]["number"]) if created else str(number)
        name = f"Phase {int(number)}: {title}"
        for p in team["projects"]:
            pm = PHASE_TITLE_RE.match(p.get("name") or "")
            if pm and int(pm.group(1)) == int(number):
                fields = {k: v for k, v in (("name", name if title else ""), ("description", goal), ("startDate", start_date), ("targetDate", end_date)) if v}
                self.client.update_project(p["id"], fields)
                self._team = None
                return str(number)
        self.client.create_project(team["id"], name, goal, start_date, end_date)
        self._team = None
        return str(number)

    # health / setup --------------------------------------------------------------------
    def check_access(self) -> Dict[str, Any]:
        try:
            who = self.client.check()
            team = self.team()
            return {"ok": True, "detail": f"{who}; team {team['key']} ({len(team['states'])} states)"}
        except TrackerError as exc:
            return {"ok": False, "detail": str(exc)}

    def _wanted_labels(self) -> List[str]:
        return [LABEL_FEEDBACK, LABEL_THEME] + [TYPE_PREFIX + t for t in dict.fromkeys(WO_TYPES + THEME_TYPES)]

    def setup_actions(self) -> List[str]:
        have = {l["name"] for l in self.team()["labels"]}
        acts = [f"create label '{n}'" for n in self._wanted_labels() if n not in have]
        types = {s["type"] for s in self.team()["states"]}
        for need in ("backlog", "unstarted", "started", "completed", "canceled"):
            if need not in types:
                acts.append(f"MANUAL: add a '{need}' workflow state to team {self.team_key}")
        return acts

    def apply_setup(self) -> List[str]:
        team = self.team()
        have = {l["name"] for l in team["labels"]}
        done = []
        for n in self._wanted_labels():
            if n not in have:
                created = self.client.create_label(team["id"], n, LABEL_COLORS["factorium" if n.startswith("factorium:") else "type"])
                team["labels"].append({"id": created.get("id"), "name": n})
                done.append(f"created label '{n}'")
        return done


# ---------------------------------------------------------------------------
# Fake clients (JSON-file backed) for offline tests & dry runs
# ---------------------------------------------------------------------------

class _FakeState:
    def __init__(self, path: str) -> None:
        self.path = Path(path)

    def load(self) -> Dict[str, Any]:
        if self.path.is_file():
            return json.loads(self.path.read_text(encoding="utf-8"))
        return {}

    def save(self, data: Dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(data, indent=2), encoding="utf-8")


class FakeGitHubClient:
    """Mimics GitHubClient's normalized API on a JSON file."""

    def __init__(self, path: str, repo: str) -> None:
        self.st = _FakeState(path)
        self.repo = repo
        d = self.st.load()
        self.deps_supported = bool(d.get("deps_supported", True))

    def _data(self) -> Dict[str, Any]:
        d = self.st.load()
        if d.get("unreachable"):
            raise TrackerError("fake tracker unreachable")
        g = d.setdefault("github", {})
        g.setdefault("issues", [])
        g.setdefault("comments", [])
        g.setdefault("milestones", [])
        g.setdefault("labels", [])
        d.setdefault("deps_supported", True)
        return d

    def _save(self, d: Dict[str, Any]) -> None:
        self.st.save(d)

    def _now(self) -> str:
        return utc_now_iso()

    def list_issues(self) -> List[Dict[str, Any]]:
        d = self._data()
        return [self._view(d, i) for i in d["github"]["issues"]]

    def _view(self, d: Dict[str, Any], i: Dict[str, Any]) -> Dict[str, Any]:
        v = json.loads(json.dumps(i))
        if not self.deps_supported:
            v["parent"] = None
            v["blocked_by"] = []
        ms = next((m for m in d["github"]["milestones"] if m["number"] == i.get("milestone")), None)
        v["milestone"] = {"number": ms["number"], "title": ms["title"]} if ms else None
        return v

    def _find(self, d: Dict[str, Any], number: int) -> Optional[Dict[str, Any]]:
        return next((i for i in d["github"]["issues"] if i["number"] == int(number)), None)

    def get_issue(self, number: int) -> Optional[Dict[str, Any]]:
        d = self._data()
        i = self._find(d, number)
        return self._view(d, i) if i else None

    def create_issue(self, title: str, body: str, labels: List[str], assignees: List[str], milestone: Optional[int]) -> Dict[str, Any]:
        d = self._data()
        n = max([i["number"] for i in d["github"]["issues"]] + [0]) + 1
        for l in labels:
            if l not in d["github"]["labels"]:
                d["github"]["labels"].append(l)
        issue = {
            "number": n, "node_id": f"I_{n}", "title": title, "body": body, "url": f"https://github.com/{self.repo}/issues/{n}",
            "state": "open", "state_reason": "", "labels": labels, "assignees": assignees, "milestone": milestone,
            "parent": None, "blocked_by": [], "pull_requests": [], "created_at": self._now(), "updated_at": self._now(),
        }
        d["github"]["issues"].append(issue)
        self._save(d)
        return self._view(d, issue)

    def update_issue(self, number: int, fields: Dict[str, Any]) -> None:
        d = self._data()
        i = self._find(d, number)
        if not i:
            raise TrackerError(f"HTTP 404: issue {number}")
        for k, v in fields.items():
            if k == "state":
                i["state"] = v
                if v == "open":
                    i["state_reason"] = ""
            elif k in ("title", "body", "labels", "assignees", "milestone", "state_reason"):
                i[k] = v
        if "state_reason" in fields and i["state"] == "open":
            i["state_reason"] = ""
        i["updated_at"] = self._now()
        self._save(d)

    def list_comments(self, number: int) -> List[Dict[str, Any]]:
        d = self._data()
        return [{"id": c["id"], "body": c["body"]} for c in d["github"]["comments"] if c["issue"] == int(number)]

    def create_comment(self, number: int, body: str) -> None:
        d = self._data()
        cid = max([c["id"] for c in d["github"]["comments"]] + [0]) + 1
        d["github"]["comments"].append({"id": cid, "issue": int(number), "body": body})
        self._save(d)

    def update_comment(self, comment_id: Any, body: str) -> None:
        d = self._data()
        for c in d["github"]["comments"]:
            if c["id"] == comment_id:
                c["body"] = body
        self._save(d)

    def set_parent(self, child_node: str, old_parent: Optional[int], new_parent: Optional[int]) -> None:
        if not self.deps_supported:
            raise TrackerError("sub-issues unsupported")
        d = self._data()
        child = next(i for i in d["github"]["issues"] if i["node_id"] == child_node)
        child["parent"] = new_parent
        self._save(d)

    def add_blocked_by(self, issue_node: str, blocker: int) -> None:
        d = self._data()
        i = next(x for x in d["github"]["issues"] if x["node_id"] == issue_node)
        if blocker not in i["blocked_by"]:
            i["blocked_by"].append(blocker)
        self._save(d)

    def remove_blocked_by(self, issue_node: str, blocker: int) -> None:
        d = self._data()
        i = next(x for x in d["github"]["issues"] if x["node_id"] == issue_node)
        i["blocked_by"] = [b for b in i["blocked_by"] if b != blocker]
        self._save(d)

    def list_milestones(self) -> List[Dict[str, Any]]:
        return json.loads(json.dumps(self._data()["github"]["milestones"]))

    def create_milestone(self, title: str, description: str, due_on: str, state: str = "open") -> int:
        d = self._data()
        n = max([m["number"] for m in d["github"]["milestones"]] + [0]) + 1
        d["github"]["milestones"].append({"number": n, "title": title, "description": description, "due_on": due_on, "state": state})
        self._save(d)
        return n

    def update_milestone(self, number: int, fields: Dict[str, Any]) -> None:
        d = self._data()
        for m in d["github"]["milestones"]:
            if m["number"] == int(number):
                m.update(fields)
        self._save(d)

    def list_labels(self) -> List[str]:
        return list(self._data()["github"]["labels"])

    def create_label(self, name: str, color: str) -> None:
        d = self._data()
        if name not in d["github"]["labels"]:
            d["github"]["labels"].append(name)
        self._save(d)

    def check(self) -> str:
        self._data()
        return f"{self.repo} (fake)"


class FakeLinearClient:
    """Mimics LinearClient's normalized API on a JSON file."""

    DEFAULT_STATES = [
        {"id": "st-triage", "name": "Triage", "type": "triage", "position": 0},
        {"id": "st-backlog", "name": "Backlog", "type": "backlog", "position": 1},
        {"id": "st-todo", "name": "Todo", "type": "unstarted", "position": 2},
        {"id": "st-progress", "name": "In Progress", "type": "started", "position": 3},
        {"id": "st-review", "name": "In Review", "type": "started", "position": 4},
        {"id": "st-done", "name": "Done", "type": "completed", "position": 5},
        {"id": "st-canceled", "name": "Canceled", "type": "canceled", "position": 6},
    ]

    def __init__(self, path: str, team_key: str) -> None:
        self.st = _FakeState(path)
        self.team_key = team_key

    def _data(self) -> Dict[str, Any]:
        d = self.st.load()
        if d.get("unreachable"):
            raise TrackerError("fake tracker unreachable")
        ln = d.setdefault("linear", {})
        ln.setdefault("team", {"id": "team-1", "key": self.team_key, "name": self.team_key})
        ln.setdefault("states", self.DEFAULT_STATES)
        ln.setdefault("labels", [])
        ln.setdefault("cycles", [])
        ln.setdefault("projects", [])
        ln.setdefault("users", [{"id": "u-1", "email": "dev@example.com", "name": "dev"}])
        ln.setdefault("issues", [])
        ln.setdefault("comments", [])
        ln.setdefault("relations", [])
        return d

    def _save(self, d: Dict[str, Any]) -> None:
        self.st.save(d)

    def team(self, key: str) -> Dict[str, Any]:
        d = self._data()
        ln = d["linear"]
        if key != ln["team"]["key"]:
            raise TrackerError(f"Linear team '{key}' not found or not accessible")
        self._save(d)
        return json.loads(json.dumps({**ln["team"], "states": ln["states"], "labels": ln["labels"], "cycles": ln["cycles"], "projects": ln["projects"]}))

    def _view(self, d: Dict[str, Any], i: Dict[str, Any]) -> Dict[str, Any]:
        ln = d["linear"]
        state = next(s for s in ln["states"] if s["id"] == i["state_id"])
        user = next((u for u in ln["users"] if u["id"] == i.get("assignee_id")), None)
        cyc = next((c for c in ln["cycles"] if c["id"] == i.get("cycle_id")), None)
        proj = next((p for p in ln["projects"] if p["id"] == i.get("project_id")), None)
        parent = next((p for p in ln["issues"] if p["id"] == i.get("parent_id")), None)
        blocked = [
            {"identifier": next(x["identifier"] for x in ln["issues"] if x["id"] == r["issue"]), "relation_id": r["id"]}
            for r in ln["relations"] if r["related"] == i["id"] and r["type"] == "blocks"
        ]
        return {
            "id": i["id"], "identifier": i["identifier"], "url": f"https://linear.app/x/issue/{i['identifier']}",
            "title": i["title"], "description": i.get("description") or "", "priority": i.get("priority", 0),
            "state": {"id": state["id"], "name": state["name"], "type": state["type"]},
            "labels": [l["name"] for l in ln["labels"] if l["id"] in i.get("label_ids", [])],
            "assignee": {"id": user["id"], "email": user["email"], "name": user["name"]} if user else None,
            "cycle": {"id": cyc["id"], "number": cyc["number"], "name": cyc.get("name")} if cyc else None,
            "project": {"id": proj["id"], "name": proj["name"]} if proj else None,
            "parent": parent["identifier"] if parent else None,
            "blocked_by": blocked, "pull_requests": [],
            "created_at": i.get("created_at", ""), "updated_at": i.get("updated_at", ""),
        }

    def list_issues(self, team_id: str) -> List[Dict[str, Any]]:
        d = self._data()
        return [self._view(d, i) for i in d["linear"]["issues"]]

    def get_issue(self, identifier: str) -> Optional[Dict[str, Any]]:
        d = self._data()
        i = next((x for x in d["linear"]["issues"] if x["identifier"] == identifier or x["id"] == identifier), None)
        return self._view(d, i) if i else None

    def _apply(self, i: Dict[str, Any], inp: Dict[str, Any]) -> None:
        mapping = {"title": "title", "description": "description", "priority": "priority", "stateId": "state_id",
                   "labelIds": "label_ids", "assigneeId": "assignee_id", "cycleId": "cycle_id", "projectId": "project_id", "parentId": "parent_id"}
        for k, v in inp.items():
            if k in mapping:
                i[mapping[k]] = v
        i["updated_at"] = utc_now_iso()

    def create_issue(self, inp: Dict[str, Any]) -> Dict[str, Any]:
        d = self._data()
        ln = d["linear"]
        n = len(ln["issues"]) + 1
        i = {"id": f"iss-{n}", "identifier": f"{ln['team']['key']}-{n}", "state_id": "st-backlog", "label_ids": [], "created_at": utc_now_iso()}
        self._apply(i, inp)
        ln["issues"].append(i)
        self._save(d)
        return self._view(d, i)

    def update_issue(self, issue_id: str, inp: Dict[str, Any]) -> None:
        d = self._data()
        i = next(x for x in d["linear"]["issues"] if x["id"] == issue_id)
        self._apply(i, inp)
        self._save(d)

    def list_comments(self, issue_id: str) -> List[Dict[str, Any]]:
        d = self._data()
        return [{"id": c["id"], "body": c["body"]} for c in d["linear"]["comments"] if c["issue"] == issue_id]

    def create_comment(self, issue_id: str, body: str) -> None:
        d = self._data()
        d["linear"]["comments"].append({"id": f"c-{len(d['linear']['comments']) + 1}", "issue": issue_id, "body": body})
        self._save(d)

    def update_comment(self, comment_id: str, body: str) -> None:
        d = self._data()
        for c in d["linear"]["comments"]:
            if c["id"] == comment_id:
                c["body"] = body
        self._save(d)

    def create_relation(self, blocker_id: str, blocked_id: str) -> None:
        d = self._data()
        d["linear"]["relations"].append({"id": f"r-{len(d['linear']['relations']) + 1}", "issue": blocker_id, "related": blocked_id, "type": "blocks"})
        self._save(d)

    def delete_relation(self, relation_id: str) -> None:
        d = self._data()
        d["linear"]["relations"] = [r for r in d["linear"]["relations"] if r["id"] != relation_id]
        self._save(d)

    def create_label(self, team_id: str, name: str, color: str) -> Dict[str, Any]:
        d = self._data()
        lab = {"id": f"lbl-{len(d['linear']['labels']) + 1}", "name": name}
        d["linear"]["labels"].append(lab)
        self._save(d)
        return lab

    def find_user(self, q: str) -> Optional[str]:
        d = self._data()
        u = next((u for u in d["linear"]["users"] if q in (u["email"], u["name"])), None)
        return u["id"] if u else None

    def create_project(self, team_id: str, name: str, description: str, start: str, target: str) -> None:
        d = self._data()
        d["linear"]["projects"].append({"id": f"p-{len(d['linear']['projects']) + 1}", "name": name, "description": description, "startDate": start, "targetDate": target, "state": "planned"})
        self._save(d)

    def update_project(self, project_id: str, fields: Dict[str, Any]) -> None:
        d = self._data()
        for p in d["linear"]["projects"]:
            if p["id"] == project_id:
                p.update(fields)
        self._save(d)

    def create_cycle(self, team_id: str, name: str, description: str, start: str, end: str) -> None:
        d = self._data()
        n = max([c["number"] for c in d["linear"]["cycles"]] + [0]) + 1
        d["linear"]["cycles"].append({"id": f"cy-{n}", "number": n, "name": name, "description": description, "startsAt": start, "endsAt": end})
        self._save(d)

    def update_cycle(self, cycle_id: str, fields: Dict[str, Any]) -> None:
        d = self._data()
        for c in d["linear"]["cycles"]:
            if c["id"] == cycle_id:
                c.update(fields)
        self._save(d)

    def check(self) -> str:
        self._data()
        return "authenticated as dev@example.com (fake)"


def _make_client(provider: str, target: str) -> Any:
    fake = os.environ.get("FACTORIUM_FAKE_TRACKER")
    if provider == "github":
        return FakeGitHubClient(fake, target) if fake else GitHubClient(target)
    if provider == "linear":
        return FakeLinearClient(fake, target) if fake else LinearClient()
    raise TrackerError(f"Unknown provider '{provider}'")


# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------

def provider_of(cfg: Dict[str, Any]) -> str:
    stores = cfg.get("stores") if isinstance(cfg.get("stores"), dict) else {}
    work = (stores or {}).get("work") if isinstance((stores or {}).get("work"), dict) else {}
    return str((work or {}).get("provider") or "local").lower()


def get_work_store(fdir: Path, cfg: Dict[str, Any], H: Any) -> WorkStore:
    prov = provider_of(cfg)
    if prov == "local":
        return LocalWorkStore(fdir, cfg, H)
    if prov == "github":
        return GitHubWorkStore(fdir, cfg, H)
    if prov == "linear":
        return LinearWorkStore(fdir, cfg, H)
    raise TrackerError(f"Unknown stores.work.provider '{prov}' (expected local, github, or linear)")
