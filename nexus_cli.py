import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import typer
from rich.console import Console
from rich.markup import escape
from rich.table import Table

from tools import channel
from tools.epav import graph_backend

app = typer.Typer(name="nexus", no_args_is_help=False, help="nexus-dev-toolkit — Day 0 scaffold + Day 1 EPAV workflow for Claude Code, OpenCode and Codex")
skill_app = typer.Typer(name="skill", no_args_is_help=True, help="Manage skills in .claude/commands/")
rule_app = typer.Typer(name="rule", no_args_is_help=True, help="Manage rules in knowledge/rules/")
agent_app = typer.Typer(name="agent", no_args_is_help=True, help="Manage subagents in .claude/agents/")
app.add_typer(skill_app, name="skill")
app.add_typer(rule_app, name="rule")
app.add_typer(agent_app, name="agent")

console = Console()

_VERSION = "4.0.0a1"


def _fetch_latest_pypi_version() -> str | None:
    """Fetch the latest published version from PyPI. None on any failure — offline, timeout,
    bad response — never raises."""
    try:
        with urllib.request.urlopen(
            "https://pypi.org/pypi/nexus-dev-toolkit/json", timeout=3
        ) as resp:
            return json.loads(resp.read())["info"]["version"]
    except Exception:
        return None


def _fetch_releases() -> list[str] | None:
    """Every published version (pre-releases included). None on any failure — never raises."""
    return channel.fetch_releases()


def _is_outdated(installed: str, latest: str) -> bool:
    """Pre-release aware (4.0.0a1 < 4.0.0b1 < 4.0.0). False for malformed versions — don't false-alarm."""
    return channel.is_newer(latest, installed)


_LOGO = """\
[cyan]███╗   ██╗███████╗██╗  ██╗██╗   ██╗███████╗[/cyan]
[cyan]████╗  ██║██╔════╝╚██╗██╔╝██║   ██║██╔════╝[/cyan]
[cyan]██╔██╗ ██║█████╗   ╚███╔╝ ██║   ██║███████╗[/cyan]
[cyan]██║╚██╗██║██╔══╝   ██╔██╗ ██║   ██║╚════██║[/cyan]
[cyan]██║ ╚████║███████╗██╔╝ ██╗╚██████╔╝███████║[/cyan]
[cyan]╚═╝  ╚═══╝╚══════╝╚═╝  ╚═╝ ╚═════╝ ╚══════╝[/cyan]
[dim white]dev toolkit[/dim white]  [dim cyan]v{version}[/dim cyan]"""


def _print_logo() -> None:
    from rich.padding import Padding
    console.print()
    console.print(Padding(_LOGO.format(version=_VERSION), (0, 2)))
    console.print()


def _version_callback(value: bool) -> None:
    if value:
        console.print(f"nexus-dev-toolkit v{_VERSION}")
        raise typer.Exit()


@app.callback(invoke_without_command=True)
def _callback(
    ctx: typer.Context,
    version: bool = typer.Option(None, "--version", "-V", callback=_version_callback, is_eager=True, help="Show version and exit."),
) -> None:
    if ctx.invoked_subcommand is None:
        _print_logo()
        console.print(ctx.get_help())

# ── Built-in skills shipped with the package ──────────────────────────────────

_SKILLS_SRC = Path(__file__).parent / "tools" / "epav" / "skills"

_BUILTIN_SKILLS = [
    "scaffold.md",
    "evaluate.md",
    "plan.md",
    "apply.md",
    "validate.md",
    "epav.md",
    "code-review.md",
    "database-review.md",
    "deployment-review.md",
    "performance-review.md",
    "monitoring-review.md",
    "commit.md",
    "create-pr.md",
    "pr-review.md",
    "dev-tasks-planner.md",
    "requirements.md",
    "architect.md",
    "design.md",
    "change-request.md",
    "brd.md",
    "prd.md",
]

_AGENTS_SRC = Path(__file__).parent / "tools" / "agents"

_BUILTIN_AGENTS = [
    "deployment-reviewer.md",
    "code-reviewer.md",
    "performance-reviewer.md",
    "monitoring-reviewer.md",
    "database-reviewer.md",
    "pr-verifier.md",
]

# ── Roles ─────────────────────────────────────────────────────────────────────
# `nexus init --role …` installs only what that role uses. Developers get everything (as in
# 3.x, plus the role commands). Architects and designers never open code: no reviewer agents,
# no graphify hooks — only their commands, the MCP server and the guides.
_ROLES = ("developer", "product", "architect", "designer", "devops", "data")
# Roles that work in code: every command, the reviewer agents and the knowledge graph. devops and data
# (data engineers and data analysts) run the same EPAV loop on infrastructure, pipelines, SQL and notebooks;
# `nexus init` also writes their repo's own checks into AGENTS.md (tools/epav/repo_checks.py).
_CODE_ROLES = ("developer", "devops", "data")
_ROLE_SKILLS = {
    "product": ["brd.md", "prd.md", "requirements.md", "change-request.md", "commit.md", "create-pr.md"],
    "architect": ["architect.md", "change-request.md", "commit.md", "create-pr.md"],
    "designer": ["design.md", "change-request.md", "commit.md", "create-pr.md"],
}   # no command commits by itself: every role commits with /commit and opens the PR with /create-pr


def _role_skills(role: str) -> list[str]:
    return list(_BUILTIN_SKILLS) if role not in _ROLE_SKILLS else [s for s in _BUILTIN_SKILLS if s in _ROLE_SKILLS[role]]


def _role_agents(role: str) -> list[str]:
    return list(_BUILTIN_AGENTS) if role not in _ROLE_SKILLS else []


_TEMPLATES_SRC = Path(__file__).parent / "tools" / "templates"
_GUIDES = {
    "docs/requirements/REQUIREMENTS-GUIDE.md": "REQUIREMENTS-GUIDE.md",
    "docs/arch-docs/ARCHITECTURE-GUIDE.md": "ARCHITECTURE-GUIDE.md",
    "docs/designs/DESIGN-GUIDE.md": "DESIGN-GUIDE.md",
    "docs/requirements/templates/BRD-TEMPLATE.md": "BRD-TEMPLATE.md",
    "docs/requirements/templates/PRD-TEMPLATE.md": "PRD-TEMPLATE.md",
    # Not .github/CODEOWNERS: placeholder team names would be live on the next push. The team
    # fills in real names, then renames it (the guide pages say how).
    ".github/CODEOWNERS.nexus-template": "CODEOWNERS",
}


def _missing_guides(project_dir: Path) -> list[str]:
    """Project files nexus init writes that this project doesn't have (guides, BRD/PRD templates,
    the CODEOWNERS template)."""
    out = []
    for rel, name in _GUIDES.items():
        if rel.endswith("nexus-template") and (project_dir / ".github" / "CODEOWNERS").exists():
            continue
        if (_TEMPLATES_SRC / name).is_file() and not (project_dir / rel).exists():
            out.append(rel)
    return out


