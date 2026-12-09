"""
Change requests and traceability — the deterministic half of /change-request and
/dev-tasks-planner's CR mode.

Git is the change log: a change request is a commit/PR that touches docs/. This module reads the
diff of docs/requirements, docs/arch-docs and docs/designs, works out which IDs were changed,
added or removed, writes the CR record (formats.cr), and lists exactly which dev-task rows trace
to those IDs — so re-planning touches those rows and nothing else.
"""

import difflib
import json
import logging
import re
import subprocess
from datetime import date
from pathlib import Path

from mcp.server.fastmcp import FastMCP

from tools.epav.formats import cr as cr_format
from tools.epav.formats import guides, tasks
from tools.epav.formats.ids import extract_ids, format_id_list, kind_of

logger = logging.getLogger(__name__)

DOC_DIRS = ["docs/requirements", "docs/arch-docs", "docs/designs"]
CR_DIR = Path("docs/change-requests")
_CR_ID = re.compile(r"^CR-\d+$")


class GitError(Exception):
    pass


_MAX_ERROR = 2000


def _git_message(text: str) -> str:
    """git's own message, whole when short; a long one is cut at a line end and says so."""
    text = text.strip()
    if len(text) <= _MAX_ERROR:
        return text
    cut = text.rfind("\n", 0, _MAX_ERROR)
    cut = cut if cut > 0 else _MAX_ERROR
    return text[:cut] + f"\n… ({len(text) - cut} more characters)"


def _git(args: list[str]) -> str:
    try:
        r = subprocess.run(["git", *args], capture_output=True, text=True, timeout=60, encoding="utf-8", errors="replace")
    except FileNotFoundError:
        raise GitError("git is not installed")
    except subprocess.TimeoutExpired:
        raise GitError(f"git {' '.join(args)} timed out")
    if r.returncode != 0:
        raise GitError(_git_message(r.stderr or r.stdout))
    return r.stdout


def _require_repo() -> None:
    """Outside a repository `git diff` falls back to --no-index and prints its usage text."""
    try:
        r = subprocess.run(["git", "rev-parse", "--is-inside-work-tree"], capture_output=True, text=True, timeout=60, encoding="utf-8", errors="replace")
    except FileNotFoundError:
        raise GitError("git is not installed")
    except subprocess.TimeoutExpired:
        raise GitError("git rev-parse timed out")
    if r.returncode != 0 or r.stdout.strip() != "true":
        raise GitError(f"not a git repository: {Path.cwd()} — change requests are read from the git diff of docs/; "
                       "run this in the project's git checkout")


_LEAD = re.compile(r"^[\s|>*#+\-`]*(?:\*\*)?")
_NON_REQ = ("adr", "design", "change", "epic")


def _subject(line: str, patterns: dict | None) -> str | None:
    """The ID a line is about: the ID it starts with (a table row, bullet, heading or AC line).
    IDs further along a line are references ("serves BR-005", a release-scope list)."""
    rest = line[_LEAD.match(line).end():]
    found = extract_ids(rest[:40], patterns)
    return found[0] if found and rest.find(found[0]) <= 3 else None


def _heading_ids(text: str, patterns: dict | None) -> list[str | None]:
    """For every line (1-based index), the ID of the nearest heading above it that has one."""
    current, out = None, [None]
    for line in text.splitlines():
        stripped = line.lstrip()
        if stripped.startswith("#"):
            subj = _subject(line, patterns)
            if subj:
                current = subj                         # "### US-005 — Cancel" → lines below belong to US-005
            elif stripped.startswith(("# ", "## ")):
                current = None                         # a new top-level section without an ID
        out.append(current)
    return out


def _diff_path(raw: str) -> str | None:
    """Path from a '+++ b/…' / '--- a/…' line. Git appends a tab to paths with spaces and
    C-quotes unusual ones ("b/caf\\303\\251.md")."""
    raw = raw.rstrip("\t\r\n")
    if raw == "/dev/null":
        return None
    if raw.startswith('"') and raw.endswith('"'):
        raw = raw[1:-1].encode("latin-1", "backslashreplace").decode("unicode_escape").encode("latin-1").decode("utf-8", "replace")
    return raw[2:] if raw[:2] in ("a/", "b/") else raw


def _file_at(base: str, path: str) -> str:
    try:
        return _git(["show", f"{base}:{path}"])
    except GitError:
        return ""


def _version_pairs(base: str, dirs: list[str]) -> dict[str, str]:
    """New files that are a newer version of a file at `base` (ARCH-X-v2.0.md replacing
    ARCH-X-v1.0.md) → that older file. Without this, every ID in a v2 file counts as changed."""
    from tools.epav.arch_ingest import _version, version_key
    try:
        at_base = _git(["ls-tree", "-r", "--name-only", base, "--", *dirs]).split("\n")
        new = [l[2:] for l in _git(["diff", "--name-status", "--no-renames", base, "--", *dirs]).splitlines() if l.startswith("A\t")]
        new += _git(["ls-files", "--others", "--exclude-standard", "--", *dirs]).splitlines()
    except GitError:
        return {}
    pairs = {}
    for f in new:
        if not f.lower().endswith(".md"):
            continue
        older = [b for b in at_base if b and b != f and version_key(Path(b)) == version_key(Path(f))
                 and _version(Path(b).name) < _version(Path(f).name)]
        if older:
            pairs[f] = max(older, key=lambda b: _version(Path(b).name))
    return pairs


