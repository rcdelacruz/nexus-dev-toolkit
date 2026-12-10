"""The product's platform document — where and how it is built, deployed and run.

The architect writes `docs/arch-docs/ARCH-<PROJECT>-PLATFORM-v<N>.md` (sections and areas from the
architecture guide). DevOps implements it and never re-decides it. `load_platform` gives every
DevOps step the same reading of it: each area's choice, whether it is prescribed and by what, the
environments, the open questions, what the repository already holds that departs from it, and the
blockers — what only someone else can clear.
"""

import json
import logging
import re
from fnmatch import fnmatch
from pathlib import Path

from mcp.server.fastmcp import FastMCP

from tools.epav.arch_ingest import GUIDE_PATH, is_platform_doc, match_required, newest_versions, split_sections
from tools.epav.formats import guides

logger = logging.getLogger(__name__)

_SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "graphify-out", ".next", "dist", "build", "__pycache__",
              ".terraform", ".nexus", ".claude", ".opencode", ".codex"}

# Tools the repository's files reveal, by area. Each: name → (words that name it in a Choice, file patterns).
# Only areas where two tools exclude each other are checked; a tool nexus doesn't know is reported as not checkable.
_REPO_SIGNS: dict[str, dict[str, tuple[tuple[str, ...], tuple[str, ...]]]] = {
    "Source Control and CI": {
        "GitHub Actions": (("github actions",), (".github/workflows/*.yml", ".github/workflows/*.yaml")),
        "GitLab CI": (("gitlab ci", "gitlab-ci", "gitlab pipelines", "gitlab"), (".gitlab-ci.yml",)),
        "Jenkins": (("jenkins",), ("Jenkinsfile",)),
        "Azure Pipelines": (("azure pipelines", "azure devops"), ("azure-pipelines.yml", "azure-pipelines.yaml")),
        "Bitbucket Pipelines": (("bitbucket",), ("bitbucket-pipelines.yml",)),
        "CircleCI": (("circleci",), (".circleci/config.yml",)),
        "Google Cloud Build": (("cloud build",), ("cloudbuild.yaml", "cloudbuild.yml")),
        "AWS CodeBuild": (("codebuild", "codepipeline"), ("buildspec.yml", "buildspec.yaml")),
    },
    "Infrastructure as Code": {
        "Terraform / OpenTofu": (("terraform", "opentofu", "tofu"), ("**/*.tf",)),
        "Pulumi": (("pulumi",), ("**/Pulumi.yaml",)),
        "AWS CDK": (("cdk",), ("**/cdk.json",)),
        "Bicep": (("bicep",), ("**/*.bicep",)),
    },
    "Deployment Method": {
        "Argo CD": (("argo cd", "argocd", "argo-cd"), ("argoproj.io/",)),
        "Flux": (("flux",), ("fluxcd.io/",)),
    },
}
_CONTENT_SIGN = re.compile(r"/$")      # a pattern ending in "/" is looked for inside YAML files

# A Choice is open when it says so: at its start, after an environment label ("Production: TBD"), or after a dash
# or bracket anywhere in it ("… on AWS — Open — OQ-P1"); or when it cites an Open Question that isn't closed.
# "Open-source …" / "open source" is not an open marker.
_OPEN_WORD = (r"(?:\bopen(?![- ]?source\b)(?=\s*(?:$|[—–:;,.()]|-|questions?\b))|\btbd\b|\btbc\b|\bto be (?:decided|confirmed)\b"
              r"|\bundecided\b|\bnot (?:yet )?decided\b|\bpending\b)")
_LABEL = re.compile(r"^\s*[^:—–()]{1,40}:\s+")          # "Production: " / "Staging: " before a Choice
_START_OPEN = re.compile(rf"(?i)^\s*(?:{_OPEN_WORD}|\?)")
_INLINE_OPEN = re.compile(rf"(?i)(?:[—–(;,]|\s-)\s*{_OPEN_WORD}|\b(?:tbd|tbc|to be decided|undecided|not yet decided)\b")
_NOT_USED = re.compile(r"(?i)^\s*(not used|none needed|n/?a\b)")
# A field line: `- **Choice**: …`, `- **Rationale** (note): …`, `**Rationale (note)**: …`. Its value runs on over
# the following lines until a blank line, a new list item, a heading or a table row.
_FIELD = re.compile(r"(?i)^[\s>*+-]*\**\s*(choice|type|source|adr|rationale|constraints?)\s*\**\s*(?:\(([^)]*)\))?"
                    r"\s*\**\s*:\s*\**\s*(.*?)\s*$")