def _write_guides(project_dir: Path) -> list[str]:
    """Copy the guide templates into docs/ (and the CODEOWNERS template) — only where missing.
    They belong to the team from then on: never overwritten, never in the manifest."""
    created = []
    for rel in _missing_guides(project_dir):
        dst, src = project_dir / rel, _TEMPLATES_SRC / _GUIDES[rel]
        if True:
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_text(src.read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
            created.append(rel)
    return created


# ── .gitignore / .graphifyignore ──────────────────────────────────────────────

# Per-role tool folder for each tool (everyone's commands differ by role, so they stay out of git).
_TOOL_DIRS = {"claude": [".claude/"], "opencode": [".opencode/"], "codex": [".codex/", ".agents/"]}


def _pattern_key(line: str) -> str:
    return line.strip().strip("/")


def _merge_ignore(path: Path, lines: list[str], template: str = "") -> list[str]:
    """Append the patterns in `lines` that `path` doesn't have yet; never remove or reorder a line.
    A missing file is created from `template` (when given) or from the lines. Returns the
    patterns added."""
    if not path.exists():
        path.write_text(template or "".join(f"{l}\n" for l in lines), encoding="utf-8", newline="\n")
        return [l for l in lines if l.strip() and not l.startswith("#")]
    text = path.read_text(encoding="utf-8")
    have = {_pattern_key(l) for l in text.splitlines() if l.strip() and not l.lstrip().startswith("#")}
    missing = [l for l in lines if l.strip() and not l.startswith("#") and _pattern_key(l) not in have]
    if missing:
        sep = "" if not text or text.endswith("\n") else "\n"
        path.write_text(text + sep + "\n# added by nexus\n" + "".join(f"{l}\n" for l in missing), encoding="utf-8", newline="\n")
    return missing


def _tracked_in_git(root: Path, folder: str) -> bool:
    try:   # Popen, not run: a read-only probe that the update tests' stubbed subprocess.run doesn't record
        with subprocess.Popen(["git", "-C", str(root), "ls-files", "--", folder.rstrip("/")],
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace") as p:
            out, _ = p.communicate(timeout=30)
    except (OSError, subprocess.SubprocessError):
        return False
    return p.returncode == 0 and bool(out.strip())   # not a git repository → returncode 128


def _write_ignores(root: Path, tool_dirs: list[str], graph: bool, notes: list[str] | None = None) -> list[str]:
    """.gitignore gets the per-role tool folders and graphify-out/; .graphifyignore (graph users only)
    keeps nexus's bookkeeping, vendored/minified files and lock files out of the knowledge graph.
    Both files belong to the team: nexus only appends what's missing. Returns lines for the report.
    A tool folder the repository already commits (a 3.x team that shared .claude/) stays in git:
    ignoring it would leave the old files tracked and every new one out — `notes` says how to move."""
    out = []
    committed = [d for d in tool_dirs if _tracked_in_git(root, d)]
    for d in committed:
        if notes is not None:
            notes.append(f"{d} is committed in this repository, so nexus didn't add it to .gitignore. To keep it "
                         f"out of git like v4 does (each person's commands depend on their role): git rm -r --cached "
                         f"{d}, add {d} to .gitignore, commit; everyone runs nexus sync after pulling it (commands "
                         f"of your own in {d} leave git too)")
    added = _merge_ignore(root / ".gitignore", [*(d for d in tool_dirs if d not in committed), "graphify-out/"])
    if added:
        out.append(f".gitignore (+ {', '.join(added)})")
    if graph:
        template = (_TEMPLATES_SRC / "graphifyignore").read_text(encoding="utf-8")
        existed = (root / ".graphifyignore").exists()
        added = _merge_ignore(root / ".graphifyignore", template.splitlines(), template)
        if added:
            out.append(".graphifyignore" if not existed else f".graphifyignore (+ {', '.join(added)})")
    return out


# ── commit messages: commitizen from the first commit ─────────────────────────

# Git hooks don't travel with `git clone`, so every clone installs its own — which is why init
# (run by every role, in every clone) does it, not /scaffold (run once, on the tech lead's machine).
_PRE_COMMIT_CONFIG = ".pre-commit-config.yaml"


def _install_commit_hook(root: Path) -> str | None:
    """`pre-commit install` for both hook types through uvx (uv is already required): commit-msg
    runs commitizen, pre-commit runs whatever /scaffold adds later (formatter, linter) — in every
    clone, not only the tech lead's. The hooks are then made to survive `uv cache clean` (see
    _harden_hooks). None on success, else a short reason. Tests replace this."""
    uvx = shutil.which("uvx")
    if not uvx:
        return "uvx not found — install uv, then run nexus sync"
    try:
        r = subprocess.run([uvx, "pre-commit", "install", "--hook-type", "pre-commit", "--hook-type", "commit-msg"],
                           cwd=root, capture_output=True, text=True, timeout=300, encoding="utf-8", errors="replace")
    except (OSError, subprocess.TimeoutExpired) as e:
        return type(e).__name__
    if r.returncode != 0:
        lines = (r.stderr or r.stdout or "").strip().splitlines()
        return lines[-1][:160] if lines else f"exit {r.returncode}"
    _harden_hooks(root)
    return None


# `pre-commit install` run through uvx writes INSTALL_PYTHON=<uv cache>/archive-v0/…/bin/python into the hook;
# `uv cache clean` deletes that Python and every commit then fails with "`pre-commit` not found" unless pre-commit
# is on PATH (measured 2026-12-04). The hook keeps that fast path and gains a uvx fallback before its error branch.
_HOOK_MARK = "# nexus: the Python above is gone (e.g. after `uv cache clean`) — run pre-commit through uvx"
_HOOK_ANCHOR = 'elif command -v pre-commit > /dev/null; then\n    exec pre-commit "${ARGS[@]}"\n'


def _hook_paths(root: Path) -> list[Path] | None:
    out = []
    for name in ("pre-commit", "commit-msg"):
        try:
            rel = subprocess.run(["git", "rev-parse", "--git-path", f"hooks/{name}"], cwd=root,
                                 capture_output=True, text=True, timeout=10, encoding="utf-8", errors="replace").stdout.strip()
        except (OSError, subprocess.TimeoutExpired):
            return None
        if not rel:
            return None
        out.append(root / rel)
    return out


def _harden_hooks(root: Path) -> list[str]:
    """Add the uvx fallback to pre-commit's hooks in this clone (once). Returns the hooks changed."""
    import shlex
    uvx = Path(shutil.which("uvx")).as_posix() if shutil.which("uvx") else ""   # the hook runs in sh, also on Windows
    changed = []
    for hook in _hook_paths(root) or []:
        try:
            text = hook.read_text(encoding="utf-8")
        except OSError:
            continue
        if _HOOK_MARK in text or _HOOK_ANCHOR not in text:
            continue
        fallback = f'{_HOOK_MARK}\nelif command -v uvx > /dev/null; then\n    exec uvx pre-commit "${{ARGS[@]}}"\n'
        if uvx:   # a commit from an app whose PATH lacks ~/.local/bin still finds it
            fallback += f'elif [ -x {shlex.quote(uvx)} ]; then\n    exec {shlex.quote(uvx)} pre-commit "${{ARGS[@]}}"\n'
        hook.write_text(text.replace(_HOOK_ANCHOR, _HOOK_ANCHOR + fallback), encoding="utf-8", newline="\n")
        changed.append(hook.name)
    return changed


def _git_sh() -> str | None:
    """Git for Windows' own sh.exe, which git runs hooks with (a bash.exe on PATH may be WSL's)."""
    try:
        ex = subprocess.run(["git", "--exec-path"], capture_output=True, text=True, timeout=10,
                            encoding="utf-8", errors="replace").stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return None
    for parent in Path(ex).parents if ex else []:
        for cand in (parent / "bin" / "sh.exe", parent / "usr" / "bin" / "sh.exe"):
            if cand.is_file():
                return str(cand)
    return None


def _hook_cmd(hook: Path) -> list[str]:
    """How git runs a hook: directly, or on Windows through Git's sh (a hook is a shell script)."""
    if os.name == "nt":
        sh = _git_sh()
        if sh:
            return [sh, Path(hook).as_posix()]
    return [str(hook)]


def _runs(cmd: list[str], timeout: int = 120) -> bool:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, encoding="utf-8", errors="replace").returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def _commit_hook_state(root: Path, run_hook: bool = False) -> tuple[str, str]:
    """("ok" | "missing" | "broken", detail). "ok" only after running the launcher the hook itself would use,
    in the hook's order: its INSTALL_PYTHON, then pre-commit on PATH, then (hooks nexus hardened) uvx. With
    run_hook (nexus doctor), the commit-msg hook itself then checks a sample message, as git would."""
    state, detail = _hook_launcher_state(root)
    if state != "ok" or not run_hook:
        return state, detail
    import tempfile
    hook = (_hook_paths(root) or [None, None])[1]
    with tempfile.TemporaryDirectory() as tmp:
        msg = Path(tmp) / "COMMIT_EDITMSG"
        msg.write_text("chore: nexus doctor check\n", encoding="utf-8", newline="\n")
        try:
            r = subprocess.run(_hook_cmd(hook) + [str(msg)], cwd=root, capture_output=True, text=True, timeout=300, encoding="utf-8", errors="replace")
        except (OSError, subprocess.TimeoutExpired) as e:
            return "broken", f"the commit-msg hook didn't finish ({type(e).__name__})"
    if r.returncode != 0:
        lines = [l.strip() for l in (r.stdout + r.stderr).splitlines() if l.strip()]
        why = next((l for l in lines if l.startswith("ERROR:")),                        # pip's own reason, if any
                   next((l for l in lines if "error" in l.lower()), lines[-1] if lines else f"exit {r.returncode}"))
        return "broken", f"the commit-msg hook rejects a valid message: {why[:200]}"
    return "ok", detail


def _hook_launcher_state(root: Path) -> tuple[str, str]:
    import shlex
    hooks = _hook_paths(root)
    if not hooks:
        return "missing", ""
    texts = []
    for hook in hooks:
        text = hook.read_text(encoding="utf-8", errors="ignore") if hook.is_file() else ""
        if "pre-commit" not in text:
            return "missing", ""
        texts.append(text)
    pythons = {m.strip().strip("'\"") for t in texts for m in re.findall(r"^INSTALL_PYTHON=(.*)$", t, re.M)}
    gone = sorted(py for py in pythons if not os.access(py, os.X_OK))
    if pythons and not gone and all(_runs([py, "-m", "pre_commit", "--version"], 30) for py in pythons):
        return "ok", ""
    pc = shutil.which("pre-commit")
    if pc and _runs([pc, "--version"], 30):
        return "ok", f"through {pc}"
    if all(_HOOK_MARK in t for t in texts):
        recorded = re.findall(r"^elif \[ -x (.+) \]; then$", texts[1], re.M)
        candidates = [shutil.which("uvx") or ""] + [shlex.split(r)[0] for r in recorded]
        uvx = next((u for u in candidates if u and os.access(u, os.X_OK)), "")
        if uvx and _runs([uvx, "pre-commit", "--version"]):
            return "ok", "through uvx"
        return "broken", "its Python is gone and uvx can't run pre-commit" if gone else "uvx can't run pre-commit"
    if gone:
        return "broken", f"the hook's Python is gone ({gone[0]}, a uv cache folder) and pre-commit is not on PATH"
    return "broken", "the hook can't run pre-commit"


def _commit_hook_installed(root: Path) -> bool:
    """Both hooks (pre-commit and commit-msg) are pre-commit's in this clone and can run it."""
    return _commit_hook_state(root)[0] == "ok"


def _setup_commit_check(root: Path, create: bool = True) -> tuple[list[str], list[str]]:
    """Write .pre-commit-config.yaml with the commitizen commit-msg check (only if the file is
    missing — an existing one is the team's and is never edited) and install the hook in this
    clone — or repair one that can no longer run (its uv-cache Python deleted). Returns (what was
    set up, notes on what wasn't)."""
    out = []
    cfg = root / _PRE_COMMIT_CONFIG
    if not cfg.exists() and not create:
        return [], []                      # sync without --add-missing: reported with the other missing project files
    if not cfg.exists():
        cfg.write_text((_TEMPLATES_SRC / "pre-commit-config.yaml").read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
        out.append(f"{_PRE_COMMIT_CONFIG} (commit messages checked by commitizen)")
    elif "commitizen" not in cfg.read_text(encoding="utf-8", errors="ignore"):
        return [], [f"{_PRE_COMMIT_CONFIG} has no commitizen check — left as it is; add it to check commit messages"]
    if not (root / ".git").exists():
        return out, ["commit-msg check not installed: not a git repository yet — git init, then nexus sync"]
    state, detail = _commit_hook_state(root)
    if state == "ok":
        if _harden_hooks(root):            # an older install: give it the uvx fallback now
            out.append("commit-msg check: falls back to uvx when its cached Python is deleted")
        return out, []
    err = _install_commit_hook(root)
    if err:
        return out, [f"commit-msg check not installed: {err}"]
    if state == "broken":
        return out + [f"commit-msg check repaired ({detail}) — reinstalled, with a uvx fallback"], []
    return out + ["commit-msg check installed (commitizen)"], []


def _print_notes(notes: list[str]) -> None:
    for n in notes:
        console.print(f"  [yellow]![/yellow]  {escape(n)}")


# ── .claude/settings.json ────────────────────────────────────────────────────

_CLAUDE_SETTINGS = {
    "hooks": {
        "PostToolUse": [
            {
                "matcher": ".*",
                "hooks": [
                    {
                        "type": "command",
                        "command": "graphify update . --force 2>/dev/null || true"
                    }
                ]
            }
        ]
    }
}

# ── knowledge/ scaffold ───────────────────────────────────────────────────────

_KNOWLEDGE_DIRS = [
    "knowledge/rules",
    "knowledge/patterns",
    "knowledge/prompts/dev",
    "knowledge/retros",
]

# ── docs/ scaffold ────────────────────────────────────────────────────────────
# Where the workflow expects reference docs: arch_ingest reads docs/arch-docs/,
# load_task and /evaluate read docs/dev-tasks/, /scaffold uses docs/designs/. docs/requirements/
# (BRD, PRD) is deliberately separate from arch-docs/ — ingest_architecture_doc scans that whole
# folder, so requirements docs there would be parsed as architecture.

_DOCS_DIRS = [
    "docs/arch-docs",
    "docs/dev-tasks",
    "docs/designs",
    "docs/requirements",
]

# ── MCP config ────────────────────────────────────────────────────────────────

# The MCP server must run the same channel as the CLI that wrote the config: plain
# `uvx --from nexus-dev-toolkit` resolves the newest STABLE release even when the user is on a
# 4.0.0 pre-release (measured), so the pre channel writes `nexus-dev-toolkit>=4.0.0a0`.
def _mcp_args() -> list[str]:
    # NEXUS_MCP_FROM points MCP configs at a local checkout or wheel — for testing an unreleased
    # nexus (e.g. the v4 branch) before it is on PyPI. `nexus sync` never rewrites such entries.
    source = os.environ.get("NEXUS_MCP_FROM", "").strip()
    if source:
        return ["--refresh", "--from", str(Path(source).expanduser().resolve()), "nexus-mcp"]
    local = _local_build()
    if local:
        return ["--refresh", "--from", local, "nexus-mcp"]
    return ["--refresh", "--from", channel.mcp_from(_VERSION), "nexus-mcp"]


def _direct_url() -> dict:
    """The installed distribution's direct_url.json (PEP 610) — {} for PyPI installs."""
    try:
        import importlib
        from importlib.metadata import distribution
        importlib.invalidate_caches()
        raw = distribution("nexus-dev-toolkit").read_text("direct_url.json")
        return json.loads(raw) if raw else {}
    except Exception:
        return {}


def _git_install() -> dict | None:
    """{url, commit, ref} when this nexus was installed from git (`…@v4-preview` → ref
    "v4-preview"), else None."""
    info = _direct_url()
    vcs = info.get("vcs_info") or {}
    if vcs.get("vcs") == "git" and vcs.get("commit_id") and info.get("url"):
        return {"url": info["url"], "commit": vcs["commit_id"], "ref": vcs.get("requested_revision", "")}
    return None


def _local_build() -> str:
    """Where this nexus came from when it isn't PyPI: a git install (`uv tool install
    'git+https://…/nexus-dev-toolkit@v4-preview'`) → `git+…@<commit>`, the same on every machine; a
    local wheel (`uv tool install ./dist/…whl`) or an editable checkout (`pip install -e .`) → its
    path. MCP configs then run that same build — for a checkout, its version may not be on PyPI
    (measured: `nexus-dev-toolkit>=4.0.0a0` had no solution while PyPI's newest was 3.2.1).
    "" for PyPI installs."""
    info = _direct_url()
    url = info.get("url", "")
    git = _git_install()
    if git:
        # installed from git (e.g. a preview branch teammates install before a release): every
        # machine gets the same `git+…@<commit>` in the shared .mcp.json — no local paths
        return f"git+{git['url']}@{git['commit']}"
    if not url.startswith("file://"):
        return ""
    from urllib.parse import urlparse
    from urllib.request import url2pathname
    path = Path(url2pathname(urlparse(url).path))   # file:///C:/x → C:\x on Windows
    return str(path) if path.exists() else ""


def _mcp_source_problem(args: list, releases: list[str] | None = None) -> str:
    """Why the MCP server in this config can't start, or "": a local `--from` path that doesn't exist, or a
    `nexus-dev-toolkit>=X` no PyPI release satisfies (no answer from PyPI → not judged)."""
    if "--from" not in args or args.index("--from") + 1 >= len(args):
        return ""
    source = str(args[args.index("--from") + 1])
    if source.startswith(("/", "~", ".")) or re.match(r"^[A-Za-z]:[\\/]", source):
        return "" if Path(source).expanduser().exists() else f"its server source {source} doesn't exist — run nexus sync"
    m = re.fullmatch(r"nexus-dev-toolkit\s*>=\s*([0-9][0-9a-z.]*)", source)
    if not m:
        return ""
    releases = releases if releases is not None else _fetch_releases()
    if releases is None:
        return ""
    if any(not channel.is_newer(m.group(1), v) for v in releases if channel.version_key(v)):
        return ""
    newest = max((v for v in releases if channel.version_key(v)), key=channel.version_key, default="none")
    return (f"its server source {source} has no release on PyPI (newest: {newest}), so the MCP server can't "
            "install — run nexus sync (a checkout then points it at the checkout)")


def _mcp_block() -> dict:
    return {"nexus": {"command": "uvx", "args": _mcp_args()}}


def _opencode_mcp_block() -> dict:
    return {"nexus-mcp": {"type": "local", "command": ["uvx", *_mcp_args()]}}

_OPENCODE_GRAPHIFY_PLUGIN = """\
// .opencode/plugins/graphify.js
// Auto-updates the graphify knowledge graph after every tool execution.
import { execSync } from "node:child_process"

export const GraphifyPlugin = async ({ directory }) => {
  return {
    "tool.execute.after": async () => {
      try {
        execSync("graphify update . --force", { cwd: directory, stdio: "ignore" })
      } catch (_) {}
    },
  }
}
"""

# OpenCode v2 does not run the v1 plugin above ("Plugin must export a default definition with an
# id and an effect or setup function"). A v2 local plugin is a directory with an index.ts that
# default-exports { id, setup(ctx) }. The update runs async and coalesces overlapping calls:
# v2 hooks run inside a shared background service, so a blocking execSync would stall every
# session's tool calls for the duration of `graphify update`.
_OPENCODE_GRAPHIFY_PLUGIN_V2 = """\
// .opencode/plugins/graphify/index.ts
// Auto-updates the graphify knowledge graph after every tool execution (OpenCode v2).
import { execFile } from "node:child_process"

export default {
  id: "nexus.graphify",
  async setup(ctx: any) {
    const cwd = ctx.location.directory
    let running = false
    let queued = false

    const update = () => {
      if (running) {
        queued = true
        return
      }
      running = true
      execFile("graphify", ["update", ".", "--force"], { cwd }, () => {
        running = false
        if (queued) {
          queued = false
          update()
        }
      })
    }

    await ctx.tool.hook("execute.after", async () => {
      update()
    })
  },
}
"""

_OPENCODE_PLUGIN_V1 = ".opencode/plugins/graphify.js"
_OPENCODE_PLUGIN_V2 = ".opencode/plugins/graphify/index.ts"
_OPENCODE_PLUGINS = {
    _OPENCODE_PLUGIN_V1: _OPENCODE_GRAPHIFY_PLUGIN,
    _OPENCODE_PLUGIN_V2: _OPENCODE_GRAPHIFY_PLUGIN_V2,
}


# ── Codex ─────────────────────────────────────────────────────────────────────

def _codex_mcp_toml() -> str:
    args = ", ".join(json.dumps(a) for a in _mcp_args())
    return f'[mcp_servers.nexus]\ncommand = "uvx"\nargs = [{args}]\n'

_CODEX_HOOKS = {
    "hooks": {
        "PostToolUse": [
            {
                "matcher": "Edit|Write",
                "hooks": [
                    {
                        "type": "command",
                        "command": "graphify update . --force 2>/dev/null || true"
                    }
                ]
            }
        ]
    }
}

# EPAV steps are user-driven — Codex must never start /apply or /commit on its own.
_CODEX_EXPLICIT_ONLY_YAML = """\
policy:
  allow_implicit_invocation: false
"""


def _create_scaffold_dirs(project_dir: Path) -> list[str]:
    """Create knowledge/ and docs/ folders. Folders only — never writes a file, so an existing
    docs/ is left exactly as it was. Returns the docs/ folders that didn't exist before."""
    for d in _KNOWLEDGE_DIRS:
        (project_dir / d).mkdir(parents=True, exist_ok=True)

    created = []
    for d in _DOCS_DIRS:
        target = project_dir / d
        if not target.is_dir():
            target.mkdir(parents=True, exist_ok=True)
            created.append(f"{d}/")
    return created + _write_guides(project_dir)


# Claude Code asks "New MCP server found in this project: nexus" and then for every tool call. These
# keys answer both once the folder is trusted (Claude Code ignores them in an untrusted folder — a
# repository can't approve itself — so the folder-trust question is the one prompt left).
_MCP_APPROVAL = {"enabledMcpjsonServers": ["nexus"], "permissions": {"allow": ["mcp__nexus__*"]}}
# Nothing goes into git before a person has reviewed it: Claude Code itself asks before these run, even in
# auto mode ("ask" beats "allow"). /commit and /create-pr also show what they'll do and wait for a yes.
_GIT_ASK_RULES = ["Bash(git commit *)", "Bash(git push *)", "Bash(gh pr create *)", "Bash(gh pr review *)", "Bash(gh pr comment *)"]
_GIT_ASK_COMMANDS = ["git commit *", "git push *", "gh pr create *", "gh pr review *", "gh pr comment *"]
# Codex: execpolicy rules (Starlark), loaded from <repo>/.codex/rules/ once the project is trusted.
# "prompt" asks before the command runs; with several matches Codex applies the most restrictive.
_CODEX_GIT_RULES = """# nexus: nothing goes into git before a person has reviewed it — Codex asks before these run.
# Written by nexus init / nexus sync (replaced on sync; a copy you edited is backed up first).
prefix_rule(
    pattern = ["git", "commit"],
    decision = "prompt",
    justification = "Commit only after the user has reviewed the changes",
)
prefix_rule(
    pattern = ["git", "push"],
    decision = "prompt",
    justification = "Push only after the user has reviewed the commits",
)
prefix_rule(
    pattern = ["gh", "pr", "create"],
    decision = "prompt",
    justification = "Open a pull request only after the user has reviewed it",
)
prefix_rule(
    pattern = ["gh", "pr", "review"],
    decision = "prompt",
    justification = "Post a review only after the user has read it",
)
prefix_rule(
    pattern = ["gh", "pr", "comment"],
    decision = "prompt",
    justification = "Post a comment only after the user has read it",
)
"""
_CODEX_RULES_REL = ".codex/rules/nexus-git.rules"


def _add_opencode_ask_rules(cfg: dict) -> bool:
    """Make OpenCode ask before git commit / push / gh pr create. v2 (`permissions` list, last match
    wins → appended at the end); v1 (`permission.bash` map). A file with neither gets the shape of
    the installed OpenCode (v2 when unknown). True if anything was added."""
    v1 = isinstance(cfg.get("permission"), dict) or ("permissions" not in cfg and (_opencode_major() or 2) < 2)
    if v1:
        perm = cfg.setdefault("permission", {})
        bash = perm.get("bash")
        if not isinstance(bash, dict):
            bash = {"*": bash} if isinstance(bash, str) else {}
        added = [c for c in _GIT_ASK_COMMANDS if bash.get(c) != "ask"]
        for c in added:
            bash[c] = "ask"
        perm["bash"] = bash
        return bool(added)
    rules = cfg.setdefault("permissions", [])
    have = {(r.get("action"), r.get("resource"), r.get("effect")) for r in rules if isinstance(r, dict)}
    added = [c for c in _GIT_ASK_COMMANDS if ("shell", c, "ask") not in have]
    rules.extend({"action": "shell", "resource": c, "effect": "ask"} for c in added)
    return bool(added)


def _opencode_asks_first(cfg: dict) -> bool:
    bash = cfg.get("permission", {}).get("bash") if isinstance(cfg.get("permission"), dict) else None
    if isinstance(bash, dict) and all(bash.get(c) == "ask" for c in _GIT_ASK_COMMANDS):
        return True
    have = {(r.get("action"), r.get("resource"), r.get("effect")) for r in cfg.get("permissions", []) if isinstance(r, dict)}
    return all(("shell", c, "ask") in have for c in _GIT_ASK_COMMANDS)


def _write_opencode_ask_rules(project_dir: Path) -> bool:
    path = project_dir / "opencode.json"
    try:
        cfg = json.loads(path.read_text(encoding="utf-8-sig")) if path.is_file() else None
    except Exception:
        return False                                       # unreadable: leave the user's file alone
    if cfg is None or not _add_opencode_ask_rules(cfg):
        return False
    path.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8", newline="\n")
    return True


# Claude Code's personal command/skill folders: a same-named copy there can run instead of the project's.
_GLOBAL_CLAUDE_DIR = Path.home() / ".claude"


def _global_shadows(skill_files) -> list[str]:
    """Role commands that also exist in ~/.claude/commands/ or ~/.claude/skills/ (e.g. nexus 3 copies).
    Measured 2026-11-24: with a v3 ~/.claude/commands/commit.md, /commit in a v4 project ran the v3 one."""
    found = []
    for f in skill_files:
        stem = Path(f).stem
        for cand in (_GLOBAL_CLAUDE_DIR / "commands" / f"{stem}.md", _GLOBAL_CLAUDE_DIR / "skills" / stem / "SKILL.md"):
            if cand.is_file():
                found.append(cand.as_posix().replace(Path.home().as_posix(), "~", 1))
    return found


def _shadow_summary(paths: list[str]) -> str:
    """'~/.claude/commands/: commit, create-pr, evaluate (3)' — one group per folder."""
    groups: dict[str, list[str]] = {}
    for p in paths:
        folder, _, name = p.rpartition("/commands/") if "/commands/" in p else p.rpartition("/skills/")
        kind = "commands" if "/commands/" in p else "skills"
        groups.setdefault(f"{folder}/{kind}/", []).append(Path(name).stem if kind == "commands" else name.split("/")[0])
    return "; ".join(f"{k}: {', '.join(v)} ({len(v)})" for k, v in groups.items())


def _write_claude_settings(project_dir: Path, graphify_hook: bool) -> bool:
    """Merge nexus's keys into .claude/settings.json without touching anything else in it. True if changed."""
    path = project_dir / ".claude" / "settings.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig")) if path.is_file() else {}
    except Exception:
        return False                                       # unreadable: leave the user's file alone
    before = json.dumps(data, sort_keys=True)
    servers = data.setdefault("enabledMcpjsonServers", [])
    if "nexus" not in servers:
        servers.append("nexus")
    allow = data.setdefault("permissions", {}).setdefault("allow", [])
    if not any(a in ("mcp__nexus", "mcp__nexus__*") for a in allow):
        allow.append("mcp__nexus__*")
    ask = data["permissions"].setdefault("ask", [])
    ask.extend(r for r in _GIT_ASK_RULES if r not in ask)
    if graphify_hook and "graphify update" not in json.dumps(data.get("hooks", {})):
        data.setdefault("hooks", {}).setdefault("PostToolUse", []).extend(_CLAUDE_SETTINGS["hooks"]["PostToolUse"])
    if json.dumps(data, sort_keys=True) == before:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")
    return True