# ── reading a diff ───────────────────────────────────────────────────────────

_HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def _hunks(diff: str) -> list[tuple[str | None, str | None, list[tuple[int, str]], list[tuple[int, str]]]]:
    """(old path, new path, removed lines, added lines) per hunk, each line with its line number.
    The hunk header's counts say how many lines belong to it, so a removed Markdown rule ("---")
    is never read as a file header."""
    lines = diff.split("\n")
    out, old, new, i = [], None, None, 0
    while i < len(lines):
        line = lines[i]
        m = _HUNK.match(line)
        if not m:
            if line.startswith("--- "):
                old = _diff_path(line[4:])
            elif line.startswith("+++ "):
                new = _diff_path(line[4:])
            elif line.startswith("diff --git"):
                old = new = None
            i += 1
            continue
        o, oc = int(m.group(1)), int(m.group(2)) if m.group(2) is not None else 1
        n, nc = int(m.group(3)), int(m.group(4)) if m.group(4) is not None else 1
        minus, plus, seen_o, seen_n = [], [], 0, 0
        i += 1
        while i < len(lines) and (seen_o < oc or seen_n < nc):
            t = lines[i]
            if t.startswith("-"):
                minus.append((o, t[1:].rstrip("\r")))
                o, seen_o = o + 1, seen_o + 1
            elif t.startswith("+"):
                plus.append((n, t[1:].rstrip("\r")))
                n, seen_n = n + 1, seen_n + 1
            elif t.startswith(" "):
                o, n, seen_o, seen_n = o + 1, n + 1, seen_o + 1, seen_n + 1
            elif not t.startswith("\\"):
                break
            i += 1
        out.append((old, new, minus, plus))
    return out


def _norm(text: str) -> str:
    """A line with only its line end, surrounding spaces or a trailing comma changed is the same
    line (a JSON list item that gained a comma when an item was added after it)."""
    return text.replace("\r", "").strip().rstrip(",;").strip()


def _cancel(minus, plus):
    """Drop removed/added line pairs whose text is the same once normalised."""
    pool: dict[str, int] = {}
    for _, t in plus:
        pool[_norm(t)] = pool.get(_norm(t), 0) + 1
    kept_minus, matched = [], {}
    for no, t in minus:
        k = _norm(t)
        if pool.get(k):
            pool[k] -= 1
            matched[k] = matched.get(k, 0) + 1
        else:
            kept_minus.append((no, t))
    kept_plus = []
    for no, t in plus:
        k = _norm(t)
        if matched.get(k):
            matched[k] -= 1
        else:
            kept_plus.append((no, t))
    return kept_minus, kept_plus


def _pair(minus, plus):
    """Pair each removed line with the added line most like it (an edited table row or list)."""
    pairs, left = [], list(plus)
    for m in minus:
        best = max(left, key=lambda p: difflib.SequenceMatcher(None, _norm(m[1]), _norm(p[1])).ratio(), default=None)
        if best is not None and difflib.SequenceMatcher(None, _norm(m[1]), _norm(best[1])).ratio() >= 0.5:
            pairs.append((m, best))
            left.remove(best)
        else:
            pairs.append((m, None))
    pairs += [(None, p) for p in left]
    return pairs


def _file_kind(path: str) -> str:
    """How a changed docs/ file is read: requirements, architecture, the platform document, a
    design file (its screens, from design.json), or a guide (no IDs to record)."""
    from tools.epav.arch_ingest import classify, is_platform_doc
    p = Path(path)
    if p.name.upper().endswith("-GUIDE.MD"):
        return "guide"
    if path.startswith("docs/designs/"):
        return "design" if p.suffix.lower() in (".json", ".html", ".htm") else "req"
    if path.startswith("docs/arch-docs/"):
        if is_platform_doc(p):
            return "platform"
        return "guide" if classify(p) == "guide" else "arch"
    return "req"


# ── the platform document: what changed is an area, not an ID ───────────────

_OQ = re.compile(r"\bOQ-P\d+\b")
_SKIP_SECTIONS = {"document metadata"}


def _platform_sections(text: str, areas: list[str]) -> list[str | None]:
    """For every line (1-based index), the platform area it belongs to ("Hosting", from a ### heading
    under Platform Choices, named as the guide names it) or its ## section ("Environments", "Pipeline")."""
    keys = [(guides.heading_key(a), a) for a in areas]
    out, section, label = [None], None, None
    for line in text.splitlines():
        if line.startswith("## ") or line.startswith("# "):
            title = re.sub(r"^#+\s*[\d.\\]*\s*", "", line).strip()
            section = guides.heading_key(title)
            label = None if line.startswith("# ") else title
        elif line.startswith("### ") and section and "platform choices" in section:
            k = guides.heading_key(line)
            label = next((a for key, a in keys if key and (k == key or k.startswith(key) or f" {key}" in f" {k}")),
                         re.sub(r"^#+\s*[\d.\\]*\s*", "", line).strip())
        out.append(label)
    return out