_NEW_BLOCK = re.compile(r"^\s*(?:[-*+]\s|\d+[.)]\s|#|\||>|```)")
_OQ_ID = re.compile(r"\bOQ-P?\d+\b", re.I)
_CLOSED_WORD = r"(?:closed|settled|resolved|answered|decided|done)"
_NOT_YET = re.compile(r"(?i)\b(?:to|will|be|until|once|when|not|yet|still|being)\s+(?:\w+\s+){0,2}$")


def _strip_label(choice: str) -> str:
    return _LABEL.sub("", choice, count=1)


def _cited_open_ids(choice: str, closed_ids: set[str] = frozenset()) -> list[str]:
    """OQ ids a Choice waits on — not one it names as closed ("settled in OQ-P2", "OQ-P2, closed 2026-11-01")
    and not one the Open Questions section marks closed."""
    out = []
    for m in _OQ_ID.finditer(choice):
        before, after = choice[:m.start()], choice[m.end():]
        if re.match(r"(?i)^\W{0,3}(?:closed|settled|resolved|answered)\b", after):
            continue
        said = re.search(rf"(?i)\b{_CLOSED_WORD}\s+(?:in|by|via|through|with|as)\s+(?:the\s+)?$", before)
        if said and not _NOT_YET.search(before[:said.start()]):
            continue
        if m.group(0).upper() not in closed_ids:
            out.append(m.group(0).upper())
    return out


def is_open(choice: str, closed_ids: set[str] = frozenset()) -> bool:
    """Whether a Choice leaves something open (see _OPEN_WORD)."""
    return bool(_START_OPEN.match(choice) or _START_OPEN.match(_strip_label(choice))
                or _INLINE_OPEN.search(choice) or _cited_open_ids(choice, closed_ids))


def _fields(block: str) -> dict[str, list[str]]:
    """Every field of an area block, each value whole even when it wraps onto the next lines."""
    fields: dict[str, list[str]] = {}
    cur: list[str] | None = None
    for line in block.splitlines():
        m = _FIELD.match(line)
        if m:
            name = {"constraints": "constraint"}.get(m.group(1).lower(), m.group(1).lower())
            note = (m.group(2) or "").strip()
            value = m.group(3)
            if name == "choice" and note:        # "- **Choice** (production): X" → "production: X"
                value = f"{note}: {value}"
            fields.setdefault(name, []).append(value)
            cur = fields[name]
        elif cur is not None and line.strip() and not _NEW_BLOCK.match(line):
            cur[-1] = f"{cur[-1]} {line.strip()}".strip()
        else:
            cur = None
    for name, values in fields.items():
        fields[name] = [v.strip("*_ ") for v in values if v.strip("*_ ")]
    for head, rows in _tables(block):            # a Choice given as a table: | Environment | Choice |
        keys = {h: h.strip("*_ ").lower() for h in head}
        if "choice" not in keys.values():
            continue
        label_col = head[0] if keys[head[0]] != "choice" else None
        for row in rows:
            for h, v in row.items():
                k = {"constraints": "constraint"}.get(keys.get(h, ""), keys.get(h, ""))
                v = v.strip("*_ ")
                if not v or k not in ("choice", "type", "source", "adr", "rationale", "constraint"):
                    continue
                if k == "choice" and label_col and row.get(label_col, "").strip("*_ "):
                    v = f"{row[label_col].strip('*_ ')}: {v}"
                fields.setdefault(k, [])
                if v not in fields[k]:
                    fields[k].append(v)
    return fields


def _type(t: str) -> str:
    return "Prescribed" if t.lower().startswith("prescrib") else "Decision" if t.lower().startswith("decision") else t