def _init_project(project_dir: Path, backend: str = "graphify", role: str = "developer") -> list[str]:
    """
    nexus init — sets up:
      .claude/commands/     ← built-in skills
      .claude/agents/       ← built-in subagents
      .claude/settings.json ← PostToolUse graphify hook (only when backend == "graphify")
      knowledge/            ← empty scaffold
    """
    created = []

    # .claude/commands/ — copy built-in skills
    commands_dir = project_dir / ".claude" / "commands"
    commands_dir.mkdir(parents=True, exist_ok=True)

    for skill_name in _role_skills(role):
        src = _SKILLS_SRC / skill_name
        dest = commands_dir / skill_name
        if src.exists() and not dest.exists():
            shutil.copy2(src, dest)
            created.append(f".claude/commands/{skill_name}")

    # .claude/agents/ — copy built-in subagents
    agents_dir = project_dir / ".claude" / "agents"
    agents_dir.mkdir(parents=True, exist_ok=True)

    for agent_name in _role_agents(role):
        src = _AGENTS_SRC / agent_name
        dest = agents_dir / agent_name
        if src.exists() and not dest.exists():
            shutil.copy2(src, dest)
            created.append(f".claude/agents/{agent_name}")

    # .claude/settings.json — approve the nexus MCP server and its tools (every role), plus the
    # PostToolUse graphify hook for developers (codegraph syncs itself, no hook needed)
    if _write_claude_settings(project_dir, graphify_hook=backend == "graphify" and role in _CODE_ROLES):
        created.append(".claude/settings.json")

    # knowledge/ + docs/ scaffold
    created += _create_scaffold_dirs(project_dir)

    return created


_FRONTMATTER_RE = re.compile(r"---[ \t]*\n(.*?)\n---[ \t]*(?:\n|$)", re.DOTALL)


def _strip_claude_frontmatter(content: str) -> str:
    """Adapt a Claude Code subagent for OpenCode: drop the Claude-only fields (tools, model) and
    mark it `mode: subagent` — OpenCode v2 otherwise registers it as a primary agent. The closing
    `---` always lands on its own line; without it OpenCode v2 never loads the agent."""
    match = _FRONTMATTER_RE.match(content)
    if not match:
        return content
    tools = next((line.split(":", 1)[1] for line in match.group(1).splitlines() if line.startswith("tools:")), "")
    lines = [line for line in match.group(1).splitlines() if not line.startswith(("tools:", "model:"))]
    if not any(line.startswith("mode:") for line in lines):
        at = next((i + 1 for i, line in enumerate(lines) if line.startswith("name:")), 0)
        lines.insert(at, "mode: subagent")
    if tools and not re.search(r"\b(Write|Edit)\b", tools) and not any(line.startswith(("permissions:", "permission:")) for line in lines):
        # A read-only Claude agent (no Write/Edit) stays read-only: OpenCode v2 `permissions`, v1 `tools` map.
        if (_opencode_major() or 2) >= 2:
            lines += ["permissions:", "  - action: edit", '    resource: "*"', "    effect: deny"]
        else:
            lines += ["tools:", "  write: false", "  edit: false"]
    return "---\n" + "\n".join(lines) + "\n---\n" + content[match.end():]


def _opencode_major() -> int | None:
    """Major version of the installed OpenCode (v1 prints e.g. 1.0.7, v2 prints `opencode v2.2.5`).
    None if it isn't installed or its output can't be parsed."""
    binary = shutil.which("opencode")
    if not binary:
        return None
    try:
        out = subprocess.run([binary, "--version"], capture_output=True, text=True, timeout=5, encoding="utf-8", errors="replace").stdout
    except Exception:
        return None
    found = re.search(r"(\d+)\.\d+\.\d+", out)
    return int(found.group(1)) if found else None


def _opencode_plugin_relpath(major: int | None) -> str:
    """Where the graphify plugin lives for this OpenCode major. Undetectable → v2, the current release."""
    return _OPENCODE_PLUGIN_V1 if major is not None and major < 2 else _OPENCODE_PLUGIN_V2


def _init_opencode(project_dir: Path, backend: str = "graphify", role: str = "developer") -> list[str]:
    """
    nexus init --tool opencode — sets up:
      .opencode/commands/   ← built-in skills
      .opencode/agents/     ← built-in subagents
      .opencode/plugins/    ← graphify hook, v1 or v2 form by installed OpenCode (only when backend == "graphify")
      opencode.json         ← MCP server config
      knowledge/            ← empty scaffold
    """
    created = []

    # .opencode/commands/ — copy built-in skills
    commands_dir = project_dir / ".opencode" / "commands"
    commands_dir.mkdir(parents=True, exist_ok=True)
    for skill_name in _role_skills(role):
        src = _SKILLS_SRC / skill_name
        dest = commands_dir / skill_name
        if src.exists() and not dest.exists():
            shutil.copy2(src, dest)
            created.append(f".opencode/commands/{skill_name}")

    # .opencode/agents/ — copy built-in subagents, stripping Claude Code-only frontmatter
    agents_dir = project_dir / ".opencode" / "agents"
    agents_dir.mkdir(parents=True, exist_ok=True)
    for agent_name in _role_agents(role):
        src = _AGENTS_SRC / agent_name
        dest = agents_dir / agent_name
        if src.exists() and not dest.exists():
            dest.write_text(_strip_claude_frontmatter(src.read_text(encoding="utf-8")), encoding="utf-8", newline="\n")
            created.append(f".opencode/agents/{agent_name}")

    # graphify plugin — v1: .opencode/plugins/graphify.js, v2: .opencode/plugins/graphify/index.ts
    # (codegraph syncs itself, no hook needed)
    if backend == "graphify" and role in _CODE_ROLES:
        plugin_rel = _opencode_plugin_relpath(_opencode_major())
        plugin_path = project_dir / plugin_rel
        if not plugin_path.exists():
            plugin_path.parent.mkdir(parents=True, exist_ok=True)
            plugin_path.write_text(_OPENCODE_PLUGINS[plugin_rel], encoding="utf-8", newline="\n")
            created.append(plugin_rel)

    # opencode.json — MCP server config. New files use the flat v1 `mcp` map, which v2 accepts and
    # normalizes; an existing file already on the v2 `mcp.servers` shape is extended in that shape.
    opencode_json = project_dir / "opencode.json"
    existing: dict = {}
    if opencode_json.exists():
        try:
            existing = json.loads(opencode_json.read_text(encoding="utf-8-sig"))
        except Exception:
            pass
    mcp_map = existing.setdefault("mcp", {})
    servers = mcp_map.get("servers")
    # A v1 server literally named "servers" has a "type" key; a v2 servers map never does.
    target = servers if isinstance(servers, dict) and "type" not in servers else mcp_map
    already_has_mcp = "nexus-mcp" in target
    existing.setdefault("$schema", "https://opencode.ai/config.json")
    target.update(_opencode_mcp_block())
    _add_opencode_ask_rules(existing)                     # OpenCode asks before git commit / push / gh pr create
    opencode_json.write_text(json.dumps(existing, indent=2) + "\n", encoding="utf-8", newline="\n")
    if not already_has_mcp:
        created.append("opencode.json")

    # knowledge/ + docs/ scaffold
    created += _create_scaffold_dirs(project_dir)

    return created


def _split_frontmatter(content: str) -> tuple[dict[str, str], str]:
    """Parse a simple `key: value` frontmatter block. ({}, content) if there isn't one."""
    if not content.startswith("---"):
        return {}, content
    parts = content.split("---", 2)
    if len(parts) < 3:
        return {}, content
    fields = {}
    for line in parts[1].splitlines():
        key, sep, value = line.partition(":")
        if sep:
            fields[key.strip()] = value.strip()
    return fields, parts[2].lstrip("\n")


# "/plan" → "$plan": Codex invokes skills with $, and "/" belongs to its own built-in commands.
# The lookbehind skips paths like docs/scaffold or ./plan.
_SKILL_REF_RE = re.compile(r"(?<![\w/.])/(" + "|".join(re.escape(Path(s).stem) for s in _BUILTIN_SKILLS) + r")\b")


def _to_codex_skill(skill_name: str, content: str) -> tuple[str, str | None]:
    """Convert a nexus skill to a Codex SKILL.md. Skills without frontmatter are the user-driven
    EPAV steps — they get generated frontmatter plus an openai.yaml that blocks implicit invocation."""
    content = _SKILL_REF_RE.sub(r"$\1", content)
    fields, body = _split_frontmatter(content)
    if fields.get("name") and fields.get("description"):
        return content, None
    name = Path(skill_name).stem
    description = next(
        (line.replace("**", "").strip() for line in body.splitlines() if line.strip() and not line.startswith("#")),
        f"nexus {name} skill",
    )
    frontmatter = f"---\nname: {name}\ndescription: {json.dumps(description, ensure_ascii=False)}\n---\n\n"
    return frontmatter + body, _CODEX_EXPLICIT_ONLY_YAML


def _to_codex_agent(agent_name: str, content: str) -> str:
    """Convert a nexus subagent (markdown + frontmatter) to a Codex agent TOML. Claude Code-only
    fields (tools, model) are dropped — the agent inherits the parent session's model."""
    fields, body = _split_frontmatter(content)
    name = fields.get("name") or Path(agent_name).stem
    if fields.get("tools") and not re.search(r"\b(Write|Edit)\b", fields["tools"]):
        # Codex has no per-agent read-only sandbox (agents inherit the session's), so say it plainly.
        body = ("Read-only: never create, edit, move or delete files, and never run commands that change them "
                "(no formatters with --write, no git commit). Report only.\n\n" + body)
    # Multi-line literal string keeps the prompt readable; fall back to an escaped basic string
    # in the unlikely case the body itself contains '''.
    instructions = json.dumps(body, ensure_ascii=False) if "'''" in body else f"'''\n{body}'''"
    return (
        f"name = {json.dumps(name, ensure_ascii=False)}\n"
        f"description = {json.dumps(fields.get('description', ''), ensure_ascii=False)}\n"
        f"developer_instructions = {instructions}\n"
    )


def _write_codex_mcp_config(project_dir: Path) -> bool:
    """Append the nexus MCP block to .codex/config.toml. Text-level only — Python 3.10 has no
    tomllib, and appending never rewrites the user's TOML. True if the block was added."""
    config = project_dir / ".codex" / "config.toml"
    config.parent.mkdir(parents=True, exist_ok=True)
    existing = config.read_text(encoding="utf-8") if config.exists() else ""
    if "[mcp_servers.nexus]" in existing:
        return False
    if existing and not existing.endswith("\n"):
        existing += "\n"
    if existing:
        existing += "\n"
    config.write_text(existing + _codex_mcp_toml(), encoding="utf-8", newline="\n")
    return True


def _write_codex_hooks(project_dir: Path) -> bool:
    """Merge the graphify PostToolUse hook into .codex/hooks.json. True if it was added."""
    hooks_path = project_dir / ".codex" / "hooks.json"
    hooks_path.parent.mkdir(parents=True, exist_ok=True)
    existing: dict = {}
    if hooks_path.exists():
        try:
            existing = json.loads(hooks_path.read_text(encoding="utf-8-sig"))
        except Exception:
            return False  # never clobber a hooks file we can't parse
    if "graphify update" in json.dumps(existing):
        return False
    existing.setdefault("hooks", {}).setdefault("PostToolUse", []).extend(_CODEX_HOOKS["hooks"]["PostToolUse"])
    hooks_path.write_text(json.dumps(existing, indent=2) + "\n", encoding="utf-8", newline="\n")
    return True