def _oq_areas(text: str, labels: list[str | None]) -> dict[str, set[str]]:
    """OQ-P<n> → the areas/sections that cite it (outside Open Questions)."""
    out: dict[str, set[str]] = {}
    for no, line in enumerate(text.splitlines(), start=1):
        lab = labels[no] if no < len(labels) else None
        if lab and guides.heading_key(lab) != "open questions":
            for oq in _OQ.findall(line):
                out.setdefault(oq, set()).add(lab)
    return out


def _platform_labels(line: str, label: str | None, oq_map: dict[str, set[str]]) -> set[str]:
    if not label or guides.heading_key(label) in _SKIP_SECTIONS:
        return set()
    if guides.heading_key(label) == "open questions":
        cited = set().union(*[oq_map.get(oq, set()) for oq in _OQ.findall(line)]) if _OQ.search(line) else set()
        return cited or {label}
    return {label}


def diff_ids(base: str, patterns: dict | None = None, include_untracked: bool = True) -> dict:
    """Requirement IDs changed in docs/ since `base` (working tree included).

    Each changed line is classified by what it is ABOUT: the ID it starts with, or else the ID of
    the heading it sits under (a new AC bullet under "### US-005" changes US-005). IDs merely
    mentioned further along a requirements line are references and don't count.
      changed = about an ID on both sides, or an ID that existed before
      added   = about an ID that's new to the docs
      removed = about an ID that's gone from the docs
    Architecture lines that don't start with an ID (a component row, a Covers line) change the
    IDs they cite: the IDs added to or dropped from the line, or — when only its words changed —
    every ID on it. design.json and frames change their screens (DES IDs). An epic ADR file
    edited outside any requirement's line changes its epic. The platform document's changes are
    its areas ("platform_areas"). Lines that change and cite no ID at all are "untraced".
    Design-screen, ADR and epic IDs that changed are reported as "other".
    """
    _require_repo()
    empty = {"files": [], "changed": [], "added": [], "removed": [], "other": [], "related": [], "platform_areas": [],
             "untraced": []}
    dirs = [d for d in DOC_DIRS if Path(d).exists()]
    if not dirs:
        return empty
    # A new version of a doc is compared with the version it replaces, not with nothing.
    pairs = _version_pairs(base, dirs)
    excluded = [f":(exclude){n}" for n in pairs] + [f":(exclude){o}" for o in pairs.values() if not Path(o).exists()]
    # --ignore-cr-at-eol: a file re-saved with Windows line ends changes nothing.
    diff = _git(["diff", "-U0", "--no-color", "--ignore-cr-at-eol", base, "--", *dirs, *excluded])
    for new_path, old_path in pairs.items():
        old_lines = _file_at(base, old_path).splitlines()
        new_lines = Path(new_path).read_text(encoding="utf-8", errors="replace").splitlines()
        diff += "\n" + "\n".join(difflib.unified_diff(old_lines, new_lines, f"a/{old_path}", f"b/{new_path}", n=0, lineterm="")) + "\n"

    areas_known = guides.load_guide(Path("docs/arch-docs/ARCHITECTURE-GUIDE.md"), "architecture").platform_areas \
        or list(guides.DEFAULT_PLATFORM_AREAS)
    plus_ids, minus_ids, parents, files, other = set(), set(), set(), [], set()
    unexplained: set[str] = set()                  # arch files edited outside any requirement's line
    reworded: list[set[str]] = []                  # arch lines whose words changed but not their IDs
    untraced: dict[str, list[str]] = {}
    platform_areas: set[str] = set()
    cache: dict[tuple[str, str], object] = {}

    def text_of(side: str, path: str) -> str:
        key = ("text", side, path)
        if key not in cache:
            p = Path(path)
            cache[key] = (p.read_text(encoding="utf-8", errors="replace") if p.is_file() else "") if side == "+" \
                else _file_at(base, path)
        return cache[key]

    def heads(side: str, path: str | None) -> list:
        if not path:
            return []
        key = ("heads", side, path)
        if key not in cache:
            cache[key] = _heading_ids(text_of(side, path), patterns)
        return cache[key]

    def at(lst, no):
        return lst[no] if 0 <= no < len(lst) else None

    is_req = lambda i: kind_of(i, patterns) not in _NON_REQ   # noqa: E731

    for old_path, new_path, minus, plus in _hunks(diff):
        path = new_path or old_path
        if not path:
            continue
        if path not in files:
            files.append(path)
        kind = _file_kind(path)
        minus, plus = _cancel(minus, plus)
        if kind in ("design", "guide") or not (minus or plus):
            continue
        if kind == "platform":
            for side, items, p in (("-", minus, old_path), ("+", plus, new_path)):
                if not p:
                    continue
                labels = cache.setdefault(("labels", side, p), _platform_sections(text_of(side, p), areas_known))
                oq_map = cache.setdefault(("oq", side, p), _oq_areas(text_of(side, p), labels))
                for no, t in items:
                    if t.strip():
                        platform_areas |= _platform_labels(t, at(labels, no), oq_map)
            continue
        refs = []                                     # architecture lines that don't start with an ID
        for side, items, p in (("-", minus, old_path), ("+", plus, new_path)):
            hd = heads(side, p)
            target = plus_ids if side == "+" else minus_ids
            for no, t in items:
                if not t.strip():
                    continue
                head = at(hd, no)
                own = _subject(t, patterns)
                subj = own or head
                line_ids = extract_ids(t, patterns)
                if subj:
                    target.add(subj)
                if head and head != subj:
                    parents.add(head)          # an AC added under "### US-005" changes US-005 too
                explained = bool(subj and is_req(subj))
                if kind == "arch" and not own and line_ids:
                    refs.append((side, no, t))
                    explained = explained or any(is_req(i) for i in line_ids)
                if kind == "arch" and not explained:
                    unexplained.add(path)
                if not subj and not line_ids:
                    untraced.setdefault(path, []).append(t.strip()[:200])
        if refs:
            for m, p in _pair([(no, t) for s, no, t in refs if s == "-"], [(no, t) for s, no, t in refs if s == "+"]):
                before = set(extract_ids(m[1], patterns)) if m else set()
                after = set(extract_ids(p[1], patterns)) if p else set()
                if before == after:            # only its words changed: decided below
                    reworded.append(after)
                else:                          # IDs added to / dropped from the line
                    plus_ids.update(after - before)
                    minus_ids.update(before - after)
    if include_untracked:
        for f in _git(["ls-files", "--others", "--exclude-standard", "--", *dirs]).split("\n"):
            if not f or f in pairs:
                continue                                   # a new version: already diffed against the old one
            p = Path(f)
            if not p.is_file() or p.stat().st_size >= 5_000_000:
                continue
            kind = _file_kind(f)
            if kind == "design" or p.suffix.lower() in (".md", ".txt", ".html", ".csv"):
                files.append(f)
            if kind in ("design", "guide") or p.suffix.lower() not in (".md", ".txt", ".html", ".csv"):
                continue
            text = p.read_text(encoding="utf-8", errors="replace")
            if kind == "platform":
                labels = _platform_sections(text, areas_known)
                platform_areas |= {lab for lab in labels[1:] if lab and guides.heading_key(lab) not in _SKIP_SECTIONS}
                continue
            if kind == "arch":
                unexplained.add(f)                         # a new ADR file: its epic is new or changed
            for l in text.splitlines():
                if (s := _subject(l, patterns)):
                    plus_ids.add(s)
    # A reworded architecture line (a component row, a data-model row) that cites a requirement this
    # change already touches is that requirement's follow-through; one that cites none of them is a
    # change of its own, so every ID it cites is affected.
    touched_req = {i for i in plus_ids | minus_ids | parents if is_req(i)}
    for ids in reworded:
        if not ids & touched_req:
            plus_ids.update(ids)
            minus_ids.update(ids)
    current = set()
    for d in dirs:
        for p in Path(d).rglob("*"):
            if p.is_file() and p.suffix.lower() in (".md", ".txt", ".json", ".html") and p.stat().st_size < 5_000_000:
                current |= set(extract_ids(p.read_text(encoding="utf-8", errors="replace"), patterns))
    changed = (plus_ids & minus_ids) | {i for i in plus_ids - minus_ids if _seen_before(i, base, dirs)} \
        | {i for i in minus_ids - plus_ids if i in current} \
        | {i for i in parents if i in current and (i in minus_ids or _seen_before(i, base, dirs))}  # a new heading is added, not changed
    added = {i for i in plus_ids - minus_ids if i not in changed}
    removed = {i for i in minus_ids - plus_ids if i not in current}
    req = lambda ids: sorted(i for i in ids if is_req(i))  # noqa: E731
    other |= {i for i in plus_ids | minus_ids | parents if kind_of(i, patterns) in ("adr", "design", "epic")}
    artifacts = {f: _artifact_ids([f], base, patterns) for f in files if _file_kind(f) == "design" or f in unexplained}
    for ids in artifacts.values():
        other |= ids
    # A screen, ADR or epic that serves a requirement this change touches was edited for it: it is
    # "related" (its rows are re-planned through that requirement). One that serves none of them is a
    # change of its own: "other", recorded as changed, so the rows that trace it are re-planned.
    touched_req = set(changed | added | removed) - {i for i in changed | added | removed if not is_req(i)}
    related = {i for i in other if touched_req and _serves(i, base, patterns) & touched_req}
    other -= related
    # Lines that cite no ID are only untraced when nothing else in their file was recorded for them.
    untraced = {f: ls for f, ls in untraced.items()
                if _file_kind(f) not in ("design", "guide", "platform") and not artifacts.get(f) and "graphify-out" not in f}
    return {"files": sorted(set(files)), "changed": req(changed), "added": req(added), "removed": req(removed),
            "other": sorted(other), "related": sorted(related), "platform_areas": sorted(platform_areas),
            "untraced": [{"file": f, "lines": ls[:5], "count": len(ls)} for f, ls in sorted(untraced.items())]}


