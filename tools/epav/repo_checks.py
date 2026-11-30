"""
The checks an existing repo already has, found from its files — for `nexus init --role devops|data`.

/scaffold writes `AGENTS.md` → `## Commands` for a new app, but a DevOps or data repo that already exists
(OpenTofu, Kubernetes manifests, Helm charts, dbt, SQL, notebooks) has no such section, and /validate then has
nothing of its own to run. `detect()` lists the exact commands for the files it finds; nothing here runs them.
Every command only reads or builds locally: no apply, no deploy, no query against a live database.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

_SKIP_DIRS = {".git", ".terraform", "node_modules", ".venv", "venv", "__pycache__", "graphify-out", "dbt_packages",
              "target", ".ipynb_checkpoints"}


def _files(root: Path) -> list[str]:
    """Repo-relative paths: tracked files when this is a git repo (what CI sees), else a walk without tool dirs."""
    try:
        out = subprocess.run(["git", "ls-files"], cwd=root, capture_output=True, text=True, check=True).stdout
        tracked = [line for line in out.splitlines() if line]
        if tracked:
            return tracked
    except (OSError, subprocess.CalledProcessError):
        pass
    return [p.relative_to(root).as_posix() for p in root.rglob("*")
            if p.is_file() and not _SKIP_DIRS & set(p.relative_to(root).parts)]


def _dirs_with(files: list[str], suffix: str = "", name: str = "") -> list[str]:
    hits = {str(Path(f).parent) for f in files if (suffix and f.endswith(suffix)) or (name and Path(f).name == name)}
    return sorted(d for d in hits if not _SKIP_DIRS & set(Path(d).parts) and "{{" not in d)   # {{ }}: a template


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
        if "[tool.ruff" in py:
            checks.append(("Lint", "uv run ruff check ."))
        if any(f.startswith("tests/") or "/tests/" in f for f in files):
            checks.append(("Tests", "uv run pytest"))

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


def write_commands(root: Path) -> tuple[str, int] | None:
    """Add `## Commands` to AGENTS.md when it has none (creating AGENTS.md if missing). Never touches an
    existing section — it belongs to the team. Returns (what was done, number of checks) or None."""
    checks = detect(root)
    if not checks:
        return None
    agents = root / "AGENTS.md"
    if agents.is_file():
        text = agents.read_text(encoding="utf-8")
        if any(line.strip() == _HEADER for line in text.splitlines()):
            return None
        agents.write_text(text.rstrip("\n") + "\n\n" + commands_section(checks), encoding="utf-8")
        return ("AGENTS.md (## Commands added)", len(checks))
    agents.write_text(f"# AGENTS.md\n\n> Cross-tool project rules. Every AI assistant working on this repo reads this "
                      f"file first.\n\n{commands_section(checks)}", encoding="utf-8")
    return ("AGENTS.md (created with ## Commands)", len(checks))