def _init_codex(project_dir: Path, backend: str = "graphify", role: str = "developer") -> list[str]:
    """
    nexus init --tool codex — sets up:
      .agents/skills/<name>/ ← built-in skills (SKILL.md, plus agents/openai.yaml for EPAV steps)
      .codex/agents/         ← built-in subagents as TOML
      .codex/config.toml     ← MCP server config (appended, never rewritten)
      .codex/hooks.json      ← graphify PostToolUse hook (only when backend == "graphify")
      knowledge/             ← empty scaffold
    """
    created = []

    # .agents/skills/<name>/SKILL.md — Codex's project skill location
    skills_dir = project_dir / ".agents" / "skills"
    for skill_name in _role_skills(role):
        src = _SKILLS_SRC / skill_name
        dest_dir = skills_dir / Path(skill_name).stem
        dest = dest_dir / "SKILL.md"
        if src.exists() and not dest.exists():
            skill_md, openai_yaml = _to_codex_skill(skill_name, src.read_text(encoding="utf-8"))
            dest_dir.mkdir(parents=True, exist_ok=True)
            dest.write_text(skill_md, encoding="utf-8", newline="\n")
            if openai_yaml:
                (dest_dir / "agents").mkdir(exist_ok=True)
                (dest_dir / "agents" / "openai.yaml").write_text(openai_yaml, encoding="utf-8", newline="\n")
            created.append(f".agents/skills/{dest_dir.name}/SKILL.md")

    # .codex/agents/<name>.toml — built-in subagents converted to Codex's TOML format
    agents_dir = project_dir / ".codex" / "agents"
    agents_dir.mkdir(parents=True, exist_ok=True)
    for agent_name in _role_agents(role):
        src = _AGENTS_SRC / agent_name
        dest = agents_dir / f"{Path(agent_name).stem}.toml"
        if src.exists() and not dest.exists():
            dest.write_text(_to_codex_agent(agent_name, src.read_text(encoding="utf-8")), encoding="utf-8", newline="\n")
            created.append(f".codex/agents/{dest.name}")

    if _write_codex_mcp_config(project_dir):
        created.append(".codex/config.toml")

    # .codex/rules/nexus-git.rules — Codex asks before git commit / push / gh pr create
    rules = project_dir / _CODEX_RULES_REL
    if not rules.exists():
        rules.parent.mkdir(parents=True, exist_ok=True)
        rules.write_text(_CODEX_GIT_RULES, encoding="utf-8", newline="\n")
        created.append(_CODEX_RULES_REL)

    # .codex/hooks.json — graphify hook (codegraph syncs itself, no hook needed)
    if backend == "graphify" and role in _CODE_ROLES and _write_codex_hooks(project_dir):
        created.append(".codex/hooks.json")

    # knowledge/ + docs/ scaffold
    created += _create_scaffold_dirs(project_dir)

    return created


def _write_mcp_config(project_dir: Path) -> str:
    mcp_path = project_dir / ".mcp.json"
    existing: dict = {}
    if mcp_path.exists():
        try:
            existing = json.loads(mcp_path.read_text(encoding="utf-8-sig"))
        except Exception:
            pass
    existing.setdefault("mcpServers", {}).update(_mcp_block())
    mcp_path.write_text(json.dumps(existing, indent=2) + "\n", encoding="utf-8", newline="\n")
    return ".mcp.json"


# ── Commands ──────────────────────────────────────────────────────────────────

_SUPPORTED_TOOLS = ["claude", "opencode", "codex"]

_TOOL_CHECK = {
    "claude": {
        "bin": "claude",
        "name": "Claude Code",
        "install": "npm install -g @anthropic-ai/claude-code && claude login",
        "install_cmd": ["npm", "install", "-g", "@anthropic-ai/claude-code"],
    },
    "opencode": {
        "bin": "opencode",
        "name": "OpenCode",
        "install": "curl -fsSL https://opencode.ai/v2/install | bash",  # /install only installs OpenCode 1
        "install_cmd": None,  # pipe install — run via shell
    },
    "codex": {
        "bin": "codex",
        "name": "Codex",
        "install": "npm install -g @openai/codex",
        "install_cmd": ["npm", "install", "-g", "@openai/codex"],
    },
}


def _check_and_offer_install(tool: str) -> None:
    info = _TOOL_CHECK[tool]
    if shutil.which(info["bin"]):
        return

    console.print(f"  [yellow]⚠[/yellow]  {info['name']} not found — you need it to use nexus.\n")

    if not sys.stdin.isatty():
        console.print(f"  [dim]Install manually: {info['install']}[/dim]\n")
        return

    answer = console.input(f"  Install {info['name']} now? {escape('[y/N]')} ").strip().lower()
    if answer != "y":
        console.print(f"  [dim]Skipping. Install manually: {info['install']}[/dim]\n")
        return

    console.print(f"  [cyan]▶[/cyan]  Installing {info['name']}…\n")
    if info["install_cmd"]:
        result = subprocess.run(info["install_cmd"])
    else:
        result = subprocess.run(info["install"], shell=True)

    if result.returncode == 0:
        console.print(f"  [green]✓[/green]  {info['name']} installed.\n")
    else:
        console.print(f"  [red]✗[/red]  Install failed. Run manually: {info['install']}\n")


_GRAPH_BACKENDS = {
    "graphify": "existing default — this scaffolds the PostToolUse hook that auto-updates it",
    "codegraph": "you run `codegraph install && codegraph init` yourself — it syncs itself, no hook needed",
    "none": "skip for now — set either up later, `nexus doctor` will detect it",
}


# What each role types first after `nexus init`. A developer's first command depends on the project:
# /scaffold builds Day 0 once (the tech lead); in a project where Day 0 is already built, /evaluate.
_FIRST_COMMAND = {"developer": "scaffold", "product": "brd", "architect": "architect <app>", "designer": "design <app>",
                  "devops": "evaluate", "data": "evaluate"}


def _day0_built(root: Path) -> bool:
    """/scaffold has run here: AGENTS.md is the full rules file (not only the `## Commands` `nexus init --role
    devops|data` writes) and its `## Commands` lists real commands."""
    from tools.epav import repo_checks
    try:
        text = (root / "AGENTS.md").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    span = repo_checks.section_span(text)
    sections = [l.strip() for l in text.splitlines() if l.startswith("## ")]
    return bool(span) and not repo_checks.is_placeholder(text[span[0]:span[1]]) and sections != ["## Commands"]


def _next_step(root: Path, role: str, prefix: str = "/") -> str:
    """"type /x" plus why, for the Done line."""
    if role == "developer":
        if _day0_built(root):
            return (f"type [cyan]{prefix}evaluate[/cyan] with a task ID — Day 0 is already built here "
                    f"(AGENTS.md lists its checks), so skip {prefix}scaffold")
        from tools.epav import repo_checks
        if repo_checks.has_app_code(root):
            return (f"type [cyan]{prefix}evaluate[/cyan] with a task ID or a description — this repo already has an "
                    f"app, so skip {prefix}scaffold (it builds a new one)")
        return (f"type [cyan]{prefix}scaffold[/cyan] if you build Day 0 (the tech lead, once); everyone else "
                f"waits until it is merged, then starts with [cyan]{prefix}evaluate[/cyan]")
    return f"type [cyan]{prefix}{_FIRST_COMMAND[role]}[/cyan]"


def _switch_role(root: Path, old: "channel.Manifest", role: str) -> tuple[list[str], list[str]]:
    """The checkout had another role: remove the files nexus wrote for it that the new role doesn't use
    (only unedited ones — the manifest has their hashes) and nexus's graphify hook when the new role has no
    code. Returns (lines for the report, notes)."""
    removed, kept = channel.prune(root, old, set(_builtin_files(root, role)))
    lines = [f"role {old.role} → {role}" + (f": removed {len(removed)} {old.role}-only files nexus wrote" if removed else "")]
    notes = [f"kept {rel} — {old.role}-only, but you edited it; delete it yourself if unused" for rel in kept]
    if role not in _CODE_ROLES and _remove_graphify_hooks(root):
        lines.append("graphify hook removed (no code to graph for this role)")
    return lines, notes


def _remove_graphify_hooks(root: Path) -> bool:
    """Drop the exact graphify PostToolUse entry nexus added to .claude/settings.json / .codex/hooks.json."""
    changed = False
    for path, entry in ((root / ".claude" / "settings.json", _CLAUDE_SETTINGS["hooks"]["PostToolUse"][0]),
                        (root / ".codex" / "hooks.json", _CODEX_HOOKS["hooks"]["PostToolUse"][0])):
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig")) if path.is_file() else None
        except Exception:
            continue
        post = (data or {}).get("hooks", {}).get("PostToolUse")
        if isinstance(post, list) and entry in post:
            post.remove(entry)
            if not post:
                del data["hooks"]["PostToolUse"]
            if not data["hooks"]:
                del data["hooks"]
            path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")
            changed = True
    return changed


def _role_repo_checks(root: Path, role: str) -> list[str]:
    """devops / data: their repo's own checks (OpenTofu, kustomize, Helm, dbt, SQL, notebooks …) into
    AGENTS.md → ## Commands, so /validate has something real to run; developer too when the repo already has an
    app (on a new one /scaffold writes them). An existing section is never touched."""
    from tools.epav import repo_checks
    if role not in ("devops", "data") and not (role == "developer" and repo_checks.has_app_code(root)):
        return []
    done = repo_checks.write_commands(root)
    return [f"{done[0]} — {done[1]} checks from this repo's files"] if done else []


def _resolve_graph_backend(explicit: str | None) -> str:
    if explicit:
        if explicit not in _GRAPH_BACKENDS:
            console.print(f"  [red]✗[/red]  Unknown --graph-backend '{explicit}'. Choose from: {', '.join(_GRAPH_BACKENDS)}")
            raise typer.Exit(1)
        return explicit

    if not sys.stdin.isatty():
        return "graphify"  # unchanged behavior for CI/scripted `nexus init`

    console.print("  Which knowledge graph do you want nexus to wire up?")
    console.print("    [cyan]1[/cyan] graphify   (default)")
    console.print("    [cyan]2[/cyan] codegraph")
    console.print("    [cyan]3[/cyan] skip for now")
    answer = console.input(f"  Choice {escape('[1]')}: ").strip()
    return {"2": "codegraph", "3": "none"}.get(answer, "graphify")


@app.command()
def init(
    project_dir: str = typer.Argument(".", help="Project directory to initialize"),
    tool: str = typer.Option("claude", "--tool", "-t", help=f"AI coding tool to set up for ({', '.join(_SUPPORTED_TOOLS)})"),
    graph_backend: str = typer.Option(None, "--graph-backend", "-g", help=f"Knowledge graph tool to wire up ({', '.join(_GRAPH_BACKENDS)}). Prompts interactively if omitted."),
    role: str = typer.Option(None, "--role", "-r", help=f"Who uses this checkout ({', '.join(_ROLES)}). product/architect/designer get only their commands — no code tooling; devops and data get every command plus their repo's checks in AGENTS.md. Default: the role this checkout already has, else developer. A different role switches it: the old role's unedited files are removed."),
) -> None:
    """Initialize nexus in a project directory. Defaults to Claude Code."""
    if tool not in _SUPPORTED_TOOLS:
        console.print(f"  [red]✗[/red]  Unknown tool '{tool}'. Supported: {', '.join(_SUPPORTED_TOOLS)}")
        raise typer.Exit(1)
    if role is not None and role not in _ROLES:
        console.print(f"  [red]✗[/red]  Unknown role '{role}'. Choose from: {', '.join(_ROLES)}")
        raise typer.Exit(1)
    if graph_backend is not None and graph_backend not in _GRAPH_BACKENDS:   # checked for every role
        console.print(f"  [red]✗[/red]  Unknown --graph-backend '{graph_backend}'. Choose from: {', '.join(_GRAPH_BACKENDS)}")
        raise typer.Exit(1)

    root = Path(project_dir).resolve()
    old = channel.load_manifest(root)
    role = role or old.role or "developer"
    switching = bool(old.role and old.role != role and old.files)

    _check_and_offer_install(tool)

    backend = _resolve_graph_backend(graph_backend) if role in _CODE_ROLES else "none"   # no code to graph
    console.print(f"  [cyan]▶[/cyan]  Initializing nexus for [bold]{tool}[/bold] in [bold]{root}[/bold]\n")
    if graph_backend not in (None, "none") and role not in _CODE_ROLES:
        console.print(f"  [yellow]·[/yellow]  --graph-backend {graph_backend} ignored: the {role} role has no code to graph\n")

    if tool == "opencode":
        created = _init_opencode(root, backend, role)
    elif tool == "codex":
        created = _init_codex(root, backend, role)
    else:
        created = _init_project(root, backend, role)
    ignore_notes: list[str] = []
    created += _write_ignores(root, _TOOL_DIRS[tool], graph=backend == "graphify" and role in _CODE_ROLES,
                              notes=ignore_notes)
    made, notes = _setup_commit_check(root)
    notes = ignore_notes + notes
    created += made
    if tool == "claude":
        shadows = _global_shadows(_role_skills(role))
        if shadows:
            notes.append(f"{_shadow_summary(shadows)} — same names as this project's commands, and they can run instead of them; move them aside")
    if switching:
        lines, switch_notes = _switch_role(root, old, role)
        created = lines + created
        notes += switch_notes
    _record_manifest(root, role)
    created += _role_repo_checks(root, role)
    if tool == "claude" and (created or not _has_mcp_entry(root / ".mcp.json")):
        missing = not _has_mcp_entry(root / ".mcp.json")
        created.append(_write_mcp_config(root) + (" (it was missing — nexus MCP server)" if missing and not created else ""))
    for f in created:
        console.print(f"  [green]✓[/green]  {escape(f)}")
    _print_notes(notes)
    if not created:
        console.print("  [yellow]·[/yellow]  Already initialized — nothing to do")
        return
    if tool == "opencode":
        console.print(f"\n  [bold green]Done.[/bold green] Open [bold]{root}[/bold] in OpenCode and {_next_step(root, role)}\n")
    elif tool == "codex":
        console.print(f"\n  [bold green]Done.[/bold green] Run [bold]codex[/bold] in [bold]{root}[/bold], trust the project when asked (.codex/ config and hooks only load in trusted projects), and {_next_step(root, role, '$')}\n")
    else:
        console.print(f"\n  [bold green]Done.[/bold green] Open [bold]{root}[/bold] in Claude Code and {_next_step(root, role)}\n")

    if backend == "codegraph":
        console.print("  [cyan]→[/cyan]  Next: run [bold]codegraph install && codegraph init[/bold] to wire codegraph into this project (it manages its own auto-sync — no hook needed).\n")


def _has_mcp_entry(path: Path) -> bool:
    try:
        return "nexus" in json.loads(path.read_text(encoding="utf-8-sig")).get("mcpServers", {})
    except Exception:
        return False


def _via_uvx() -> bool:
    """True when this nexus runs from uvx's throwaway environment (e.g. the `nexus4` alias) rather
    than an installed tool. Installing from here would replace the person's installed `nexus`."""
    return any(part.startswith(("archive-v", "builds-v")) for part in Path(sys.prefix).parts)


def _install(spec: str) -> bool:
    """Install `spec` as the nexus tool. `uv tool install --reinstall`, never `uv tool upgrade`
    (which can silently do nothing). True on success."""
    have_uv = bool(shutil.which("uv"))
    cmd = channel.install_command(spec, have_uv)
    if not have_uv:
        cmd = [sys.executable, "-m", *cmd]
    result = subprocess.run(cmd)
    return getattr(result, "returncode", 0) == 0


def _sync_in_fresh_process(root: Path) -> bool:
    """Run `nexus sync` from the newly installed version. This process's own built-in lists were
    imported before the install, so syncing in-process would miss anything new in that version."""
    nexus_bin = shutil.which("nexus")
    if nexus_bin:
        subprocess.run([nexus_bin, "sync", str(root)])
        return True
    console.print(
        "  [yellow]⚠[/yellow]  Couldn't find [bold]nexus[/bold] on PATH to re-run sync in a fresh "
        "process — syncing in-process instead, which may miss anything added in this exact "
        "upgrade. Run [cyan]nexus sync[/cyan] again afterward to be sure.\n"
    )
    return False