def find_platform_docs(root: Path) -> tuple[list[Path], list[Path]]:
    """(newest version of each platform doc under docs/arch-docs/, the older versions)."""
    base = root / "docs" / "arch-docs"
    if not base.is_dir():
        return [], []
    files = [f for f in sorted(base.rglob("*.md"))
             if is_platform_doc(f) and not (_SKIP_DIRS & set(f.relative_to(base).parts))]
    return newest_versions(files)


def _areas(section_text: str, wanted: list[str], closed_ids: set[str] = frozenset()) -> tuple[dict, list[str]]:
    """Each `### <area>` block → its fields. Returns (areas keyed by the guide's area name, extra headings)."""
    blocks = split_sections(section_text, level=3)
    out, extra = {}, []
    found, _missing = match_required(blocks, wanted)
    used = set(found.values())
    for name, key in found.items():
        fields = _fields(blocks[key])
        choices = fields.get("choice", [])
        open_ = [c for c in choices if is_open(c, closed_ids)]
        if not choices or len(open_) == len(choices):
            state = "undecided"
        elif all(_NOT_USED.match(_strip_label(c)) for c in choices):
            state = "not used"
        elif open_:
            state = "partly decided"       # e.g. staging decided, production an open question
        else:
            state = "decided"
        types = list(dict.fromkeys(_type(t) for t in fields.get("type", [])))
        out[name] = {
            "heading": key, "state": state, "choices": choices, "open_part": open_,
            "type": (types or [""])[0], "types": types,
            "source": (fields.get("source") or [""])[0], "adr": (fields.get("adr") or [""])[0],
            "rationale": (fields.get("rationale") or [""])[0], "constraints": fields.get("constraint", []),
            "open_questions": sorted({q for c in open_ for q in _cited_open_ids(c)}),
        }
    extra = [k for k in blocks if k not in used]
    return out, extra


def _tables(text: str) -> list[tuple[list[str], list[dict]]]:
    """Every Markdown table in `text` → (header, rows as dicts keyed by the header)."""
    runs: list[list[str]] = [[]]
    for ln in text.splitlines():
        if ln.strip().startswith("|"):
            runs[-1].append(ln.strip())
        elif runs[-1]:
            runs.append([])
    out = []
    cells = lambda r: [c.strip() for c in r.strip().strip("|").split("|")]
    for rows in runs:
        if len(rows) < 2:
            continue
        head = cells(rows[0])
        body = [cells(r) for r in rows[1:] if not re.fullmatch(r"[\s|:-]+", r)]
        out.append((head, [dict(zip(head, r + [""] * (len(head) - len(r)))) for r in body if any(r)]))
    return out


def _table(text: str) -> list[dict]:
    """The first Markdown table in `text` → rows as dicts keyed by the header."""
    tables = _tables(text)
    return tables[0][1] if tables else []


_ABBREV = {"dr", "mr", "mrs", "ms", "mx", "prof", "st", "jr", "sr", "vs", "etc", "inc", "ltd", "co", "corp", "no", "dept"}
_OQ_LABEL = r"(?:owners?|owned by|blocks|blocking|blocked|status|question|due|raised|asked)"


def _label_value(text: str, label: str) -> str:
    """The value after `<label>:` — up to a `;`, a `|`, a new line, the next label, or the end of its sentence
    (a full stop that doesn't end an abbreviation such as "Dr." or an initial)."""
    m = re.search(rf"(?i)(?<![\w-])(?:{label})\**\s*:\**\s*", text)
    if not m:
        return ""
    rest = text[m.end():]
    end = len(rest)
    for stop in (re.search(r"[;|\n]", rest), re.search(rf"(?i)\s\**{_OQ_LABEL}\**\s*:", rest)):
        if stop:
            end = min(end, stop.start())
    for dot in re.finditer(r"\.(?=\s|$)", rest[:end]):
        word = re.search(r"(\w+)$", rest[:dot.start()])
        if word and (word.group(1).lower() in _ABBREV or len(word.group(1)) == 1):
            continue
        end = dot.start()
        break
    value = rest[:end].strip(" *_-—–,")
    last = re.search(r"(\w+)\.$", value)
    return value[:-1] if last and last.group(1).lower() not in _ABBREV and len(last.group(1)) > 1 else value