def _doc_texts(folder: str, base: str, suffixes: tuple[str, ...]) -> list[tuple[Path, str]]:
    """Every file under `folder` now, and the ones only `base` still has (a deleted file's IDs count)."""
    out, seen = [], set()
    root = Path(folder)
    if root.is_dir():
        for p in sorted(root.rglob("*")):
            if p.is_file() and p.suffix.lower() in suffixes and "graphify-out" not in p.parts and p.stat().st_size < 5_000_000:
                out.append((p, p.read_text(encoding="utf-8", errors="replace")))
                seen.add(p.as_posix())
    try:
        for f in _git(["ls-tree", "-r", "--name-only", base, "--", folder]).split("\n"):
            if f and f not in seen and Path(f).suffix.lower() in suffixes and "graphify-out" not in f:
                out.append((Path(f), _file_at(base, f)))
    except GitError:
        pass
    return out


def _serves(ident: str, base: str, patterns: dict | None) -> set[str]:
    """The requirement IDs a screen, ADR or epic serves: a screen's trace_ids (design.json), an epic's
    Covers line (else every ID its ADR file cites), an ADR's own section plus its epic's Covers."""
    from tools.epav.arch_ingest import _COVERS_LINE, epic_of
    kind = kind_of(ident, patterns)
    req = lambda ids: {i for i in ids if kind_of(i, patterns) not in _NON_REQ}   # noqa: E731
    out: set[str] = set()
    if kind == "design":
        for _, text in _doc_texts("docs/designs", base, (".json",)):
            sc = _screens(text).get(ident)
            if sc:
                out |= req(sc.get("trace_ids") or [])
        return out
    for p, text in _doc_texts("docs/arch-docs", base, (".md",)):
        epic = epic_of(p, text) if p.name.upper().startswith("ADR") else None
        covers = _COVERS_LINE.search(text[:3000])
        epic_ids = req(extract_ids(covers.group(1) if covers else text, patterns)) if epic else set()
        if kind == "epic" and epic and epic[0] == ident:
            out |= epic_ids
        elif kind == "adr" and ident in text:
            heads = _heading_ids(text, patterns)
            out |= req(i for no, line in enumerate(text.splitlines(), start=1)
                       if no < len(heads) and heads[no] == ident for i in extract_ids(line, patterns))
            out |= epic_ids
    return out