@app.command()
def update(
    also_sync: bool = typer.Option(False, "--sync", "-s", help="Also sync built-in skills/agents in the current directory after upgrading."),
) -> None:
    """Update nexus-dev-toolkit. Stays on your channel: stable, or the 4.0 pre-releases (which move
    you to stable automatically once 4.0.0 is out). Installed from a git branch (a preview):
    reinstalls the newest commit on that branch."""
    if _via_uvx():
        console.print("\n  [green]✓[/green]  This nexus runs through uvx (e.g. the nexus4 alias): every run already "
                      "fetches the newest build, so there is nothing to install. Your installed "
                      "[bold]nexus[/bold] is left as it is.\n")
        if also_sync:
            table = _sync_project(Path(".").resolve())
            if table is not None:
                console.print(table)
        else:
            console.print("  [dim]Run sync the same way in each project (e.g. [/dim][cyan]nexus4 sync[/cyan][dim]) — "
                          "it points the project's MCP server at the newest commit.[/dim]\n")
        return
    git = _git_install()
    if git:
        _update_from_git(git)
        if also_sync:
            root = Path(".").resolve()
            if not _sync_in_fresh_process(root):
                table = _sync_project(root)
                if table is not None:
                    console.print(table)
        else:
            console.print("  [dim]Then run [/dim][cyan]nexus sync[/cyan][dim] in each project — it points the "
                          "project's MCP server at the new commit.[/dim]\n")
        return
    releases = _fetch_releases()
    if releases is not None:
        target = channel.pick_update(_VERSION, releases)
        known = True
    else:  # full release list unavailable — fall back to PyPI's latest stable
        latest = _fetch_latest_pypi_version()
        known = latest is not None
        target = latest if latest and _is_outdated(_VERSION, latest) else None

    upgraded = False
    if known and target is None:
        console.print(f"\n  [green]✓[/green]  Already up to date (v{_VERSION}, {channel.channel_of(_VERSION)} channel).\n")
    else:
        spec = channel.install_spec(target) if target else channel.install_spec(_VERSION)
        what = f"v{target}" if target else "the latest version (couldn't reach PyPI to check)"
        if target and channel.is_prerelease(_VERSION) and not channel.is_prerelease(target):
            console.print(f"\n  [cyan]▶[/cyan]  {target} is released — moving you from the pre-release to the stable channel.")
        console.print(f"\n  [cyan]▶[/cyan]  Updating nexus-dev-toolkit to {what}…\n")
        if _install(spec):
            console.print("\n  [green]✓[/green]  Done.\n")
            upgraded = True
        else:
            console.print("\n  [red]✗[/red]  Install failed — nothing changed. Output is above.\n")
            raise typer.Exit(1)

    if not also_sync:
        if sys.stdin.isatty():
            answer = console.input(f"  Also sync built-in skills/agents in the current directory? {escape('[y/N]')} ").strip().lower()
            also_sync = answer == "y"

        if not also_sync:
            console.print(
                "  [dim]This only updated the nexus CLI itself. Run [/dim][cyan]nexus sync[/cyan][dim] in each "
                "project to pull the updated skills/agents into .claude/ or .opencode/ — or pass "
                "[/dim][cyan]--sync[/cyan][dim] next time to do both at once.[/dim]\n"
            )
            return

    root = Path(".").resolve()

    if upgraded and _sync_in_fresh_process(root):
        return

    table = _sync_project(root)
    if table is None:
        console.print("  [yellow]⚠[/yellow]  Current directory isn't a nexus project — skipping sync.\n")
        return

    console.print(f"  [cyan]▶[/cyan]  Syncing built-ins in [bold]{root}[/bold]\n")
    console.print(table)
    console.print()


def _update_from_git(git: dict) -> None:
    ref = git["ref"]
    spec = f"git+{git['url']}@{ref}" if ref else f"git+{git['url']}"
    console.print(f"\n  [cyan]▶[/cyan]  Installed from git ({escape(ref or 'default branch')}, commit "
                  f"{git['commit'][:7]}) — reinstalling the newest commit…\n")
    if not _install(spec):
        console.print("\n  [red]✗[/red]  Install failed — nothing changed. Output is above.\n")
        raise typer.Exit(1)
    after = _git_install()
    new = after["commit"][:7] if after else "?"
    if after and after["commit"] == git["commit"]:
        console.print(f"\n  [green]✓[/green]  Already the newest commit on {escape(ref or 'the branch')} ({new}).\n")
    else:
        console.print(f"\n  [green]✓[/green]  Updated: {git['commit'][:7]} → {new}.\n")


# Built-in skill files that exist only from 4.0 on. Switching a project back to the stable 3.x
# channel removes them (if unedited) — 3.x's own sync can't, it doesn't know they exist.
_ADDED_IN_V4: list[str] = ["requirements.md", "architect.md", "design.md", "change-request.md", "brd.md", "prd.md"]


@app.command(name="channel")
def channel_cmd(
    target: str = typer.Argument("show", help="show | stable | v4"),
    project_dir: str = typer.Option(".", "--project", "-p", help="Project to switch along with the CLI"),
) -> None:
    """Show or switch the release channel: stable, or v4 (the 4.0 pre-releases)."""
    root = Path(project_dir).resolve()
    if target == "show":
        m = channel.load_manifest(root)
        console.print(f"\n  nexus-dev-toolkit v{_VERSION} — {channel.channel_of(_VERSION)} channel")
        if m.nexus_version:
            console.print(f"  This project was last synced by v{m.nexus_version}.")
        console.print("  Switch with: [cyan]nexus channel v4[/cyan] or [cyan]nexus channel stable[/cyan]\n")
        return
    if target not in ("stable", "v4"):
        console.print(f"  [red]✗[/red]  Unknown channel '{target}'. Use: stable | v4")
        raise typer.Exit(1)

    if target == "stable" and channel.is_prerelease(_VERSION) and _VERSION.startswith("4.0.0"):
        # Before 4.0.0, stable is nexus 3: undo what only v4 wrote before handing the project to it.
        old = channel.load_manifest(root)
        stems = {Path(n).stem for n in _ADDED_IN_V4}
        # .claude/commands/design.md, .agents/skills/design/SKILL.md, …/design/agents/openai.yaml
        v4_only = {rel for rel in old.files if Path(rel).name in _ADDED_IN_V4 or stems & set(Path(rel).parts[:-1])}
        removed, kept = channel.prune(root, channel.Manifest(files={r: old.files[r] for r in v4_only}), set())
        for rel in removed:
            console.print(f"  [cyan]·[/cyan]  removed {rel} (v4 only)")
        for rel in kept:
            console.print(f"  [yellow]⚠[/yellow]  kept {rel} — v4 only, but you edited it")
        channel.save_manifest(root, old.nexus_version or _VERSION,
                              {r: h for r, h in old.files.items() if r not in removed})
    if target == "stable":
        # Point the project's MCP server at the PyPI package now: 3.x's sync never rewrites MCP configs,
        # and through the alias (uvx) nothing else runs here — otherwise it keeps running a pre-release
        # or a git build.
        mcp_table = Table(show_header=False)
        _refresh_mcp_configs(root, mcp_table, want=channel.PACKAGE)
        if mcp_table.row_count:
            console.print(mcp_table)

    if _via_uvx():  # the alias: switch the project only — never replace the installed nexus
        if target == "v4":
            table = _sync_project(root)
            if table is not None:
                console.print(table)
            console.print(f"\n  [green]✓[/green]  Project on the v4 channel. Your installed [bold]nexus[/bold] is unchanged.\n")
        else:
            console.print("\n  [green]✓[/green]  Project switched back to stable. Your installed [bold]nexus[/bold] is "
                          "unchanged — run [cyan]nexus sync[/cyan] with it here to finish.\n")
        return
    spec = channel.PACKAGE if target == "stable" else f"{channel.PACKAGE}>=4.0.0a0"
    console.print(f"\n  [cyan]▶[/cyan]  Installing {spec}…\n")
    if not _install(spec):
        console.print("\n  [red]✗[/red]  Install failed — your previous version is still installed.\n")
        raise typer.Exit(1)
    if any((root / d).is_dir() for d in (".claude", ".opencode", ".codex")):
        _sync_in_fresh_process(root)  # the new version rewrites skills + the MCP config for its channel
    console.print(f"\n  [green]✓[/green]  Switched to the {target} channel.\n")


