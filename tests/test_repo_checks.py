"""devops / data roles: an existing repo's own checks become AGENTS.md → ## Commands, so /validate runs them."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

import nexus_cli
from nexus_cli import _CODE_ROLES, _ROLES, _role_skills, app
from tools.epav import repo_checks

runner = CliRunner()
# Windows: Git's own sh (Git\cmd on PATH has no sh.exe), as the commit check uses.
SH = (nexus_cli._git_sh() or shutil.which("sh") or "sh") if os.name == "nt" else "sh"


def _repo(tmp_path: Path, files: dict[str, str]) -> Path:
    for rel, text in files.items():
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    return tmp_path


INFRA = {
    "infra/tofu/envs/lab/main.tf": "terraform {}\n",
    "infra/tofu/modules/net/main.tf": "variable \"x\" {}\n",
    "kubernetes/app/kustomization.yaml": "resources: []\n",
    "backstage/templates/svc/${{ values.name }}/kustomization.yaml": "resources: []\n",   # a template: never built
    "charts/web/Chart.yaml": "name: web\n",
    ".pre-commit-config.yaml": "repos: []\n",
}
DATA = {
    "dbt_project.yml": "name: shop\n",
    ".sqlfluff": "[sqlfluff]\ndialect = postgres\n",
    "analysis/no_shows.ipynb": "{}",
    "pyproject.toml": "[project]\nname = 'a'\n[tool.ruff]\nline-length = 100\n",
    "tests/test_x.py": "def test_x(): pass\n",
}


def test_infra_repo_checks(tmp_path):
    labels = [label for label, _ in repo_checks.detect(_repo(tmp_path, INFRA))]
    assert labels == ["Pre-commit hooks", "OpenTofu format", "OpenTofu validate (infra/tofu/envs/lab)",
                      "Kustomize build (every kustomization)", "Helm lint (charts/web)"]   # modules: validated through their root
    cmds = dict(repo_checks.detect(tmp_path))
    assert "grep -v '{{'" in cmds["Kustomize build (every kustomization)"]          # templates skipped
    assert all(w not in c for c in cmds.values() for w in (" apply", "deploy", "kubectl delete"))   # only read or build


def test_data_repo_checks(tmp_path):
    cmds = dict(repo_checks.detect(_repo(tmp_path, DATA)))
    assert list(cmds) == ["Lint", "Tests", "dbt parse (no warehouse needed)",
                          "dbt build (needs the warehouse profile — staging, never production)", "SQL lint",
                          "Notebooks run top to bottom"]
    assert "nbconvert --to notebook --execute" in cmds["Notebooks run top to bottom"]


def test_kustomize_loop_survives_spaces_and_fails_on_a_broken_build(tmp_path):
    """The command really runs: a path with spaces is one path, a template is skipped, a broken build exits 1."""
    if subprocess.run([SH, "-c", "command -v kubectl"], capture_output=True).returncode:
        pytest.skip("kubectl not installed")
    _repo(tmp_path, {"k/a b/kustomization.yaml": "resources: []\n", "t/${{ x }}/kustomization.yaml": "resources: [nope.yaml]\n"})
    cmd = dict(repo_checks.detect(tmp_path))["Kustomize build (every kustomization)"]
    assert subprocess.run([SH, "-c", cmd], cwd=tmp_path).returncode == 0
    (tmp_path / "k" / "a b" / "kustomization.yaml").write_text("resources: [missing.yaml]\n", encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    assert subprocess.run([SH, "-c", cmd], cwd=tmp_path, capture_output=True).returncode == 1


def test_write_commands_creates_appends_and_never_overwrites(tmp_path):
    _repo(tmp_path, INFRA)
    assert repo_checks.write_commands(tmp_path)[0] == "AGENTS.md (created with ## Commands)"
    assert "- OpenTofu format: `tofu fmt -check -recursive infra`" in (tmp_path / "AGENTS.md").read_text(encoding="utf-8")
    (tmp_path / "AGENTS.md").write_text("# AGENTS.md\n\n## Rules\n- be kind\n", encoding="utf-8")
    assert repo_checks.write_commands(tmp_path)[0] == "AGENTS.md (## Commands added)"
    text = (tmp_path / "AGENTS.md").read_text(encoding="utf-8")
    assert text.startswith("# AGENTS.md\n\n## Rules\n- be kind\n") and "## Commands" in text
    (tmp_path / "AGENTS.md").write_text("## Commands\n- Tests: `make test`\n", encoding="utf-8")       # the team's own: kept
    assert repo_checks.write_commands(tmp_path) is None
    assert (tmp_path / "AGENTS.md").read_text(encoding="utf-8") == "## Commands\n- Tests: `make test`\n"


def test_nothing_found_writes_nothing(tmp_path):
    _repo(tmp_path, {"README.md": "hi\n"})
    assert repo_checks.write_commands(tmp_path) is None and not (tmp_path / "AGENTS.md").exists()


@pytest.mark.parametrize("role", ["devops", "data"])
def test_init_devops_and_data_roles(tmp_path, role):
    root = _repo(tmp_path, INFRA if role == "devops" else DATA)
    r = runner.invoke(app, ["init", str(root), "--role", role, "--graph-backend", "none"])
    assert r.exit_code == 0, r.output
    assert role in _ROLES and role in _CODE_ROLES and _role_skills(role) == _role_skills("developer")   # every command
    assert {"evaluate.md", "plan.md", "apply.md", "validate.md", "database-review.md", "deployment-review.md"} <= {
        f.name for f in (root / ".claude" / "commands").iterdir()}
    assert any((root / ".claude" / "agents").iterdir())                                 # the reviewer agents too
    assert "## Commands" in (root / "AGENTS.md").read_text(encoding="utf-8") and "checks from this repo's files" in r.output
    assert "/evaluate" in r.output


def test_developer_role_doesnt_write_agents_md(tmp_path):
    root = _repo(tmp_path, INFRA)
    runner.invoke(app, ["init", str(root), "--graph-backend", "none"])
    assert not (root / "AGENTS.md").exists()                                            # /scaffold writes it for developers


def test_init_fills_the_empty_commands_skeleton_generate_project_rules_wrote(tmp_path):
    """generate_project_rules first, `nexus init --role devops` second: the empty `- Lint: ` skeleton is
    filled with the repo's checks (before, init saw `## Commands` and added nothing)."""
    from tools.epav.project_rules import _AGENTS_MD_TEMPLATE
    root = _repo(tmp_path, INFRA)
    (root / "AGENTS.md").write_text(_AGENTS_MD_TEMPLATE.format(stack="OpenTofu", repo="r", rules="- x"), encoding="utf-8")
    done = repo_checks.write_commands(root)
    text = (root / "AGENTS.md").read_text(encoding="utf-8")
    assert done[0] == "AGENTS.md (## Commands filled in)" and "tofu fmt -check" in text
    assert text.count("## Commands") == 1 and "- Lint: \n" not in text and "## Structure" in text
    assert repo_checks.write_commands(root) is None                       # filled now: never touched again