def _artifact_ids(files: list[str], base: str, patterns: dict | None) -> set[str]:
    """IDs of the architecture artefacts a change touched even when no changed line names them:
    an epic ADR file's epic (its "Epic: E001" line or file name) and an ADR ID in a file name."""
    from tools.epav.arch_ingest import epic_of
    out = set()
    for f in files:
        if f.startswith("docs/designs/"):
            out |= _screen_ids(f, base)
            continue
        if not f.startswith("docs/arch-docs/"):
            continue
        p = Path(f)
        out |= {i for i in extract_ids(p.name, patterns) if kind_of(i, patterns) == "adr"}
        text = p.read_text(encoding="utf-8", errors="replace") if p.is_file() else _file_at(base, f)
        epic = epic_of(p, text or "")
        if epic:
            out.add(epic[0])
    return out


def _screens(text: str) -> dict[str, dict]:
    try:
        return {sc["id"]: sc for sc in json.loads(text or "{}").get("screens", []) if isinstance(sc, dict) and sc.get("id")}
    except (ValueError, AttributeError):
        return {}


def _screen_ids(f: str, base: str) -> set[str]:
    """Design screens a changed design file belongs to: in design.json, the screens whose entry
    changed (or was added/removed); for a frame or component file, the screens that point at it."""
    p = Path(f)
    if p.name == "design.json":
        new = _screens(p.read_text(encoding="utf-8", errors="replace") if p.is_file() else "")
        old = _screens(_file_at(base, f))
        return {i for i in new.keys() | old.keys() if new.get(i) != old.get(i)}
    for d in [p.parent, *p.parents]:
        dj = d / "design.json"
        if dj.is_file():
            rel = p.relative_to(d).as_posix()
            return {i for i, sc in _screens(dj.read_text(encoding="utf-8", errors="replace")).items()
                    if rel in (sc.get("frame"), sc.get("component"))}
        if d.as_posix() in ("docs/designs", "docs", "."):
            break
    return set()


def _seen_before(ident: str, base: str, dirs: list[str]) -> bool:
    try:
        return bool(_git(["grep", "-l", "-F", ident, base, "--", *dirs]).strip())
    except GitError:
        return False