def _sync_file(table: Table, dst: Path, text: str, label: str,
               root: Path | None = None, old: "channel.Manifest | None" = None, stamp: str = "") -> None:
    """Write text to dst unless it's already identical, and record the result in table. A file
    the user edited after nexus wrote it is backed up under .nexus/backup/ before it's replaced."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists() and dst.read_text(encoding="utf-8") == text:
        table.add_row(label, "[dim green]ok[/dim green]")
        return
    note = ""
    # Back up whenever the current file may hold edits: edited since nexus wrote it, or not in
    # the manifest at all (projects synced before manifests existed) — nexus can't tell an older
    # nexus copy from a user's change there, so it keeps a copy rather than guess.
    if root is not None and old is not None and dst.exists() and (
            label not in old.files or channel.is_edited(root, label, old)):
        saved = channel.backup(root, label, stamp or None)
        note = f" (previous copy saved to {saved.relative_to(root).as_posix()})"
    tmp = dst.with_name(dst.name + ".nexus-tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    tmp.replace(dst)  # all-or-nothing
    table.add_row(label, f"[cyan]updated[/cyan]{escape(note)}")


def _builtin_files(root: Path, role: str | None = None) -> dict[str, str]:
    """Every file nexus owns in this project, with the exact text this version ships — for each
    tool set up here (.claude/, .opencode/, .codex/). Merged user configs (.mcp.json,
    opencode.json, settings.json, .codex/config.toml, hooks.json) are not in this list."""
    role = role or channel.load_manifest(root).role or "developer"
    skills, agents = _role_skills(role), _role_agents(role)
    files: dict[str, str] = {}
    if (root / ".claude").is_dir():
        for fname in skills:
            src = _SKILLS_SRC / fname
            if src.exists():
                files[f".claude/commands/{fname}"] = src.read_text(encoding="utf-8")
        for fname in agents:
            src = _AGENTS_SRC / fname
            if src.exists():
                files[f".claude/agents/{fname}"] = src.read_text(encoding="utf-8")
    if (root / ".opencode").is_dir():
        for fname in skills:
            src = _SKILLS_SRC / fname
            if src.exists():
                files[f".opencode/commands/{fname}"] = src.read_text(encoding="utf-8")
        for fname in agents:
            src = _AGENTS_SRC / fname
            if src.exists():
                files[f".opencode/agents/{fname}"] = _strip_claude_frontmatter(src.read_text(encoding="utf-8"))
        # The plugin for the installed OpenCode major, plus any other stock plugin already on disk.
        # Never deleted: a repo can have teammates on different OpenCode majors, and removing the
        # other form would flip-flop it in git on every sync.
        wanted = _opencode_plugin_relpath(_opencode_major())
        for plugin_rel, plugin_text in _OPENCODE_PLUGINS.items():
            if (plugin_rel == wanted and role in _CODE_ROLES) or (root / plugin_rel).exists():
                files[plugin_rel] = plugin_text
    if (root / ".codex").is_dir():
        for fname in skills:
            src = _SKILLS_SRC / fname
            if not src.exists():
                continue
            stem = Path(fname).stem
            skill_md, openai_yaml = _to_codex_skill(fname, src.read_text(encoding="utf-8"))
            files[f".agents/skills/{stem}/SKILL.md"] = skill_md
            if openai_yaml:
                files[f".agents/skills/{stem}/agents/openai.yaml"] = openai_yaml
        for fname in agents:
            src = _AGENTS_SRC / fname
            if src.exists():
                files[f".codex/agents/{Path(fname).stem}.toml"] = _to_codex_agent(fname, src.read_text(encoding="utf-8"))
        files[_CODEX_RULES_REL] = _CODEX_GIT_RULES
    return files


def _record_manifest(root: Path, role: str = "developer") -> None:
    """Write .nexus/manifest.json: this version, the role, and the hash of every file nexus ships here."""
    channel.save_manifest(root, _VERSION, {rel: channel.sha(text) for rel, text in _builtin_files(root, role).items()}, role)


_UVX_FROM = re.compile(r'("--from",\s*)"(?:nexus-dev-toolkit[^"]*|git\+[^"]*nexus-dev-toolkit[^"]*)"')


def _ours(source: str) -> bool:
    """An MCP `--from` value nexus wrote: the PyPI package or a git install of it. Local paths
    (NEXUS_MCP_FROM, a wheel) are left alone."""
    return source.startswith("nexus-dev-toolkit") or (source.startswith("git+") and "nexus-dev-toolkit" in source)


def _refresh_mcp_configs(root: Path, table: Table, want: str | None = None) -> None:
    """Point existing nexus MCP entries at a channel (default: this CLI's). Only entries nexus
    wrote (uvx --from nexus-dev-toolkit… or git+…nexus-dev-toolkit@…) are touched; custom
    commands are left alone. A git-installed CLI points them at its own commit."""
    want = want or _mcp_args()[2]
    mcp_path = root / ".mcp.json"
    if mcp_path.is_file():
        try:
            data = json.loads(mcp_path.read_text(encoding="utf-8-sig"))
            args = data.get("mcpServers", {}).get("nexus", {}).get("args", [])
            if "--from" in args:
                i = args.index("--from") + 1
                if i < len(args) and _ours(args[i]) and args[i] != want:
                    args[i] = want
                    mcp_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")
                    table.add_row(".mcp.json", f"[cyan]updated[/cyan] (MCP server: {escape(want)})")
        except Exception:
            table.add_row(".mcp.json", "[yellow]unreadable — not changed[/yellow]")
    oc = root / "opencode.json"
    if oc.is_file():
        try:
            data = json.loads(oc.read_text(encoding="utf-8-sig"))
            mcp_map = data.get("mcp", {})
            servers = mcp_map.get("servers")
            target = servers if isinstance(servers, dict) and "type" not in servers else mcp_map
            cmd = target.get("nexus-mcp", {}).get("command", [])
            if "--from" in cmd:
                i = cmd.index("--from") + 1
                if i < len(cmd) and _ours(cmd[i]) and cmd[i] != want:
                    cmd[i] = want
                    oc.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")
                    table.add_row("opencode.json", f"[cyan]updated[/cyan] (MCP server: {escape(want)})")
        except Exception:
            table.add_row("opencode.json", "[yellow]unreadable — not changed[/yellow]")
    cx = root / ".codex" / "config.toml"
    if cx.is_file():
        text = cx.read_text(encoding="utf-8")
        block = re.search(r"(?ms)^\[mcp_servers\.nexus\]\n.*?(?=^\[|\Z)", text)
        if block:
            new_block = _UVX_FROM.sub(lambda m: f'{m.group(1)}"{want}"', block.group(0))
            if new_block != block.group(0):
                cx.write_text(text[:block.start()] + new_block + text[block.end():], encoding="utf-8", newline="\n")
                table.add_row(".codex/config.toml", f"[cyan]updated[/cyan] (MCP server: {escape(want)})")


def _sync_project(root: Path, add_missing: bool = False) -> Table | None:
    """Sync built-in skills/agents into root. None if root isn't a nexus project (none of
    .claude/, .opencode/ or .codex/ present) — callers decide how to handle that case.

    Also: backs up edited built-ins before replacing them, removes files nexus wrote earlier but
    no longer ships (only if unedited), points MCP configs at this CLI's channel, and records
    .nexus/manifest.json."""
    has_claude = (root / ".claude").is_dir()
    has_opencode = (root / ".opencode").is_dir()
    has_codex = (root / ".codex").is_dir()

    if not has_claude and not has_opencode and not has_codex:
        return None

    table = Table(show_header=True, header_style="dim")
    table.add_column("File")
    table.add_column("Status")

    old = channel.load_manifest(root)
    for problem in old.problems:
        table.add_row(str(channel.MANIFEST), f"[yellow]{escape(problem)}[/yellow]")
    stamp = time.strftime("%Y%m%d-%H%M%S")
    role = old.role or "developer"
    files = _builtin_files(root, role)
    for rel, text in files.items():
        _sync_file(table, root / rel, text, rel, root, old, stamp)

    # A deleted MCP config is put back — without it the nexus tools are gone from the AI tool.
    if has_claude and not (root / ".mcp.json").exists():
        _write_mcp_config(root)
        table.add_row(".mcp.json", "[cyan]created[/cyan] (it was missing — nexus MCP server)")
    if has_codex and _write_codex_mcp_config(root):
        table.add_row(".codex/config.toml", "[cyan]updated[/cyan] (nexus MCP server was missing)")

    if has_claude and _write_claude_settings(root, graphify_hook=False):
        table.add_row(".claude/settings.json", "[cyan]updated[/cyan] (nexus MCP server and tools approved; git commit, push, gh pr create/review/comment ask first)")

    if has_opencode and _write_opencode_ask_rules(root):
        table.add_row("opencode.json", "[cyan]updated[/cyan] (git commit, push, gh pr create/review/comment ask first)")

    if has_codex and (root / ".codex" / "hooks.json").exists():
        # Only re-add the graphify hook where the project already opted into one.
        added = _write_codex_hooks(root)
        table.add_row(".codex/hooks.json", "[cyan]updated[/cyan]" if added else "[dim green]ok[/dim green]")

    removed, kept = channel.prune(root, old, set(files))
    for rel in removed:
        table.add_row(rel, "[cyan]removed[/cyan] (no longer shipped by nexus)")
    for rel in kept:
        table.add_row(rel, "[yellow]kept — no longer shipped, but you edited it; delete it yourself if unused[/yellow]")

    # New project files (guides, templates, CODEOWNERS template, the commit-check config) only on
    # request: sync also runs in repos that aren't product projects, where they don't belong.
    if add_missing:
        for rel in _write_guides(root):
            table.add_row(rel, "[cyan]created[/cyan] (yours to edit — never overwritten)")
    else:
        missing = _missing_guides(root) + ([_PRE_COMMIT_CONFIG] if not (root / _PRE_COMMIT_CONFIG).exists() else [])
        if missing:
            table.add_row(f"{len(missing)} project files missing: {', '.join(missing)}",
                          "[yellow]not added[/yellow] — nexus sync --add-missing adds them (nexus init does too)")
    tool_dirs = [d for t, present in (("claude", has_claude), ("opencode", has_opencode), ("codex", has_codex))
                 if present for d in _TOOL_DIRS[t]]
    graph = (root / ".graphifyignore").exists() or (root / "graphify-out").is_dir()
    ignore_notes: list[str] = []
    for line in _write_ignores(root, tool_dirs, graph, ignore_notes):
        table.add_row(line, "[cyan]updated[/cyan] (only missing lines added)")
    made, notes = _setup_commit_check(root, create=add_missing)
    notes = ignore_notes + notes
    for line in made:
        table.add_row(line, "[cyan]set up[/cyan]")
    for line in notes:
        table.add_row(escape(line), "[yellow]check[/yellow]")
    _refresh_mcp_configs(root, table)
    channel.save_manifest(root, _VERSION, {rel: channel.sha(text) for rel, text in files.items()}, role)
    return table


@app.command()
def sync(
    project_dir: str = typer.Argument(".", help="Project directory to sync"),
    add_missing: bool = typer.Option(False, "--add-missing", help="Also add the project files nexus init writes and this "
                                     "project lacks: docs guides, BRD/PRD templates, the CODEOWNERS template, "
                                     ".pre-commit-config.yaml. Without it, sync only lists them."),
) -> None:
    """Sync built-in skills and agents to their latest versions (custom files untouched)."""
    root = Path(project_dir).resolve()
    table = _sync_project(root, add_missing=add_missing)
    if table is None:
        console.print("  [red]✗[/red]  Not a nexus project. Run [cyan]nexus init[/cyan] first.\n")
        raise typer.Exit(1)

    console.print(f"\n  [cyan]▶[/cyan]  Syncing built-ins in [bold]{root}[/bold]\n")
    console.print(table)
    console.print()


@app.command()
def doctor(
    project_dir: str = typer.Argument(".", help="Project directory to check"),
) -> None:
    """Validate the nexus project setup and show what's working or missing."""
    root = Path(project_dir).resolve()

    table = Table(show_header=True, header_style="dim", show_lines=False)
    table.add_column("Check", style="dim white")
    table.add_column("Status")

    has_failure = False

    def ok(msg: str) -> str:
        return f"[green]✓[/green]  {msg}"

    def warn(msg: str) -> str:
        return f"[yellow]⚠[/yellow]  {msg}"

    def fail(msg: str) -> str:
        nonlocal has_failure
        has_failure = True
        return f"[red]✗[/red]  {msg}"

    # ── nexus ────────────────────────────────────────────────────────────────
    releases = _fetch_releases() if channel.is_prerelease(_VERSION) else None
    if releases is not None:
        target = channel.pick_update(_VERSION, releases)
        reachable = True
    else:
        latest_version = _fetch_latest_pypi_version()
        reachable = latest_version is not None
        target = latest_version if latest_version and _is_outdated(_VERSION, latest_version) else None
    if reachable:
        chan = channel.channel_of(_VERSION)
        if target:
            table.add_row("nexus-dev-toolkit", warn(f"update available: v{_VERSION} → v{target} (run: nexus update)"))
        else:
            table.add_row("nexus-dev-toolkit", ok(f"up to date (v{_VERSION}{', pre-release channel' if chan == 'pre' else ''})"))

    manifest = channel.load_manifest(root)
    if manifest.nexus_version:
        if channel.is_newer(manifest.nexus_version, _VERSION):
            table.add_row("Project synced by", warn(
                f"v{manifest.nexus_version}, newer than the nexus you are running (v{_VERSION}): run "
                + ("nexus update" if channel.is_prerelease(manifest.nexus_version) == channel.is_prerelease(_VERSION)
                   else ("nexus channel v4" if channel.is_prerelease(manifest.nexus_version) else "nexus update"))))
        elif channel.is_newer(_VERSION, manifest.nexus_version):
            table.add_row("Project synced by", warn(f"v{manifest.nexus_version} — run nexus sync to bring it to v{_VERSION}"))
        else:
            table.add_row("Project synced by", ok(f"v{manifest.nexus_version}"))
    for problem in manifest.problems:
        table.add_row("Project manifest", warn(problem))

    uv_path = shutil.which("uv")
    uv_ver = ""
    if uv_path:
        try:
            uv_ver = subprocess.run([uv_path, "--version"], capture_output=True, text=True, timeout=5, encoding="utf-8", errors="replace").stdout.split()[1]
        except Exception:
            uv_ver = "?"
    env = f"Python {sys.version.split()[0]}" + (f", uv {uv_ver}" if uv_path else ", uv not found")
    table.add_row("Environment", ok(env) if sys.version_info >= (3, 10) else fail(env + " — nexus needs Python 3.10+"))

    # ── Tool ─────────────────────────────────────────────────────────────────
    has_claude_bin = bool(shutil.which("claude"))
    has_opencode_bin = bool(shutil.which("opencode"))
    has_codex_bin = bool(shutil.which("codex"))
    table.add_row("Claude Code", ok("installed") if has_claude_bin else warn("not found — install: npm install -g @anthropic-ai/claude-code"))
    opencode_major = _opencode_major()  # None when not installed or unparseable
    opencode_label = f"installed (v{opencode_major})" if opencode_major is not None else "installed"
    table.add_row("OpenCode", ok(opencode_label) if has_opencode_bin else warn(f"not found — install: {_TOOL_CHECK['opencode']['install']}"))
    table.add_row("Codex", ok("installed") if has_codex_bin else warn("not found — install: npm install -g @openai/codex"))
    from tools.epav import judgment
    table.add_row("TypeSafe", ok("on — TYPESAFE_API_KEY is set in this shell (MCP tools see it when your AI tool is started from here)")
                  if judgment.enabled() else ok("off — built-in rules (optional: export TYPESAFE_API_KEY=<your key>)"))

    # ── Project ──────────────────────────────────────────────────────────────
    has_claude_dir = (root / ".claude").is_dir()
    has_opencode_dir = (root / ".opencode").is_dir()
    has_codex_dir = (root / ".codex").is_dir()
    initialized = has_claude_dir or has_opencode_dir or has_codex_dir
    tools_found = ['claude' if has_claude_dir else '', 'opencode' if has_opencode_dir else '', 'codex' if has_codex_dir else '']
    table.add_row(
        "nexus initialized",
        ok(f"yes ({', '.join(filter(None, tools_found))})")
        if initialized else fail("no — run nexus init")
    )

    # MCP config — Claude Code
    if has_claude_dir:
        mcp_path = root / ".mcp.json"
        if not mcp_path.exists():
            table.add_row(".mcp.json", fail("missing"))
        else:
            try:
                mcp_data = json.loads(mcp_path.read_text(encoding="utf-8-sig"))
                if "nexus" in mcp_data.get("mcpServers", {}):
                    problem = _mcp_source_problem(mcp_data["mcpServers"]["nexus"].get("args", []), releases)
                    table.add_row(".mcp.json", fail(f"nexus entry present, but {problem}") if problem else ok("nexus entry present"))
                else:
                    table.add_row(".mcp.json", warn("exists but no nexus entry"))
            except Exception:
                table.add_row(".mcp.json", warn("invalid JSON"))

    # MCP config — OpenCode
    if has_opencode_dir:
        oc_json = root / "opencode.json"
        if not oc_json.exists():
            table.add_row("opencode.json", fail("missing"))
        else:
            try:
                oc_data = json.loads(oc_json.read_text(encoding="utf-8-sig"))
                oc_mcp = oc_data.get("mcp", {})
                oc_servers = oc_mcp.get("servers")  # v2 shape: mcp.servers; v1 shape: flat mcp
                if "nexus-mcp" in oc_mcp or (isinstance(oc_servers, dict) and "nexus-mcp" in oc_servers):
                    table.add_row("opencode.json", ok("nexus entry present"))
                else:
                    table.add_row("opencode.json", warn("exists but no nexus-mcp entry"))
                table.add_row("Git steps ask first (OpenCode)", ok("on — OpenCode asks before git commit, git push, gh pr create/review/comment")
                              if _opencode_asks_first(oc_data) else warn("off — run nexus sync"))
            except Exception:
                table.add_row("opencode.json", warn("invalid JSON"))

        # graphify plugin — judged from what's on disk, against the installed OpenCode major
        has_plugin_v1 = (root / _OPENCODE_PLUGIN_V1).exists()
        has_plugin_v2 = (root / _OPENCODE_PLUGIN_V2).exists()
        if opencode_major is not None and opencode_major >= 2:
            if has_plugin_v1 and not has_plugin_v2:
                table.add_row("graphify plugin (OpenCode)", warn(f"{_OPENCODE_PLUGIN_V1} is a v1 plugin — OpenCode v2 doesn't run it, run nexus sync"))
            elif has_plugin_v1:
                table.add_row("graphify plugin (OpenCode)", warn(f"legacy {_OPENCODE_PLUGIN_V1} is ignored by OpenCode v2 (it logs a warning at startup) — safe to delete"))
            elif has_plugin_v2:
                table.add_row("graphify plugin (OpenCode)", ok("present (v2)"))
        elif opencode_major is not None:
            if has_plugin_v2 and not has_plugin_v1:
                table.add_row("graphify plugin (OpenCode)", warn(f"{_OPENCODE_PLUGIN_V2} is a v2 plugin — OpenCode v{opencode_major} doesn't run it, run nexus sync"))
            elif has_plugin_v1:
                table.add_row("graphify plugin (OpenCode)", ok("present (v1)"))
        elif has_plugin_v1 or has_plugin_v2:
            table.add_row("graphify plugin (OpenCode)", ok("present"))

    # MCP config — Codex (text check: no tomllib on Python 3.10)
    if has_codex_dir:
        codex_config = root / ".codex" / "config.toml"
        if not codex_config.exists():
            table.add_row(".codex/config.toml", fail("missing"))
        elif "[mcp_servers.nexus]" in codex_config.read_text(encoding="utf-8"):
            table.add_row(".codex/config.toml", ok("nexus entry present"))
        else:
            table.add_row(".codex/config.toml", warn("exists but no [mcp_servers.nexus] entry"))
        table.add_row("Git steps ask first (Codex)", ok(f"on — {_CODEX_RULES_REL} (Codex loads it once you trust the project; restart Codex after a change)")
                      if (root / _CODEX_RULES_REL).is_file() else warn("off — run nexus sync"))

    # ── Commit check (commitizen) ────────────────────────────────────────────
    cfg = root / _PRE_COMMIT_CONFIG
    if not cfg.is_file():
        table.add_row("Commit check", warn(f"no {_PRE_COMMIT_CONFIG} — run nexus sync --add-missing"))
    elif "commitizen" not in cfg.read_text(encoding="utf-8", errors="ignore"):
        table.add_row("Commit check", warn(f"{_PRE_COMMIT_CONFIG} has no commitizen entry — commit messages aren't checked"))
    elif not (root / ".git").exists():
        table.add_row("Commit check", warn("not a git repository yet"))
    else:
        state, detail = _commit_hook_state(root, run_hook=True)
        if state == "ok":
            table.add_row("Commit check", ok("on in this clone (commitizen; formatter/linter hooks run too)"
                                             + (f" — runs pre-commit {detail}" if detail else "")))
        elif state == "broken":
            table.add_row("Commit check", fail(f"broken in this clone: {detail} — every git commit fails"
                                               + ("" if "rejects a valid message" in detail else "; run nexus sync")))
        else:
            table.add_row("Commit check", warn("not installed in this clone — run nexus sync"))

    # ── Skills & Agents ──────────────────────────────────────────────────────
    role = manifest.role or "developer"
    role_skills, role_agents = _role_skills(role), _role_agents(role)
    if role in ("devops", "data"):
        table.add_row("Role", ok(f"{role} — every command; checks in AGENTS.md → ## Commands"))
    elif role != "developer":
        table.add_row("Role", ok(f"{role} — {', '.join(Path(s).stem for s in role_skills)}"))
    if has_claude_dir:
        cmd_dir = root / ".claude" / "commands"
        present = [f for f in role_skills if (cmd_dir / f).exists()]
        missing = len(role_skills) - len(present)
        if missing == 0:
            table.add_row("Built-in skills (Claude)", ok(f"all {len(role_skills)} present"))
        else:
            table.add_row("Built-in skills (Claude)", warn(f"{missing} missing — run nexus sync"))

        shadows = _global_shadows(role_skills)
        table.add_row("Global command copies", ok("none — the project's commands run") if not shadows else warn(
            f"{_shadow_summary(shadows)} — can run instead of this project's commands; move them aside"))

        settings_path = root / ".claude" / "settings.json"
        try:
            ask_rules = json.loads(settings_path.read_text(encoding="utf-8-sig")).get("permissions", {}).get("ask", []) if settings_path.is_file() else []
        except Exception:
            ask_rules = []
        missing_ask = [r for r in _GIT_ASK_RULES if r not in ask_rules]
        table.add_row("Git steps ask first", ok("on — Claude Code asks before git commit, git push, gh pr create/review/comment")
                      if not missing_ask else warn("off — run nexus sync"))

        ag_dir = root / ".claude" / "agents"
        present_ag = [f for f in role_agents if (ag_dir / f).exists()]
        missing_ag = len(role_agents) - len(present_ag)
        if missing_ag == 0:
            table.add_row("Built-in agents (Claude)", ok(f"all {len(role_agents)} present" if role_agents else f"none needed ({role} role)"))
        else:
            table.add_row("Built-in agents (Claude)", warn(f"{missing_ag} missing — run nexus sync"))

    if has_opencode_dir:
        oc_cmd_dir = root / ".opencode" / "commands"
        present_oc = [f for f in role_skills if (oc_cmd_dir / f).exists()]
        missing_oc = len(role_skills) - len(present_oc)
        if missing_oc == 0:
            table.add_row("Built-in skills (OpenCode)", ok(f"all {len(role_skills)} present"))
        else:
            table.add_row("Built-in skills (OpenCode)", warn(f"{missing_oc} missing — run nexus sync"))

        oc_ag_dir = root / ".opencode" / "agents"
        present_oc_ag = [f for f in role_agents if (oc_ag_dir / f).exists()]
        missing_oc_ag = len(role_agents) - len(present_oc_ag)
        if missing_oc_ag == 0:
            table.add_row("Built-in agents (OpenCode)", ok(f"all {len(role_agents)} present" if role_agents else f"none needed ({role} role)"))
        else:
            table.add_row("Built-in agents (OpenCode)", warn(f"{missing_oc_ag} missing — run nexus sync"))

    if has_codex_dir:
        cx_skills_dir = root / ".agents" / "skills"
        present_cx = [f for f in role_skills if (cx_skills_dir / Path(f).stem / "SKILL.md").exists()]
        missing_cx = len(role_skills) - len(present_cx)
        if missing_cx == 0:
            table.add_row("Built-in skills (Codex)", ok(f"all {len(role_skills)} present"))
        else:
            table.add_row("Built-in skills (Codex)", warn(f"{missing_cx} missing — run nexus sync"))

        cx_ag_dir = root / ".codex" / "agents"
        present_cx_ag = [f for f in role_agents if (cx_ag_dir / f"{Path(f).stem}.toml").exists()]
        missing_cx_ag = len(role_agents) - len(present_cx_ag)
        if missing_cx_ag == 0:
            table.add_row("Built-in agents (Codex)", ok(f"all {len(role_agents)} present" if role_agents else f"none needed ({role} role)"))
        else:
            table.add_row("Built-in agents (Codex)", warn(f"{missing_cx_ag} missing — run nexus sync"))

    # ── Knowledge ────────────────────────────────────────────────────────────
    missing_dirs = [d for d in _KNOWLEDGE_DIRS if not (root / d).is_dir()]
    if not missing_dirs:
        table.add_row("Knowledge dirs", ok(f"all {len(_KNOWLEDGE_DIRS)} present"))
    else:
        table.add_row("Knowledge dirs", warn(f"missing: {', '.join(missing_dirs)}"))

    missing_docs = [d for d in _DOCS_DIRS if not (root / d).is_dir()]
    if not missing_docs:
        table.add_row("Docs dirs", ok(f"all {len(_DOCS_DIRS)} present"))
    else:
        table.add_row("Docs dirs", warn(f"missing: {', '.join(missing_docs)} — run nexus init"))

    # ── Knowledge graph backends ────────────────────────────────────────────
    if role not in _CODE_ROLES:   # product / architect / designer: no code, no graph (by design)
        table.add_row("Knowledge graph", ok(f"not used ({role} role — no code to graph)"))
    else:
        has_graphify = graph_backend.backend_installed("graphify")
        table.add_row("graphify", ok("installed") if has_graphify else warn("not installed — uv tool install graphifyy"))

        has_codegraph = graph_backend.backend_installed("codegraph")
        table.add_row("codegraph", ok("installed") if has_codegraph else warn("not installed — npm i -g @colbymchenry/codegraph"))

        graphify_built = graph_backend.graph_exists("graphify", root)
        codegraph_built = graph_backend.graph_exists("codegraph", root)
        override = graph_backend.get_override()
        active = graph_backend.detect_backend(root)

        if graphify_built and codegraph_built:
            if override in graph_backend.BACKEND_NAMES and graph_backend.graph_exists(override, root):
                reason = f"forced via {graph_backend.ENV_VAR}={override}"
            else:
                reason = "graphify wins ties by default"
            table.add_row("Knowledge graph", warn(f"both graphify and codegraph graphs present — using {active} ({reason})"))
        elif graphify_built or codegraph_built:
            built = "graphify" if graphify_built else "codegraph"
            output = "graphify-out/graph.json" if built == "graphify" else ".codegraph/codegraph.db"
            table.add_row("Knowledge graph", ok(f"{output} exists ({built})"))
        else:
            table.add_row("Knowledge graph", warn("not built — run: graphify . (or codegraph init)"))

        if override and (override not in graph_backend.BACKEND_NAMES or not graph_backend.graph_exists(override, root)):
            table.add_row(
                graph_backend.ENV_VAR,
                warn(f"set to '{override}' but its graph isn't built — ignoring override, run the matching init/build command"),
            )

        if graph_backend.has_graphify_hook(root) and codegraph_built and active == "codegraph":
            table.add_row("Stale hook", warn("graphify PostToolUse hook present but codegraph is the active backend — harmless no-op, remove manually if unwanted"))

    console.print()
    console.print("  [dim]Some tools below are alternatives, not companions (e.g. graphify vs codegraph) — nexus flags conflicts here when both are present.[/dim]")
    console.print()
    console.print(table)
    console.print()

    if has_failure:
        raise typer.Exit(1)