def test_a_commands_section_with_a_command_is_never_touched(tmp_path):
    root = _repo(tmp_path, INFRA)
    mine = "# AGENTS.md\n\n## Commands\n\n- Lint: `make lint`\n- Tests: \n"
    (root / "AGENTS.md").write_text(mine, encoding="utf-8")
    assert repo_checks.write_commands(root) is None and (root / "AGENTS.md").read_text(encoding="utf-8") == mine


NODE_APP = {
    "package.json": '{"name": "web", "scripts": {"dev": "next dev", "lint": "next lint", "typecheck": "tsc --noEmit",'
                    ' "test": "vitest run", "build": "next build"}}',
    "pnpm-lock.yaml": "lockfileVersion: '9.0'\n",
    "src/app/page.tsx": "export default function Page() { return null }\n",
}
PY_APP = {   # ruff only as a dev dependency, no [tool.ruff] table — measured on a small Flask app
    "pyproject.toml": "[project]\nname = 'todo'\ndependencies = ['flask>=3.0']\n[dependency-groups]\ndev = ['pytest>=8', 'ruff>=0.6']\n",
    "todo/app.py": "app = None\n",
    "tests/test_app.py": "def test_x(): pass\n",
}


def test_an_existing_node_app_gets_its_own_scripts(tmp_path):
    cmds = dict(repo_checks.detect(_repo(tmp_path, NODE_APP)))
    assert cmds == {"Lint": "pnpm lint", "Type check": "pnpm typecheck", "Tests": "pnpm test", "Build": "pnpm build"}


def test_npm_inits_placeholder_test_script_is_not_a_check(tmp_path):
    _repo(tmp_path, {"package.json": '{"scripts": {"test": "echo \\"Error: no test specified\\" && exit 1"}}'})
    assert repo_checks.detect(tmp_path) == []


def test_ruff_as_a_dev_dependency_is_a_lint_check(tmp_path):
    assert dict(repo_checks.detect(_repo(tmp_path, PY_APP))) == {"Lint": "uv run ruff check .", "Tests": "uv run pytest"}


def test_app_code_means_a_manifest_not_docs(tmp_path):
    docs_only = _repo(tmp_path / "a", {"docs/requirements/BRD.md": "# BRD\n", "docs/arch-docs/x/ARCH-X-v1.md": "# x\n",
                                       "docs/designs/x/react-export/package.json": '{"scripts": {"build": "vite build"}}'})
    assert not repo_checks.has_app_code(docs_only)
    assert repo_checks.has_app_code(_repo(tmp_path / "b", PY_APP))
    assert repo_checks.has_app_code(_repo(tmp_path / "c", {"src/Api/Api.csproj": "<Project/>\n"}))


def test_a_developer_on_an_existing_app_gets_its_checks_and_evaluate_not_scaffold(tmp_path):
    """Measured before the fix: on an existing Flask app `nexus init --role developer` wrote no checks and said
    'type /scaffold if you build Day 0' — /scaffold builds a new app."""
    root = _repo(tmp_path, PY_APP)
    flat = " ".join(runner.invoke(app, ["init", str(root), "-g", "none"]).output.split())
    assert "/evaluate with a task ID or a description" in flat and "skip /scaffold (it builds a new one)" in flat
    assert "- Tests: `uv run pytest`" in (root / "AGENTS.md").read_text(encoding="utf-8")


def test_a_developer_on_a_docs_only_repo_still_gets_the_day0_step(tmp_path):
    root = _repo(tmp_path, {"docs/requirements/BRD.md": "# BRD\n"})
    flat = " ".join(runner.invoke(app, ["init", str(root), "-g", "none"]).output.split())
    assert "type /scaffold if you build Day 0" in flat and not (root / "AGENTS.md").exists()