def task_files() -> list[Path]:
    root = Path("docs/dev-tasks")
    return sorted(p for p in root.rglob("*.csv") if "graphify-out" not in p.parts) if root.is_dir() else []


def record_from_diff(cr_id: str, title: str, day: str, d: dict, reason: str = "") -> cr_format.ChangeRequest:
    """The record for a diff_ids() result. Screens, ADRs and epics changed on their own are recorded
    as changed, with the requirement IDs — a task that traces only such a screen is re-planned even
    when a requirement changed too. The ones edited for a requirement the change touches are kept
    as related_ids: listed, re-planned through that requirement."""
    changed = d["changed"] + [i for i in d.get("other", []) if i not in d["changed"]]
    return cr_format.ChangeRequest(cr_id, title, day, changed_ids=changed, added_ids=d["added"],
                                   removed_ids=d["removed"], files=d["files"], reason=reason,
                                   platform_areas=d.get("platform_areas", []), related_ids=d.get("related", []))


def _row_text(row: dict) -> str:
    return " ".join(str(v) for v in row.values()).lower()


def _platform_hits(rows_by_file: dict, cr: cr_format.ChangeRequest) -> dict[tuple[str, str], list[str]]:
    """(file, task_id) → the platform areas that pull the row in. A row is hit when it names the area
    ("platform document §3 Container Registry"), or cites the platform document without naming any
    area; an area no row names pulls in every DevOps row (ROLE or LABELS "devops"), labelled so —
    the platform document is what DevOps tasks are built from."""
    from tools.epav.arch_ingest import is_platform_doc
    if not cr.platform_areas:
        return {}
    known = guides.load_guide(Path("docs/arch-docs/ARCHITECTURE-GUIDE.md"), "architecture").platform_areas \
        or list(guides.DEFAULT_PLATFORM_AREAS)
    names = list(dict.fromkeys([*known, *cr.platform_areas, "Environments", "Pipeline", "Constraints"]))
    word = lambda a: re.compile(r"(?<![a-z0-9])" + re.escape(a.lower()) + r"(?![a-z0-9])")   # noqa: E731
    docs = {re.sub(r"(?i)-v\d+(\.\d+)*$", "", Path(f).stem).lower() for f in cr.files if is_platform_doc(Path(f))}
    hits: dict[tuple[str, str], list[str]] = {}
    for area in cr.platform_areas:
        rx = word(area)
        found = []
        for f, rows in rows_by_file.items():
            for r in rows:
                t = _row_text(r)
                cites_doc = "platform document" in t or any(d and d in t for d in docs)
                if rx.search(t) or (cites_doc and not any(word(n).search(t) for n in names)):
                    found.append((f, r))
        label = f"platform: {area}"
        if not found:
            found = [(f, r) for f, rows in rows_by_file.items() for r in rows
                     if "devops" in f"{r.get('role', '')} {r.get('labels', '')}".lower()]
            label = f"platform: {area} (no task names it — every DevOps task)"
        for f, r in found:
            hits.setdefault((Path(f).as_posix(), r.get("task_id", "")), []).append(label)
    return hits


def affected(cr: cr_format.ChangeRequest, patterns: dict | None = None) -> list[dict]:
    """Rows that trace a touched ID. A touched epic (an architecture change to that epic) re-plans
    its whole task file: the file whose Epic row names it. A touched platform area re-plans the
    DevOps rows built on it."""
    epics = {i for i in cr.touched_ids if kind_of(i, patterns) == "epic"}
    rows_by_file = {f: tasks.read_tasks(f).rows for f in task_files()}
    platform = _platform_hits(rows_by_file, cr)
    out = []
    for f, rows in rows_by_file.items():
        epic_file = bool(epics) and any(
            r.get("issue_type", "").lower() == "epic" and epics & set(extract_ids(" ".join(r.values()), patterns))
            for r in rows)
        traced = rows if epic_file else cr_format.affected_rows(rows, cr, patterns)
        for row in rows:
            areas = platform.get((Path(f).as_posix(), row.get("task_id", "")), [])
            if not any(row is t for t in traced) and not areas:
                continue
            hit = (sorted(set(cr.touched_ids) & set(extract_ids(" ".join(row.values()), patterns)))
                   or (sorted(epics) if epic_file else [])) + areas
            out.append({"file": Path(f).as_posix(), "task_id": row.get("task_id", ""), "summary": row.get("summary", ""),
                        "status": row.get("status", ""), "ids": hit})
    # A related screen is re-planned through the requirement it was edited for — but only when that
    # requirement already has rows. A requirement new in this change has none yet, so the rows that
    # build the screen are the ones to re-plan.
    covered = {i for r in out for i in r["ids"]}
    for ident in getattr(cr, "related_ids", []) or []:
        if kind_of(ident, patterns) != "design":
            continue
        served = _serves(ident, "HEAD", patterns) & set(cr.touched_ids)
        if served & covered:
            continue
        for f, rows in rows_by_file.items():
            for row in rows:
                if row.get("issue_type", "").lower() == "epic":
                    continue
                if ident in extract_ids(" ".join(row.values()), patterns):
                    hit = next((r for r in out if r["file"] == Path(f).as_posix() and r["task_id"] == row.get("task_id", "")), None)
                    if hit is None:
                        out.append({"file": Path(f).as_posix(), "task_id": row.get("task_id", ""), "summary": row.get("summary", ""),
                                    "status": row.get("status", ""), "ids": [ident]})
                    elif ident not in hit["ids"]:
                        hit["ids"].append(ident)
    return out