_CLOSED_OQ = re.compile(rf"(?i)~~\s*\**\s*OQ|\bstatus\**\s*:\**\s*\**\s*{_CLOSED_WORD}\b"
                        rf"|^\W*OQ-P?\d+\W{{0,6}}{_CLOSED_WORD}\b|\b{_CLOSED_WORD}\s*(?:on\s*)?\d{{4}}-\d{{2}}-\d{{2}}")


def _open_questions(text: str) -> list[dict]:
    """`OQ-P<n>` entries — as a list, nested lists, headings with bullets or a table: id, the text, owner, blocks,
    and closed (struck through, a closed Status, "closed 2026-11-01", or under a Closed / Resolved heading)."""
    out: dict[str, dict] = {}

    def add(oid: str, body: str, owner: str = "", blocks: str = "", closed: bool = False) -> None:
        if oid in out:
            return
        out[oid] = {"id": oid, "text": re.sub(r"\s+", " ", body.replace("**", "")).strip(" -*|"),
                    "owner": owner or _label_value(body, r"owners?|owned by"),
                    "blocks": blocks or _label_value(body, r"blocks|blocking|blocked"),
                    "closed": closed or bool(_CLOSED_OQ.search(body))}

    for head, rows in _tables(text):
        col = lambda pat: next((h for h in head if re.search(pat, h, re.I)), None)
        owner_c, blocks_c, status_c = col(r"owner|who"), col(r"block"), col(r"status|state")
        for row in rows:
            oid = next((m.group(0).upper() for c in row.values() if (m := _OQ_ID.match(c.strip(" *_`~[")))), None)
            if not oid:
                continue
            body = " | ".join(f"{h}: {v}" if h in (owner_c, blocks_c, status_c) else v for h, v in row.items() if v)
            add(oid, body, row.get(owner_c, "").strip("*_ ") if owner_c else "",
                row.get(blocks_c, "").strip("*_ ") if blocks_c else "",
                bool(status_c and re.search(rf"(?i)\b{_CLOSED_WORD}\b", row.get(status_c, ""))) or "~~" in row.get(head[0], ""))

    entries: list[dict] = []        # {"id", "kind": heading|list|para, "indent", "lines", "closed"}
    closed_part = False
    prev_blank = True
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("|"):
            prev_blank = False
            continue
        if not s:
            prev_blank = True
            continue
        indent = len(line) - len(line.lstrip())
        heading = s.startswith("#")
        listed = bool(re.match(r"([-*+]|\d+[.)])\s", s))
        bare = re.sub(r"^(#+|[-*+]|\d+[.)])\s*", "", s).lstrip("*_~`[ ")
        m = _OQ_ID.match(bare) or ((heading or (listed and indent < 2) or (not listed and prev_blank))
                                   and _OQ_ID.search(s))
        if heading and not m:
            closed_part = bool(re.search(rf"(?i)\b{_CLOSED_WORD}\b", s))
            entries.append({"id": None, "kind": "heading"})
        elif m and not any(e["id"] == m.group(0).upper() for e in entries):
            entries.append({"id": m.group(0).upper(), "kind": "heading" if heading else "list" if listed else "para",
                            "indent": indent, "lines": [s], "closed": closed_part})
        elif entries and entries[-1]["id"]:
            e = entries[-1]
            ends = (e["kind"] == "list" and ((listed and indent <= e["indent"]) or (not listed and prev_blank and indent <= e["indent"]))) \
                or (e["kind"] == "para" and prev_blank)
            if ends:
                entries.append({"id": None, "kind": "other"})
            else:
                e["lines"].append(("\n" if listed else " ") + s)
        prev_blank = False
    for e in entries:
        if e["id"]:
            add(e["id"], "".join(e["lines"]), closed=e["closed"])
    return list(out.values())


