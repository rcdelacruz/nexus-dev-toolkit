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

_OPEN = re.compile(r"(?i)^\s*(open\b|tbd\b|to be decided|undecided|pending\b|\?)|\bOQ-P?\d+")
_NOT_USED = re.compile(r"(?i)^\s*(not used|none needed|n/?a\b)")
_FIELD = re.compile(r"(?im)^[\s>*-]*\**\s*(choice|type|source|adr|rationale|constraints?)\s*\**\s*:\s*\**\s*(.+?)\s*$")
_OQ_ID = re.compile(r"\bOQ-P?\d+\b", re.I)


def find_platform_docs(root: Path) -> tuple[list[Path], list[Path]]:
    """(newest version of each platform doc under docs/arch-docs/, the older versions)."""
    base = root / "docs" / "arch-docs"
    if not base.is_dir():
        return [], []
    files = [f for f in sorted(base.rglob("*.md"))
             if is_platform_doc(f) and not (_SKIP_DIRS & set(f.relative_to(base).parts))]
    return newest_versions(files)


def _areas(section_text: str, wanted: list[str]) -> tuple[dict, list[str]]:
    """Each `### <area>` block → its fields. Returns (areas keyed by the guide's area name, extra headings)."""
    blocks = split_sections(section_text, level=3)
    out, extra = {}, []
    found, _missing = match_required(blocks, wanted)
    used = set(found.values())
    for name, key in found.items():
        fields: dict[str, list[str]] = {}
        for m in _FIELD.finditer(blocks[key]):
            name_ = {"constraints": "constraint"}.get(m.group(1).lower(), m.group(1).lower())
            fields.setdefault(name_, []).append(m.group(2).strip("*_ "))
        choices = fields.get("choice", [])
        open_ = [c for c in choices if _OPEN.search(c)]
        if not choices or len(open_) == len(choices):
            state = "undecided"
        elif all(_NOT_USED.match(c) for c in choices):
            state = "not used"
        elif open_:
            state = "partly decided"       # e.g. staging decided, production an open question
        else:
            state = "decided"
        typ = (fields.get("type") or [""])[0]
        out[name] = {
            "heading": key, "state": state, "choices": choices,
            "type": "Prescribed" if typ.lower().startswith("prescrib") else "Decision" if typ.lower().startswith("decision") else typ,
            "source": (fields.get("source") or [""])[0], "adr": (fields.get("adr") or [""])[0],
            "rationale": (fields.get("rationale") or [""])[0], "constraints": fields.get("constraint", []),
            "open_questions": sorted({q.upper() for c in choices for q in _OQ_ID.findall(c)}),
        }
    extra = [k for k in blocks if k not in used]
    return out, extra


def _table(text: str) -> list[dict]:
    """The first Markdown table in `text` → rows as dicts keyed by the header."""
    rows = [ln.strip() for ln in text.splitlines() if ln.strip().startswith("|")]
    if len(rows) < 2:
        return []
    cells = lambda r: [c.strip() for c in r.strip("|").split("|")]
    head = cells(rows[0])
    body = [cells(r) for r in rows[1:] if not re.fullmatch(r"[\s|:-]+", r)]
    return [dict(zip(head, r)) for r in body if any(r)]


def _items(text: str) -> list[str]:
    """List items, table rows or headed blocks, with their continuation lines joined."""
    items: list[list[str]] = []
    for line in text.splitlines():
        s = line.strip()
        if not s:
            continue
        if re.match(r"([-*|#]|\d+\.)", s) or not items:
            items.append([s])
        else:
            items[-1].append(s)
    return [" ".join(i) for i in items]


