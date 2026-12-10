"""
The checks an existing repo already has, found from its files — for `nexus init --role devops|data`, and for
`--role developer` in a repo that already has an app (`has_app_code`).

/scaffold writes `AGENTS.md` → `## Commands` for a new app, but a DevOps or data repo that already exists
(OpenTofu, Kubernetes manifests, Helm charts, dbt, SQL, notebooks) has no such section, and /validate then has
nothing of its own to run. `detect()` lists the exact commands for the files it finds; nothing here runs them.
Every command only reads or builds locally: no apply, no deploy, no query against a live database.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

_SKIP_DIRS = {".git", ".terraform", "node_modules", ".venv", "venv", "__pycache__", "graphify-out", "dbt_packages",
              "target", ".ipynb_checkpoints"}


def _files(root: Path) -> list[str]:
    """Repo-relative paths: tracked files when this is a git repo (what CI sees), else a walk without tool dirs."""
    try:   # Popen, not run: the CLI's update tests stub subprocess.run, and init/sync reach this on every project
        proc = subprocess.Popen(["git", "ls-files"], cwd=root, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace")
        out, _ = proc.communicate(timeout=30)
        tracked = [line for line in out.splitlines() if line] if proc.returncode == 0 else []
        if tracked:
            return tracked
    except (OSError, subprocess.SubprocessError):
        pass
    return [p.relative_to(root).as_posix() for p in root.rglob("*")
            if p.is_file() and not _SKIP_DIRS & set(p.relative_to(root).parts)]


def _dirs_with(files: list[str], suffix: str = "", name: str = "") -> list[str]:
    hits = {Path(f).parent.as_posix() for f in files if (suffix and f.endswith(suffix)) or (name and Path(f).name == name)}
    return sorted(d for d in hits if not _SKIP_DIRS & set(Path(d).parts) and "{{" not in d)   # {{ }}: a template


# A project manifest at any depth means the app already exists: /scaffold (which builds a new one) is not for it.
_APP_MANIFESTS = {"pyproject.toml", "setup.py", "requirements.txt", "package.json", "go.mod", "Cargo.toml", "pom.xml",
                  "build.gradle", "build.gradle.kts", "Gemfile", "composer.json", "mix.exs", "pubspec.yaml", "manage.py",
                  "Package.swift"}


def has_app_code(root: Path) -> bool:
    """True when the repo already holds an application (a project manifest, or a .csproj/.sln) outside docs/ —
    measured on the CareSlot start packs: the tech lead's (docs only, before /scaffold) has none outside docs/ (its
    designer's React export has a package.json under docs/designs/), the developer's has three."""
    return any(Path(f).name in _APP_MANIFESTS or f.endswith((".csproj", ".sln")) for f in _files(root)
               if not _SKIP_DIRS & set(Path(f).parts) and Path(f).parts[0] != "docs")   # a design export's package.json is not the app


def _node_checks(root: Path) -> list[tuple[str, str]]:
    """The root package.json's own lint / type-check / test / build scripts, run with the repo's package manager."""
    import json
    try:
        scripts = json.loads((root / "package.json").read_text(encoding="utf-8-sig")).get("scripts") or {}
    except (OSError, ValueError, AttributeError):
        return []
    run = ("pnpm" if (root / "pnpm-lock.yaml").is_file() else "yarn" if (root / "yarn.lock").is_file()
           else "bun run" if (root / "bun.lockb").is_file() or (root / "bun.lock").is_file() else "npm run")
    out = []
    for label, names in (("Lint", ("lint",)), ("Type check", ("typecheck", "type-check", "check-types")),
                         ("Tests", ("test",)), ("Build", ("build",))):
        name = next((s for s in names if isinstance(scripts.get(s), str)), None)
        if name and "no test specified" not in scripts[name]:          # npm init's placeholder test script fails
            out.append((label, f"{run} {name}"))
    return out


def detect(root: Path) -> list[tuple[str, str]]:
    """(label, command) for each check this repo's files call for, in the order /validate should run them."""
    files = _files(root)
    names = {Path(f).name for f in files}
    checks: list[tuple[str, str]] = []

    if ".pre-commit-config.yaml" in names:
        checks.append(("Pre-commit hooks", "uvx pre-commit run --all-files"))

    tf_dirs = _dirs_with(files, suffix=".tf")
    if tf_dirs:
        top = Path(*Path(tf_dirs[0]).parts[:1]).as_posix() if len({Path(d).parts[0] for d in tf_dirs}) == 1 else "."
        checks.append(("OpenTofu format", f"tofu fmt -check -recursive {top}"))
        roots = [d for d in tf_dirs if "modules" not in Path(d).parts] or tf_dirs
        for d in roots:
            checks.append((f"OpenTofu validate ({d})",
                           f"tofu -chdir={d} init -backend=false -input=false >/dev/null && tofu -chdir={d} validate"))

    if _dirs_with(files, name="kustomization.yaml"):
        checks.append(("Kustomize build (every kustomization)",
                       "git ls-files '*kustomization.yaml' | grep -v '{{' | while IFS= read -r f; do "
                       "kubectl kustomize --enable-helm \"$(dirname \"$f\")\" > /dev/null "
                       "|| { echo \"FAILED: $f\"; exit 1; }; done"))

    for d in _dirs_with(files, name="Chart.yaml"):
        checks.append((f"Helm lint ({d})", f"helm lint {d}"))

    if "pyproject.toml" in names:
        py = (root / "pyproject.toml").read_text(encoding="utf-8", errors="replace") if (root / "pyproject.toml").is_file() else ""
        if "[tool.ruff" in py or re.search(r"""["']ruff\b""", py):          # configured, or a dev dependency
            checks.append(("Lint", "uv run ruff check ."))
        if any(f.startswith("tests/") or "/tests/" in f for f in files):
            checks.append(("Tests", "uv run pytest"))

    if "package.json" in names:
        checks += _node_checks(root)

    if "dbt_project.yml" in names:
        checks.append(("dbt parse (no warehouse needed)", "dbt parse"))
        checks.append(("dbt build (needs the warehouse profile — staging, never production)", "dbt build"))

    if ".sqlfluff" in names:
        checks.append(("SQL lint", "uvx sqlfluff lint ."))

    if any(f.endswith(".ipynb") for f in files):
        checks.append(("Notebooks run top to bottom",
                       "git ls-files '*.ipynb' | while IFS= read -r nb; do uv run --with nbconvert --with ipykernel "
                       "jupyter nbconvert --to notebook --execute --stdout \"$nb\" > /dev/null "
                       "|| { echo \"FAILED: $nb\"; exit 1; }; done"))
    return checks