def propose_trace_ids(path: Path, patterns: dict | None = None) -> list[dict]:
    """For each row: the IDs its text already cites (requirements, design screens, ADRs)."""
    tf = tasks.read_tasks(path)
    out = []
    for r in tf.rows:
        text = " ".join(v for k, v in r.items() if k != "trace_ids")
        found = [i for i in extract_ids(text, patterns) if kind_of(i, patterns) not in ("change", "epic")]
        current = extract_ids(r.get("trace_ids", ""), patterns)
        merged = list(dict.fromkeys(current + found))
        out.append({"task_id": r.get("task_id", ""), "current": current, "proposed": merged,
                    "changed": merged != current})
    return out


def _patterns() -> dict:
    return guides.load_guide(Path("docs/requirements/REQUIREMENTS-GUIDE.md"), "requirements").id_patterns


def register_change_request_tools(mcp: FastMCP) -> None:

    @mcp.tool()
    async def record_change_request(
        cr_id: str,
        title: str = "",
        base: str = "HEAD",
        reason: str = "",
        write: bool = False,
    ) -> str:
        """
        Work out what a change request changed in docs/ and which dev tasks it affects.

        Reads the git diff of docs/requirements, docs/arch-docs and docs/designs since `base`
        (uncommitted edits and new files included), extracts the requirement IDs that were
        changed / added / removed (the project's own ID scheme), the design screens, ADRs and
        epics that changed, and the platform document's areas that changed, and lists every
        dev-task row that traces to them. With write=True, writes docs/change-requests/<cr_id>.json.

        Args:
            cr_id: e.g. "CR-004".
            title: one line. Required for a new record; a later part of an existing record keeps
                   the record's title and may leave it out.
            base: git revision the change request starts from (default HEAD = only uncommitted edits;
                  use the branch point, e.g. "main", when the edits are already committed).
            reason: why the change was requested.
            write: write the record (do it after the user approves).

        Returns:
            JSON with "status": ok | no_changes | untraced_changes | no_new_changes | invalid |
            git_error | error, the record, the affected task rows (file, task_id, summary, status, ids —
            the IDs, or "platform: <area>", that pulled the row in), files written, and
            `untraced_changes`: edited lines that cite no ID (an ARCH doc's prose, a Choice line) —
            nothing traces them to a task, so say which tasks they affect. `untraced_changes` as the
            status means nothing else changed: no record is written.
            When docs/change-requests/<cr_id>.json already exists (a later part of the same change —
            typically the designer's screens): the new IDs are added to it as an `updates` entry,
            and `new_ids` / `newly_affected_tasks` say what this part adds.
        """
        try:
            if not _CR_ID.match(cr_id):
                return json.dumps({"status": "invalid", "error": f"cr_id must look like CR-004, got {cr_id!r}"})
            patterns = _patterns()
            path = CR_DIR / f"{cr_id}.json"
            if not title.strip() and not path.is_file():
                return json.dumps({"status": "invalid", "error": f"title is required: {path} doesn't exist yet, so this is a new "
                                                                 "change request (a later part of an existing one may leave it out)"})
            d = diff_ids(base, patterns)
            record = record_from_diff(cr_id, title, date.today().isoformat(), d, reason)
            update = None
            if path.is_file():
                # A later part of the same change request (e.g. the designer's screens after the
                # requirements were merged): add to the record, keep what it already holds.
                old = cr_format.read_cr(path)
                new_ids = [i for i in record.touched_ids if i not in old.touched_ids]
                new_areas = [a for a in record.platform_areas if a not in old.platform_areas]
                new_related = [i for i in record.related_ids if i not in old.related_ids and i not in old.touched_ids]
                merge = lambda a, b: a + [x for x in b if x not in a]   # noqa: E731
                update = {"date": record.date, "ids": new_ids, "files": [f for f in record.files if f not in old.files]}
                if new_areas:
                    update["platform_areas"] = new_areas
                if new_related:
                    update["related_ids"] = new_related
                record = cr_format.ChangeRequest(
                    old.id, old.title, old.date, changed_ids=merge(old.changed_ids, record.changed_ids),
                    added_ids=merge(old.added_ids, record.added_ids), removed_ids=merge(old.removed_ids, record.removed_ids),
                    files=merge(old.files, record.files), reason=old.reason or reason,
                    platform_areas=merge(old.platform_areas, record.platform_areas),
                    related_ids=[i for i in merge(old.related_ids, record.related_ids)
                                 if i not in merge(old.changed_ids, record.changed_ids)],
                    updates=old.updates + ([update] if new_ids or new_areas or new_related else []))
            rows = affected(record, patterns)
            status = "ok" if record.touched_ids or record.platform_areas else \
                "untraced_changes" if d["untraced"] else "no_changes"
            if update is not None and not update["ids"] and not update.get("platform_areas") and not update.get("related_ids"):
                status = "no_new_changes"
            written = []
            if write and status == "ok":
                cr_format.write_cr(path, record)
                written.append(Path(path).as_posix())
            extra = {}
            if update is not None:
                newly = cr_format.ChangeRequest(cr_id, record.title, record.date, changed_ids=update["ids"],
                                                files=record.files, platform_areas=update.get("platform_areas", []))
                extra = {"updating_existing_record": True, "new_ids": update["ids"],
                         "new_platform_areas": update.get("platform_areas", []),
                         "new_related_ids": update.get("related_ids", []),
                         "newly_affected_tasks": affected(newly, patterns)}
            hint = {
                "no_changes": f"No requirement, ADR, epic or screen IDs and no platform area changed in docs/ since {base}.",
                "untraced_changes": "The docs changed, but the edited lines cite no requirement, ADR, epic or screen ID "
                                    "(see untraced_changes): nothing traces them to a task. Name the IDs or tasks they "
                                    "affect — put the ID on the edited line — and run this again. No record was written.",
                "no_new_changes": f"{cr_id} already records every ID changed since {base}.",
            }.get(status)
            if status == "ok" and d["untraced"]:
                hint = "Some edited lines cite no ID (see untraced_changes): check which tasks they affect."
            return json.dumps({"status": status, "record": json.loads(record.to_json()), **extra,
                               "other_ids_touched": sorted(set(d["other"]) | set(d["related"])), "affected_tasks": rows,
                               "untraced_changes": d["untraced"],
                               "files_written": written, **({"hint": hint} if hint else {})},
                              indent=2)
        except GitError as e:
            return json.dumps({"status": "git_error", "error": str(e)})
        except Exception as e:
            logger.exception("record_change_request failed")
            return json.dumps({"status": "error", "error": f"Unexpected error: {e}"})

    @mcp.tool()
    async def trace_tasks(csv_path: str = "", cr_id: str = "", write: bool = False) -> str:
        """
        Traceability for dev tasks.

        Without cr_id: for each row of a task file, the requirement/design/ADR IDs its text already
        cites, proposed for the TRACE_IDS column (write=True fills them in, keeping existing ones).
        With cr_id: the rows across docs/dev-tasks/ that trace to that change request's IDs and
        platform areas — the only rows /dev-tasks-planner should re-plan. Covers the whole record,
        every update included; each row's `ids` say which IDs pulled it in, so the rows of one
        update are the rows whose `ids` include one of that update's `ids` / `platform_areas`.

        Returns:
            JSON with "status": ok | not_found | invalid | error and the rows.
        """
        try:
            patterns = _patterns()
            if cr_id:
                p = CR_DIR / f"{cr_id}.json"
                if not p.is_file():
                    return json.dumps({"status": "not_found", "error": f"{p} not found — run record_change_request first"})
                record = cr_format.read_cr(p)
                return json.dumps({"status": "ok", "cr": cr_id, "touched_ids": record.touched_ids,
                                   "platform_areas": record.platform_areas,
                                   "updates": record.updates,
                                   "affected_tasks": affected(record, patterns)}, indent=2)
            if not csv_path or not Path(csv_path).is_file():
                return json.dumps({"status": "not_found", "error": f"task file not found: {csv_path!r}"})
            tf = tasks.read_tasks(Path(csv_path))
            if tf.missing_required:
                return json.dumps({"status": "invalid", "error": f"missing columns: {tf.missing_required}"})
            proposal = propose_trace_ids(Path(csv_path), patterns)
            written = []
            if write:
                # Only the TRACE_IDS cells change (the column is added when the file has none);
                # headers, other columns, quoting and line ends stay exactly as they were.
                by_id = {p["task_id"]: format_id_list(p["proposed"]) for p in proposal}
                if "trace_ids" in tf.header_map:
                    for r in tf.rows:
                        tid = r.get("task_id", "")
                        if tid and by_id.get(tid, "") != r.get("trace_ids", ""):
                            tasks.set_cells(Path(csv_path), tid, {"trace_ids": by_id.get(tid, "")})
                else:
                    tasks.add_column(Path(csv_path), "TRACE_IDS", by_id)
                written.append(csv_path)
            return json.dumps({"status": "ok", "rows": proposal,
                               "rows_with_ids": sum(1 for p in proposal if p["proposed"]),
                               "files_written": written}, indent=2)
        except Exception as e:
            logger.exception("trace_tasks failed")
            return json.dumps({"status": "error", "error": f"Unexpected error: {e}"})