def _repo_files(root: Path, limit: int = 20000) -> list[Path]:
    out = []
    for f in root.rglob("*"):
        rel = f.relative_to(root)
        if _SKIP_DIRS & set(rel.parts[:-1]) or not f.is_file():
            continue
        out.append(rel)
        if len(out) >= limit:
            break
    return out


def _found_in_repo(root: Path, files: list[Path], patterns: tuple[str, ...]) -> list[str]:
    hits = []
    for pat in patterns:
        if _CONTENT_SIGN.search(pat):            # a YAML apiVersion group, e.g. argoproj.io/
            for rel in files:
                if rel.suffix in (".yaml", ".yml") and len(hits) < 5:
                    try:
                        if pat in (root / rel).read_text(encoding="utf-8", errors="ignore")[:20000]:
                            hits.append(Path(rel).as_posix())
                    except OSError:
                        pass
        else:
            hits += [Path(rel).as_posix() for rel in files
                     if (fnmatch(rel.name, pat[3:]) if pat.startswith("**/") else fnmatch(rel.as_posix(), pat))]
    return sorted(set(hits))[:5]


def conformance(root: Path, areas: dict) -> tuple[list[dict], list[dict]]:
    """(departures: files whose tool the platform doc doesn't name, unchecked: areas nexus can't check)."""
    files = _repo_files(root)
    departures, unchecked = [], []
    for area, tools in _REPO_SIGNS.items():
        a = areas.get(area)
        if not a or a["state"] not in ("decided", "partly decided"):
            continue
        text = " ".join(c for c in a["choices"] if c not in a.get("open_part", [])).lower()
        named = {t for t, (words, _) in tools.items() if any(re.search(rf"\b{re.escape(w)}\b", text) for w in words)}
        none_here = bool(re.search(r"\b(none|not used|no \w+ in this repo)", text))
        if not named and not none_here:
            unchecked.append({"area": area, "choice": text,
                              "why": "nexus doesn't recognise this tool — check the files by hand"})
            continue
        for tool, (_, pats) in tools.items():
            if tool in named:
                continue
            hits = _found_in_repo(root, files, pats)
            if hits:
                departures.append({"area": area, "documented": "; ".join(a["choices"]), "found": tool, "files": hits})
    return departures, unchecked


# What P4 needs from each environment row, and the columns that can give it.
_ENV_NEEDS = (("where it runs", r"\brun|where|host|platform|cluster|infra"),
              ("how a change reaches it", r"deploy|promot|release|deliver|how"),
              ("who approves it", r"approv|gate|sign"))


def _environment_problems(head: list[str], rows: list[dict]) -> list[dict]:
    """P4: every environment says where it runs, how a change reaches it and who approves it."""
    problems = []
    cols = {what: [h for h in head[1:] if re.search(pat, h, re.I)] for what, pat in _ENV_NEEDS}
    for what, hs in cols.items():
        if not hs:
            problems.append({"rule": "P4", "text": f"Environments: the table has no column for {what}"})
    for row in rows:
        env = row.get(head[0], "").strip("*_ ") or "(unnamed row)"
        empty = [what for what, hs in cols.items() if hs and not any(row.get(h, "").strip("*_ ") for h in hs)]
        if empty:
            problems.append({"rule": "P4", "text": f"Environments: {env}: doesn't say {', '.join(empty)}"})
    return problems