# ── uninstall ─────────────────────────────────────────────────────────────────
# Removes what nexus set up in THIS checkout (the per-person tool folders and nexus's keys in merged configs).
# Files the team shares through git (docs/, .gitignore, .pre-commit-config.yaml, AGENTS.md, the guides) and
# anything on the computer (the CLI, uv's cache, ~/.claude copies) are listed with the command to remove them.

def _drop_empty(container: dict, key: str) -> None:
    if key in container and not container[key]:
        del container[key]


def _strip_hook(data: dict, entry: dict) -> bool:
    """Remove nexus's exact PostToolUse entry. True if it was there."""
    hooks = data.get("hooks")
    post = hooks.get("PostToolUse") if isinstance(hooks, dict) else None
    if not isinstance(post, list) or entry not in post:
        return False
    post.remove(entry)
    _drop_empty(hooks, "PostToolUse")
    _drop_empty(data, "hooks")
    return True


def _strip_mcp_json(data: dict) -> list[str]:
    servers = data.get("mcpServers")
    if not isinstance(servers, dict) or "nexus" not in servers:
        return []
    del servers["nexus"]
    _drop_empty(data, "mcpServers")
    return ["the nexus MCP server"]


def _strip_claude_settings(data: dict) -> list[str]:
    changes = []
    enabled = data.get("enabledMcpjsonServers")
    if isinstance(enabled, list) and "nexus" in enabled:
        enabled.remove("nexus")
        _drop_empty(data, "enabledMcpjsonServers")
        changes.append("the nexus MCP server approval")
    perms = data.get("permissions")
    if isinstance(perms, dict):
        allow = perms.get("allow")
        if isinstance(allow, list) and any(a in ("mcp__nexus__*", "mcp__nexus") for a in allow):
            perms["allow"] = [a for a in allow if a not in ("mcp__nexus__*", "mcp__nexus")]
            _drop_empty(perms, "allow")
            changes.append("the permission for nexus's MCP tools")
        ask = perms.get("ask")
        if isinstance(ask, list) and any(r in ask for r in _GIT_ASK_RULES):
            perms["ask"] = [r for r in ask if r not in _GIT_ASK_RULES]
            _drop_empty(perms, "ask")
            changes.append("the ask-first rules for git commit, git push and gh pr")
        _drop_empty(data, "permissions")
    if _strip_hook(data, _CLAUDE_SETTINGS["hooks"]["PostToolUse"][0]):
        changes.append("the graphify auto-update hook")
    return changes


def _strip_opencode_json(data: dict) -> list[str]:
    changes = []
    mcp = data.get("mcp")
    if isinstance(mcp, dict):
        servers = mcp.get("servers")
        target = servers if isinstance(servers, dict) and "type" not in servers else mcp
        if "nexus-mcp" in target:
            del target["nexus-mcp"]
            changes.append("the nexus MCP server")
        if target is servers:
            _drop_empty(mcp, "servers")
        _drop_empty(data, "mcp")
    perm = data.get("permission")
    bash = perm.get("bash") if isinstance(perm, dict) else None
    if isinstance(bash, dict) and any(bash.get(c) == "ask" for c in _GIT_ASK_COMMANDS):
        for c in _GIT_ASK_COMMANDS:
            if bash.get(c) == "ask":
                del bash[c]
        _drop_empty(perm, "bash")
        _drop_empty(data, "permission")
        changes.append("the ask-first rules for git commit, git push and gh pr")
    rules = data.get("permissions")
    if isinstance(rules, list):
        ours = [r for r in rules if isinstance(r, dict) and r.get("action") == "shell"
                and r.get("resource") in _GIT_ASK_COMMANDS and r.get("effect") == "ask"]
        if ours:
            data["permissions"] = [r for r in rules if r not in ours]
            _drop_empty(data, "permissions")
            changes.append("the ask-first rules for git commit, git push and gh pr")
    return changes


def _strip_codex_hooks(data: dict) -> list[str]:
    return ["the graphify auto-update hook"] if _strip_hook(data, _CODEX_HOOKS["hooks"]["PostToolUse"][0]) else []


_TOML_TABLE = re.compile(r"^\s*\[\[?\s*([^\]]+?)\s*\]\]?\s*(#.*)?$")


def _strip_codex_toml(text: str) -> tuple[str, list[str]]:
    """Drop the [mcp_servers.nexus] table (and any sub-table of it) from .codex/config.toml, text-level."""
    out, skip, found = [], False, False
    for line in text.splitlines(keepends=True):
        m = _TOML_TABLE.match(line)
        if m:
            name = m.group(1).replace('"', "").replace(" ", "")
            skip = name == "mcp_servers.nexus" or name.startswith("mcp_servers.nexus.")
            found = found or skip
        if not skip:
            out.append(line)
    new = re.sub(r"\n{3,}", "\n\n", "".join(out)).strip("\n")
    return (new + "\n" if new else ""), (["the nexus MCP server"] if found else [])


def _commit_hooks_present(root: Path) -> list[str]:
    """This clone's git hooks that run pre-commit (as `nexus init` installs them)."""
    out = []
    for hook in _hook_paths(root) or []:
        try:
            if hook.is_file() and "pre-commit" in hook.read_text(encoding="utf-8", errors="ignore"):
                out.append(hook.name)
        except OSError:
            pass
    return out


def _nexus_added_ignores(path: Path) -> list[str]:
    """Lines under the '# added by nexus' markers in a .gitignore (or the whole file if nexus created it)."""
    if not path.is_file():
        return []
    lines, out, ours = path.read_text(encoding="utf-8", errors="ignore").splitlines(), [], False
    for line in lines:
        if line.strip() == "# added by nexus":
            ours = True
            continue
        if not line.strip() or line.lstrip().startswith("#"):
            ours = ours and bool(line.strip())
            continue
        if ours:
            out.append(line.strip())
    if not out:   # a .gitignore nexus created holds only its own lines, with no marker
        known = {_pattern_key(d) for dirs in _TOOL_DIRS.values() for d in dirs} | {"graphify-out"}
        plain = [l.strip() for l in lines if l.strip() and not l.lstrip().startswith("#")]
        if plain and all(_pattern_key(l) in known for l in plain):
            out = plain
    return out


def _uninstall_plan(root: Path) -> dict:
    """Everything `nexus uninstall` would do in root, and everything it leaves. Changes nothing."""
    old = channel.load_manifest(root)
    shipped = _builtin_files(root, "developer")          # developer gets every command and agent
    remove, edited = [], []
    for rel in sorted(set(old.files) | set(shipped)):
        p = root / rel
        if not p.is_file():
            continue
        try:
            text = p.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            edited.append(rel)
            continue
        if (rel in old.files and channel.sha(text) == old.files[rel]) or shipped.get(rel) == text:
            remove.append(rel)
        else:
            edited.append(rel)

    configs = []   # (rel, new text or None to delete the file, what is removed)
    for rel, strip in ((".mcp.json", _strip_mcp_json), (".claude/settings.json", _strip_claude_settings),
                       ("opencode.json", _strip_opencode_json), (".codex/hooks.json", _strip_codex_hooks)):
        p = root / rel
        if not p.is_file():
            continue
        try:
            data = json.loads(p.read_text(encoding="utf-8-sig"))
        except Exception:
            data = None
        if not isinstance(data, dict):
            if _has_mcp_entry(p) or "nexus" in p.read_text(encoding="utf-8", errors="ignore"):
                configs.append((rel, "", ["UNREADABLE"]))
            continue
        changes = strip(data)
        if changes:
            empty = not data or set(data) <= {"$schema"}
            configs.append((rel, None if empty else json.dumps(data, indent=2) + "\n", changes))
    toml = root / ".codex" / "config.toml"
    if toml.is_file():
        new, changes = _strip_codex_toml(toml.read_text(encoding="utf-8"))
        if changes:
            configs.append((".codex/config.toml", new or None, changes))

    backups = root / channel.BACKUP_DIR
    backup_files = sorted(Path(f.relative_to(root)).as_posix() for f in backups.rglob("*") if f.is_file()) if backups.is_dir() else []
    nexus_dir = root / ".nexus"
    bookkeeping = [Path(f.relative_to(root)).as_posix() for f in (nexus_dir / "manifest.json", nexus_dir / ".gitignore") if f.is_file()]

    tool_dirs = sorted({d for dirs in _TOOL_DIRS.values() for d in dirs if (root / d).is_dir()})
    tracked = [d for d in tool_dirs if any(r.startswith(d) for r in remove) and _tracked_in_git(root, d)]

    guides_same, guides_edited = [], []
    for rel, name in _GUIDES.items():
        p, src = root / rel, _TEMPLATES_SRC / name
        if p.is_file() and src.is_file():
            (guides_same if p.read_text(encoding="utf-8", errors="ignore") == src.read_text(encoding="utf-8") else guides_edited).append(rel)

    def no_files(d: str) -> bool:
        return (root / d).is_dir() and not any(f.is_file() or f.is_symlink() for f in (root / d).rglob("*"))
    candidates = [d for d in ["knowledge", "knowledge/prompts", *_KNOWLEDGE_DIRS, "docs", *_DOCS_DIRS] if no_files(d)]
    empty_dirs = [d for d in candidates if not any(d.startswith(c + "/") for c in candidates)]   # the top one covers its children

    return {"role": old.role, "version": old.nexus_version, "remove": remove, "edited": edited, "configs": configs,
            "bookkeeping": bookkeeping, "backups": backup_files, "tracked": tracked, "guides_same": guides_same,
            "guides_edited": guides_edited, "empty_dirs": empty_dirs}


def _uninstall_leftovers(root: Path, plan: dict) -> list[tuple[str, list[str]]]:
    """(what, [how to remove it / why it was left]) for everything nexus put here that uninstall doesn't delete."""
    out: list[tuple[str, list[str]]] = []
    unreadable = [rel for rel, _, ch in plan["configs"] if ch == ["UNREADABLE"]]
    for rel in unreadable:
        out.append((rel, [f"not valid JSON, so nexus didn't touch it — open it and delete the nexus entry by hand"]))
    for rel in plan["edited"]:
        out.append((rel, ["a nexus command, agent or rule you (or a nexus 3 upgrade) changed — kept so your edits aren't lost",
                          f"delete it if you don't use it: rm {rel}"]))
    if plan["backups"]:
        out.append((".nexus/backup/", [f"{len(plan['backups'])} earlier copies of commands nexus sync replaced (your edits may be in them)",
                                       "look through them, then: rm -rf .nexus"]))
    ignored = _nexus_added_ignores(root / ".gitignore")
    if ignored:
        out.append((".gitignore", [f"nexus added: {', '.join(ignored)} (under '# added by nexus')",
                                   "shared with the team through git; harmless to keep. Remove those lines only if the whole team stops using nexus"]))
    if (root / ".graphifyignore").is_file():
        out.append((".graphifyignore", ["nexus wrote it for graphify. Keep it while you use graphify; otherwise: rm .graphifyignore"]))
    if (root / "graphify-out").is_dir():
        out.append(("graphify-out/", ["the knowledge graph graphify built. graphify itself is a separate tool and stays installed",
                                      "if you no longer want it: rm -rf graphify-out"]))
    pre_commit = root / _PRE_COMMIT_CONFIG
    if pre_commit.is_file() and "commitizen" in pre_commit.read_text(encoding="utf-8", errors="ignore"):
        out.append((_PRE_COMMIT_CONFIG, ["the commit-message check (commitizen) nexus added; /scaffold may have added the formatter and linter to it",
                                         "shared with the team through git — remove it only if the whole team agrees: git rm .pre-commit-config.yaml"]))
    hooks = _commit_hooks_present(root)
    if hooks:
        out.append((f"git hooks in this clone ({', '.join(hooks)})", [
            "installed by nexus init; they still check every commit message and run the checks in .pre-commit-config.yaml",
            "to stop them in this clone: uvx pre-commit uninstall -t pre-commit -t commit-msg"]))
    for rel in plan["guides_same"]:
        out.append((rel, ["nexus's template, unchanged. Shared through git — delete it only if the team stops using nexus: git rm " + rel]))
    for rel in plan["guides_edited"]:
        out.append((rel, ["started from nexus's template and edited by your team — keep it unless you're sure: git rm " + rel]))
    agents = root / "AGENTS.md"
    if agents.is_file() and "## Commands" in agents.read_text(encoding="utf-8", errors="ignore"):
        out.append(("AGENTS.md", ["its ## Commands section may have been written by nexus init or /scaffold. Other AI tools read this file too",
                                  "it's your project's file now — edit or remove it yourself"]))
    leftover_docs = [d for d in _DOCS_DIRS if (root / d).is_dir() and d not in plan["empty_dirs"]]
    knowledge = root / "knowledge"
    if leftover_docs or (knowledge.is_dir() and "knowledge" not in plan["empty_dirs"]):
        out.append(("docs/ and knowledge/", ["your team's work (requirements, architecture, designs, task CSVs, rules) — never removed by nexus"]))
    return out