def _open_questions(text: str) -> list[dict]:
    """`OQ-P<n>` entries: id, the text, owner and blocks when stated."""
    out = []
    for item in _items(text):
        m = _OQ_ID.search(item)
        if not m or item.startswith("## ") or any(q["id"] == m.group(0).upper() for q in out):
            continue
        owner = re.search(r"(?i)\bowner\**\s*:\**\s*(.+?)(?=;|\||\.\s|\.$|$)", item)
        blocks = re.search(r"(?i)\bblocks\**\s*:\**\s*(.+?)(?=;|\||\.\s|\.$|$)", item)
        out.append({"id": m.group(0).upper(), "text": item.replace("**", "").strip(" -*|"),
                    "owner": owner.group(1).strip() if owner else "",
                    "blocks": blocks.group(1).strip() if blocks else ""})
    return out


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
                            hits.append(str(rel))
                    except OSError:
                        pass
        else:
            hits += [str(rel) for rel in files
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
        text = " ".join(c for c in a["choices"] if not _OPEN.search(c)).lower()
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
        return {"status": "ambiguous", "files": [str(d.relative_to(root)) for d in docs],
                "blockers": [{"kind": "BLOCKED", "what": "More than one platform document",
                              "why": "the steps can't tell which one decides", "clears_it": "architect"}]}
    doc = docs[0]
    text = doc.read_text(encoding="utf-8", errors="replace")
    sections = split_sections(text)
    found, missing = match_required(sections, required)
    choices_key = found.get("Platform Choices")
    areas, extra = _areas(sections.get(choices_key, ""), wanted) if choices_key else ({}, [])
    missing_areas = [a for a in wanted if a not in areas]
    env_key, oq_key, pipe_key = found.get("Environments"), found.get("Open Questions"), found.get("Pipeline")
    environments = _table(sections.get(env_key, "")) if env_key else []
    questions = _open_questions(sections.get(oq_key, "")) if oq_key else []
    departures, unchecked = conformance(root, areas)

    problems = []          # for the architect: the doc breaks the guide's rules (P1–P5)
    problems += [{"rule": "P1", "text": f"section missing: {s}"} for s in missing]
    problems += [{"rule": "P2", "text": f"area missing: {a}"} for a in missing_areas]
    for name, a in areas.items():
        if a["state"] in ("undecided", "partly decided") and not a["open_questions"]:
            problems.append({"rule": "P2", "text": f"{name}: no Choice and no OQ-P<n> it waits on"})
        if a["type"] == "Prescribed" and not a["source"]:
            problems.append({"rule": "P3", "text": f"{name}: Prescribed without a Source"})
        if a["type"] == "Decision" and not (a["adr"] or a["rationale"]):
            problems.append({"rule": "P3", "text": f"{name}: Decision without an ADR or a Rationale"})
        if a["state"] == "decided" and a["type"] not in ("Prescribed", "Decision"):
            problems.append({"rule": "P3", "text": f"{name}: Type is neither Prescribed nor Decision"})
    if env_key and not environments:
        problems.append({"rule": "P4", "text": "Environments has no table"})
    problems += [{"rule": "P5", "text": f"{q['id']}: no owner"} for q in questions if not q["owner"]]

    by_id = {q["id"]: q for q in questions}
    blockers = []
    for name in missing_areas:
        blockers.append({"kind": "BLOCKED", "area": name, "what": f"{name} isn't in the platform document",
                         "why": "a task that needs it can't follow the document", "clears_it": "architect"})
    for name, a in areas.items():
        if a["state"] not in ("undecided", "partly decided"):
            continue
        qs = [by_id.get(q, {"id": q}) for q in a["open_questions"]]
        owner = ", ".join(q.get("owner", "") for q in qs if q.get("owner")) or "architect"
        part = [c for c in a["choices"] if _OPEN.search(c)]
        blockers.append({"kind": "BLOCKED", "area": name, "open_part": part,
                         "what": (f"{name} is not decided" if a["state"] == "undecided" else
                                  f"{name} is only partly decided — open: {'; '.join(part)}")
                                 + (f" ({', '.join(q['id'] for q in qs)})" if qs else ""),
                         "why": "a task that needs the open part would have to guess — only such a task is blocked",
                         "clears_it": owner})
    for d in departures:
        blockers.append({"kind": "DEPARTURE", "area": d["area"],
                         "what": f"{d['found']} files in the repo ({', '.join(d['files'])}); the document says {d['documented']}",
                         "why": "the repository departs from the platform document",
                         "clears_it": "DevOps, in the task that touches it — or the architect, if the document is wrong"})

    return {
        "status": "partial" if missing or missing_areas else "ok",
        "file": str(doc.relative_to(root)),
        "older_versions": [str(o.relative_to(root)) for o in older],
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
            JSON with "status": ok | partial (sections or areas missing) | not_found | ambiguous; the file;
            per area (Hosting, Source Control and CI, Container Registry, Deployment Method, Secrets, …):
            state (decided | undecided | not used), choices, type (Prescribed | Decision), source, adr,
            open_questions; environments (the table's rows); pipeline; open_questions (id, owner, blocks);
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