def read_platform(root: Path) -> dict:
    """Everything load_platform returns, for a project rooted at `root`."""
    docs, older = find_platform_docs(root)
    guide = guides.load_guide(root / GUIDE_PATH, "architecture")
    required = guide.documents.get("platform") or list(guides.DEFAULT_PLATFORM_SECTIONS)
    wanted = guide.platform_areas or list(guides.DEFAULT_PLATFORM_AREAS)
    if not docs:
        return {
            "status": "not_found",
            "expected": "docs/arch-docs/ARCH-<PROJECT>-PLATFORM-v<N>.md",
            "blockers": [{"kind": "BLOCKED", "what": "The product has no platform document",
                          "why": "nothing says where or how it is built, deployed and run, so no DevOps step can follow it",
                          "clears_it": "architect (/architect writes it)"}],
        }
    if len(docs) > 1:
        return {"status": "ambiguous", "files": [Path(d.relative_to(root)).as_posix() for d in docs],
                "blockers": [{"kind": "BLOCKED", "what": "More than one platform document",
                              "why": "the steps can't tell which one decides", "clears_it": "architect"}]}
    doc = docs[0]
    text = doc.read_text(encoding="utf-8", errors="replace")
    sections = split_sections(text)
    found, missing = match_required(sections, required)
    env_key, oq_key, pipe_key = found.get("Environments"), found.get("Open Questions"), found.get("Pipeline")
    questions = _open_questions(sections.get(oq_key, "")) if oq_key else []
    closed_ids = {q["id"] for q in questions if q["closed"]}
    choices_key = found.get("Platform Choices")
    areas, extra = _areas(sections.get(choices_key, ""), wanted, closed_ids) if choices_key else ({}, [])
    missing_areas = [a for a in wanted if a not in areas]
    env_tables = _tables(sections.get(env_key, "")) if env_key else []
    environments = env_tables[0][1] if env_tables else []
    by_id = {q["id"]: q for q in questions}
    departures, unchecked = conformance(root, areas)

    problems = []          # for the architect: the doc breaks the guide's rules (P1–P5)
    problems += [{"rule": "P1", "text": f"section missing: {s}"} for s in missing]
    problems += [{"rule": "P2", "text": f"area missing: {a}"} for a in missing_areas]
    for name, a in areas.items():
        if a["state"] in ("undecided", "partly decided") and not a["open_questions"]:
            problems.append({"rule": "P2", "text": f"{name}: no Choice and no OQ-P<n> it waits on" if not a["choices"] else
                             f"{name}: open ({'; '.join(a['open_part'])}) without the OQ-P<n> it waits on"})
        for q in a["open_questions"]:
            if q not in by_id:
                problems.append({"rule": "P2", "text": f"{name}: waits on {q}, which Open Questions doesn't list"})
            elif by_id[q]["closed"]:
                problems.append({"rule": "P2", "text": f"{name}: waits on {q}, which Open Questions marks closed"})
        if len(a["types"]) > 1:
            problems.append({"rule": "P3", "text": f"{name}: {len(a['types'])} Types ({', '.join(a['types'])}) — "
                                                   "an area has one Type; nexus can't tell which Choice each one covers"})
        if "Prescribed" in a["types"] and not a["source"]:
            problems.append({"rule": "P3", "text": f"{name}: Prescribed without a Source"})
        if "Decision" in a["types"] and not (a["adr"] or a["rationale"]):
            problems.append({"rule": "P3", "text": f"{name}: Decision without an ADR or a Rationale"})
        if a["state"] == "decided" and not {"Prescribed", "Decision"} & set(a["types"]):
            problems.append({"rule": "P3", "text": f"{name}: Type is neither Prescribed nor Decision"})
    if env_key and not environments:
        problems.append({"rule": "P4", "text": "Environments has no table"})
    elif environments:
        problems += _environment_problems(env_tables[0][0], environments)
    for q in questions:
        if q["closed"]:
            continue
        if not q["owner"]:
            problems.append({"rule": "P5", "text": f"{q['id']}: no owner"})
        if not q["blocks"]:
            problems.append({"rule": "P5", "text": f"{q['id']}: doesn't say which areas or tasks it blocks"})

    blockers = []
    for name in missing_areas:
        blockers.append({"kind": "BLOCKED", "area": name, "what": f"{name} isn't in the platform document",
                         "why": "a task that needs it can't follow the document", "clears_it": "architect"})
    for name, a in areas.items():
        if a["state"] not in ("undecided", "partly decided"):
            continue
        qs = [by_id.get(q, {"id": q}) for q in a["open_questions"]]
        owner = ", ".join(q.get("owner", "") for q in qs if q.get("owner")) or "architect"
        part = a["open_part"]
        what = f"{name} is not decided" if a["state"] == "undecided" else f"{name} is only partly decided — open: {'; '.join(part)}"
        unnamed = [q["id"] for q in qs if q["id"] not in what.upper()]
        blockers.append({"kind": "BLOCKED", "area": name, "open_part": part,
                         "what": what + (f" ({', '.join(unnamed)})" if unnamed else ""),
                         "why": "a task that needs the open part would have to guess — only such a task is blocked",
                         "clears_it": owner})
    # An open question can also block a section that isn't an area (Environments, Pipeline): the
    # production row of Environments, say. Those are blocked as well, so a task that needs them stops.
    for q in questions:
        if q["closed"] or not q["blocks"]:
            continue
        for item in re.split(r"[,;]\s*", q["blocks"]):
            m = re.match(r"\s*(Environments|Pipeline)\b\s*(?:\(([^)]*)\))?", item, re.I)
            if not m or m.group(1).title() in areas:
                continue
            section, part = m.group(1).title(), (m.group(2) or "").strip()
            label = f"{section} ({part})" if part else section
            blockers.append({"kind": "BLOCKED", "area": section, "open_part": [part[:1].upper() + part[1:]] if part else [],
                             "what": f"{label} waits on {q['id']}",
                             "why": "a task that needs it would have to guess — only such a task is blocked",
                             "clears_it": q["owner"] or "architect"})
    for d in departures:
        blockers.append({"kind": "DEPARTURE", "area": d["area"],
                         "what": f"{d['found']} files in the repo ({', '.join(d['files'])}); the document says {d['documented']}",
                         "why": "the repository departs from the platform document",
                         "clears_it": "DevOps, in the task that touches it — or the architect, if the document is wrong"})

    return {
        "status": "partial" if missing or missing_areas else "ok",
        "file": Path(doc.relative_to(root)).as_posix(),
        "older_versions": [Path(o.relative_to(root)).as_posix() for o in older],
        "guide": {"source": guide.source, "problems": guide.problems},
        "sections_missing": missing,
        "areas": areas,
        "areas_missing": missing_areas,
        "extra_headings": extra,
        "environments": environments,
        "pipeline": sections.get(pipe_key, "")[:3000] if pipe_key else "",
        "open_questions": questions,
        "departures": departures,
        "unchecked": unchecked,
        "problems": problems,
        "blockers": blockers,
    }