def _machine_leftovers(root: Path) -> list[tuple[str, list[str]]]:
    """What stays on this computer after a project uninstall."""
    shadows = _global_shadows(_BUILTIN_SKILLS)
    # PyPI's newest stable has no uninstall until 4.0.0 is out, so a pre-release names the git branch (measured 2026-12-06)
    later = ("uvx --from 'git+https://github.com/rcdelacruz/nexus-dev-toolkit@v4-preview' nexus uninstall"
             if channel.is_prerelease(_VERSION) else "uvx --from nexus-dev-toolkit nexus uninstall")
    out = [
        ("other projects", ["nexus uninstall works on one checkout at a time. Run it in every other project before removing the CLI",
                            f"(once the CLI is gone: {later})"]),
        ("the nexus CLI", ["installed with uv:   uv tool uninstall nexus-dev-toolkit",
                           "installed with pip:  pip uninstall nexus-dev-toolkit",
                           "the nexus4 preview alias: delete the `alias nexus4=…` line from ~/.zshrc or ~/.bashrc, then open a new terminal"]),
        ("uv's cache", ["the MCP server ran through uvx, which keeps nexus in uv's cache. uv cache clean nexus-dev-toolkit removes nexus's own package;",
                        "the packages it depends on stay in uv's shared cache, which other tools use — uv cache prune removes the unused ones"]),
    ]
    if shadows:
        out.append(("~/.claude copies", [f"{_shadow_summary(shadows)} — same names as nexus commands. nexus never writes there:",
                                         "they were copied in by hand. Check they aren't your own, then delete them"]))
    if os.environ.get("TYPESAFE_API_KEY"):
        out.append(("TYPESAFE_API_KEY", ["set in your environment for nexus's TypeSafe checks — remove its export line from your shell profile if nothing else uses it"]))
    out.append(("not touched", ["Claude Code, OpenCode, Codex, uv, graphify and codegraph — separate tools nexus may have offered to install"]))
    return out


def _print_leftovers(title: str, items: list[tuple[str, list[str]]]) -> None:
    if not items:
        return
    console.print(f"  [bold]{title}[/bold]")
    for what, lines in items:
        console.print(f"  [yellow]·[/yellow]  [bold]{escape(what)}[/bold]")
        for line in lines:
            console.print(f"       {escape(line)}")
    console.print()


@app.command()
def uninstall(
    project_dir: str = typer.Argument(".", help="Project directory to remove nexus from"),
    yes: bool = typer.Option(False, "--yes", "-y", help="Don't ask before removing."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Only show what would be removed and what you'd delete by hand."),
) -> None:
    """Remove nexus from this checkout: its unedited commands and agents, its MCP server and hooks, .nexus/.
    Lists everything it leaves (team files, edited commands, the CLI itself) with the command to remove each."""
    root = Path(project_dir).resolve()
    if not root.is_dir():
        console.print(f"  [red]✗[/red]  {escape(str(root))} is not a directory")
        raise typer.Exit(1)
    plan = _uninstall_plan(root)
    configs = [c for c in plan["configs"] if c[2] != ["UNREADABLE"]]
    to_do = plan["remove"] or configs or plan["bookkeeping"] or plan["empty_dirs"]
    leftovers = _uninstall_leftovers(root, plan)

    console.print(f"\n  [cyan]▶[/cyan]  nexus uninstall in [bold]{escape(str(root))}[/bold]"
                  + (f" (set up by nexus {plan['version']}, role {plan['role']})" if plan["version"] else "") + "\n")
    if not to_do:
        console.print("  [yellow]·[/yellow]  Nothing of nexus to remove in this checkout\n")
        _print_leftovers("Left here — delete by hand if you want them gone", leftovers)
        _print_leftovers("On this computer", _machine_leftovers(root))
        return

    if plan["remove"]:
        console.print(f"  [bold]Delete — {len(plan['remove'])} files nexus wrote, unchanged since[/bold]")
        for rel in plan["remove"]:
            console.print(f"  [red]-[/red]  {escape(rel)}")
        console.print()
    if configs:
        console.print("  [bold]Edit — remove only nexus's entries; everything else in these files stays[/bold]")
        for rel, new, changes in configs:
            tail = " — the file is then empty, so it is deleted" if new is None else ""
            console.print(f"  [yellow]~[/yellow]  {escape(rel)}: {escape(', '.join(changes))}{escape(tail)}")
        console.print()
    if plan["bookkeeping"] or plan["empty_dirs"]:
        console.print("  [bold]Also[/bold]")
        for rel in plan["bookkeeping"]:
            console.print(f"  [red]-[/red]  {escape(rel)} (nexus's record of this checkout)")
        for d in plan["empty_dirs"]:
            console.print(f"  [red]-[/red]  {escape(d)}/ (empty folder nexus created)")
        console.print()

    warnings = []
    for d in plan["tracked"]:
        warnings.append(f"{d} is committed in this repository: the deletions show in git status. Committing them removes "
                        f"these commands for every teammate who pulls — don't commit them unless the whole team is leaving nexus")
    asking = [name for name, gone in (
        ("Claude Code", any(rel == ".claude/settings.json" and "ask-first" in ", ".join(ch) for rel, _, ch in configs)),
        ("OpenCode", any(rel == "opencode.json" and "ask-first" in ", ".join(ch) for rel, _, ch in configs)),
        ("Codex", _CODEX_RULES_REL in plan["remove"])) if gone]
    if asking:
        warnings.append(f"{' and '.join(asking)} will no longer ask before git commit, git push or gh pr in this checkout — "
                        "nexus added that review step; add the rules back yourself if you want to keep it")
    if any("MCP server" in ", ".join(ch) for _, _, ch in configs):
        warnings.append("restart Claude Code / OpenCode / Codex in this project: a running session keeps the nexus MCP server until then")
    if plan["edited"]:
        warnings.append(f"{len(plan['edited'])} nexus file(s) you changed are kept — listed below")
    for w in warnings:
        console.print(f"  [yellow]⚠[/yellow]  {escape(w)}")
    if warnings:
        console.print()

    if dry_run:
        _print_leftovers("Left here — delete by hand if you want them gone", leftovers)
        _print_leftovers("On this computer", _machine_leftovers(root))
        console.print("  [dim]Dry run — nothing changed.[/dim]\n")
        return
    if not yes:
        if not sys.stdin.isatty():
            console.print("  [yellow]·[/yellow]  Nothing changed — not a terminal, so nexus can't ask. Run [bold]nexus uninstall --yes[/bold] to remove the above.\n")
            raise typer.Exit(1)
        if console.input(f"  Remove the above? {escape('[y/N]')} ").strip().lower() != "y":
            console.print("  [dim]Nothing changed.[/dim]\n")
            return
        console.print()

    for rel in plan["remove"]:
        p = root / rel
        p.unlink(missing_ok=True)
        parent = p.parent
        while parent != root and parent.is_dir() and not any(parent.iterdir()):
            parent.rmdir()
            parent = parent.parent
    for rel, new, _ in configs:
        p = root / rel
        if new is None:
            p.unlink(missing_ok=True)
            if p.parent != root and p.parent.is_dir() and not any(p.parent.iterdir()):
                p.parent.rmdir()
        else:
            p.write_text(new, encoding="utf-8", newline="\n")
    for rel in plan["bookkeeping"]:
        (root / rel).unlink(missing_ok=True)
    nexus_dir = root / ".nexus"
    if nexus_dir.is_dir() and not any(f.is_file() for f in nexus_dir.rglob("*")):
        shutil.rmtree(nexus_dir)
    for d in plan["empty_dirs"]:
        p = root / d
        if p.is_dir() and not any(f.is_file() or f.is_symlink() for f in p.rglob("*")):
            shutil.rmtree(p)

    removed = len(plan["remove"]) + len(plan["bookkeeping"])
    console.print(f"  [green]✓[/green]  Removed {removed} files and nexus's entries from {len(configs)} config file(s)\n")
    _print_leftovers("Left here — delete by hand if you want them gone", leftovers)
    _print_leftovers("On this computer", _machine_leftovers(root))


# ── skill subcommands ─────────────────────────────────────────────────────────

_SKILL_TEMPLATE = """\
# /{name}

**{name}** — describe what this skill does.

## When to use

Describe the trigger or context.

## Steps

### 1 — First step

What to do.

### 2 — Second step

What to do next.

### 3 — Output

What the AI should produce when done.
"""


@skill_app.command("add")
def skill_add(
    name: str = typer.Argument(..., help="Skill name (e.g. 'code-review')"),
    project_dir: str = typer.Option(".", "--dir", "-d"),
) -> None:
    """Create a new skill in .claude/commands/."""
    root = Path(project_dir).resolve()
    dest = root / ".claude" / "commands" / f"{name}.md"
    dest.parent.mkdir(parents=True, exist_ok=True)

    if dest.exists():
        console.print(f"  [yellow]·[/yellow]  .claude/commands/{name}.md already exists")
        return

    dest.write_text(_SKILL_TEMPLATE.format(name=name), encoding="utf-8", newline="\n")
    console.print(f"  [green]✓[/green]  Created .claude/commands/{name}.md")
    console.print(f"  [dim]Edit it and type [cyan]/{name}[/cyan] in Claude Code.[/dim]")


@skill_app.command("list")
def skill_list(
    project_dir: str = typer.Option(".", "--dir", "-d"),
) -> None:
    """List all skills in .claude/commands/."""
    root = Path(project_dir).resolve()
    commands_dir = root / ".claude" / "commands"

    if not commands_dir.exists():
        console.print("  [yellow]·[/yellow]  No .claude/commands/ found. Run [cyan]nexus init[/cyan] first.")
        return

    skills = sorted(commands_dir.glob("*.md"))
    if not skills:
        console.print("  [yellow]·[/yellow]  No skills yet. Run [cyan]nexus skill add <name>[/cyan]")
        return

    table = Table(show_header=True, header_style="dim")
    table.add_column("Skill", style="cyan")
    table.add_column("Source")

    builtins = set(_BUILTIN_SKILLS)
    for s in skills:
        source = "built-in" if s.name in builtins else "custom"
        table.add_row(f"/{s.stem}", source)

    console.print(table)


# ── rule subcommands ──────────────────────────────────────────────────────────

_RULE_TEMPLATE = """\
# {name}

_Project rule — read by AI tools via AGENTS.md._

## Rules

- Rule one
- Rule two
- Rule three

## Rationale

Why these rules exist.
"""


@rule_app.command("add")
def rule_add(
    name: str = typer.Argument(..., help="Rule name (e.g. 'api-standards')"),
    project_dir: str = typer.Option(".", "--dir", "-d"),
) -> None:
    """Create a new rule in knowledge/rules/."""
    root = Path(project_dir).resolve()
    dest = root / "knowledge" / "rules" / f"{name}.md"
    dest.parent.mkdir(parents=True, exist_ok=True)

    if dest.exists():
        console.print(f"  [yellow]·[/yellow]  knowledge/rules/{name}.md already exists")
        return

    dest.write_text(_RULE_TEMPLATE.format(name=name), encoding="utf-8", newline="\n")
    console.print(f"  [green]✓[/green]  Created knowledge/rules/{name}.md")


@rule_app.command("list")
def rule_list(
    project_dir: str = typer.Option(".", "--dir", "-d"),
) -> None:
    """List all rules in knowledge/rules/."""
    root = Path(project_dir).resolve()
    rules_dir = root / "knowledge" / "rules"

    if not rules_dir.exists():
        console.print("  [yellow]·[/yellow]  No knowledge/rules/ found. Run [cyan]nexus init[/cyan] first.")
        return

    rules = sorted(rules_dir.glob("*.md"))
    if not rules:
        console.print("  [yellow]·[/yellow]  No rules yet. Run [cyan]nexus rule add <name>[/cyan]")
        return

    table = Table(show_header=True, header_style="dim")
    table.add_column("Rule", style="cyan")
    for r in rules:
        table.add_row(r.stem)
    console.print(table)


# ── agent subcommands ─────────────────────────────────────────────────────────

_AGENT_TEMPLATE = """\
---
name: {name}
description: Describe when Claude should spawn this agent (role, not action — e.g. "reviews X for Y")
---

# {name}

## Role

Describe what this agent does.

## Steps

### 1 — Discover context

Read CLAUDE.md, project manifest, and relevant source files.

### 2 — Perform task

What the agent should do.

### 3 — Output

What the agent should return when done.
"""


@agent_app.command("add")
def agent_add(
    name: str = typer.Argument(..., help="Agent name (e.g. 'security-reviewer')"),
    project_dir: str = typer.Option(".", "--dir", "-d"),
) -> None:
    """Create a new subagent in .claude/agents/."""
    root = Path(project_dir).resolve()
    dest = root / ".claude" / "agents" / f"{name}.md"
    dest.parent.mkdir(parents=True, exist_ok=True)

    if dest.exists():
        console.print(f"  [yellow]·[/yellow]  .claude/agents/{name}.md already exists")
        return

    dest.write_text(_AGENT_TEMPLATE.format(name=name), encoding="utf-8", newline="\n")
    console.print(f"  [green]✓[/green]  Created .claude/agents/{name}.md")
    console.print(f"  [dim]Edit the description so Claude knows when to spawn it.[/dim]")


@agent_app.command("list")
def agent_list(
    project_dir: str = typer.Option(".", "--dir", "-d"),
) -> None:
    """List all subagents in .claude/agents/."""
    root = Path(project_dir).resolve()
    agents_dir = root / ".claude" / "agents"

    if not agents_dir.exists():
        console.print("  [yellow]·[/yellow]  No .claude/agents/ found. Run [cyan]nexus init[/cyan] first.")
        return

    agents = sorted(agents_dir.glob("*.md"))
    if not agents:
        console.print("  [yellow]·[/yellow]  No agents yet. Run [cyan]nexus agent add <name>[/cyan]")
        return

    table = Table(show_header=True, header_style="dim")
    table.add_column("Agent", style="cyan")
    table.add_column("Source")

    builtins = set(_BUILTIN_AGENTS)
    for a in agents:
        source = "built-in" if a.name in builtins else "custom"
        table.add_row(a.stem, source)

    console.print(table)


def _utf8_stdio() -> None:
    """Windows writes piped output (Claude Code's shell, a file, CI) in the ANSI code page, which has no
    ✓ ✗ ▶: nexus crashed with UnicodeEncodeError. Write UTF-8 instead; a real console is already UTF-8."""
    for stream in (sys.stdout, sys.stderr):
        enc = (getattr(stream, "encoding", None) or "").lower().replace("-", "").replace("_", "")
        if enc != "utf8" and hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass


def main() -> None:
    _utf8_stdio()
    app()


if __name__ == "__main__":
    main()