_HEADER = "## Commands"
_NOTE = ("_Found by `nexus init` from this repo's files; /validate runs every line. They only read or build locally — "
         "the real apply goes through the pipeline. Edit freely._")


def commands_section(checks: list[tuple[str, str]]) -> str:
    return "\n".join([_HEADER, "", _NOTE, ""] + [f"- {label}: `{cmd}`" for label, cmd in checks]) + "\n"


def section_span(text: str, header: str = _HEADER) -> tuple[int, int] | None:
    """(start, end) character offsets of a `## …` section — its header line up to the next `## ` header or the
    end — or None when the text has no such section."""
    lines = text.splitlines(keepends=True)
    pos, start = 0, None
    for line in lines:
        if start is None and line.strip() == header:
            start = pos
        elif start is not None and line.startswith("## "):
            return start, pos
        pos += len(line)
    return (start, pos) if start is not None else None


def is_placeholder(section: str) -> bool:
    """True for the empty `## Commands` skeleton generate_project_rules writes (`- Lint: ` with no command) —
    nobody has filled it in, so the checks found in the repo may take its place."""
    body = [l.strip() for l in section.splitlines()[1:] if l.strip()]
    return all(l.startswith("_") or re.fullmatch(r"- [^:`]+:", l) for l in body)


def write_commands(root: Path) -> tuple[str, int] | None:
    """Add `## Commands` to AGENTS.md when it has none (creating AGENTS.md if missing), or fill the empty
    skeleton generate_project_rules writes. Never touches a section with any command in it — it belongs to
    the team. Returns (what was done, number of checks) or None."""
    checks = detect(root)
    if not checks:
        return None
    agents = root / "AGENTS.md"
    if agents.is_file():
        text = agents.read_text(encoding="utf-8", errors="replace")
        span = section_span(text)
        if span and is_placeholder(text[span[0]:span[1]]):
            agents.write_text(text[:span[0]] + commands_section(checks) + "\n" + text[span[1]:].lstrip("\n"), encoding="utf-8", newline="\n")
            return ("AGENTS.md (## Commands filled in)", len(checks))
        if span:
            return None
        agents.write_text(text.rstrip("\n") + "\n\n" + commands_section(checks), encoding="utf-8", newline="\n")
        return ("AGENTS.md (## Commands added)", len(checks))
    agents.write_text(f"# AGENTS.md\n\n> Cross-tool project rules. Every AI assistant working on this repo reads this "
                      f"file first.\n\n{commands_section(checks)}", encoding="utf-8", newline="\n")
    return ("AGENTS.md (created with ## Commands)", len(checks))