def register_platform_tool(mcp: FastMCP) -> None:

    @mcp.tool()
    def load_platform(project_dir: str = ".") -> str:
        """
        Read the product's platform document — docs/arch-docs/ARCH-<PROJECT>-PLATFORM-v<N>.md, written by
        the architect — so DevOps builds exactly what it says.

        Args:
            project_dir: The project root (default: the current directory).

        Returns:
            JSON with "status": ok | partial (sections or areas missing) | not_found (no document; blockers
            say who writes it) | ambiguous (more than one platform document: "files" lists them, nothing else is
            read) | error; the file; older_versions;
            per area (Hosting, Source Control and CI, Container Registry, Deployment Method, Secrets, …):
            state (decided | partly decided — some Choices open, e.g. staging decided and production an Open
            Question | undecided | not used), choices, open_part (the Choices still open), type (Prescribed |
            Decision), types (every Type the area gives — more than one is a P3 problem), source, adr,
            rationale, constraints, open_questions (the OQ ids its open Choices wait on); environments (the
            table's rows); pipeline; open_questions (id, text, owner, blocks, closed);
            departures (files in the repo for a tool the document doesn't name — e.g. a GitHub Actions
            workflow when it says GitLab CI); unchecked (areas whose tool nexus can't check); problems
            (guide rules P1–P5 the document breaks, for the architect); blockers (what only someone else
            can clear: kind BLOCKED or DEPARTURE, area, what, why, clears_it).
        """
        try:
            root = Path(project_dir).resolve()
            if not root.is_dir():
                return json.dumps({"status": "not_found", "error": f"Not a folder: {project_dir}"})
            return json.dumps(read_platform(root), indent=2)
        except Exception as e:
            logger.exception("Unexpected error in load_platform")
            return json.dumps({"status": "error", "error": f"Unexpected error: {e}"})
