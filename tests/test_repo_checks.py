"""devops / data roles: an existing repo's own checks become AGENTS.md → ## Commands, so /validate runs them."""

import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from nexus_cli import _CODE_ROLES, _ROLES, _role_skills, app
from tools.epav import repo_checks

runner = CliRunner()


def _repo(tmp_path: Path, files: dict[str, str]) -> Path:
    for rel, text in files.items():
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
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
    if subprocess.run(["sh", "-c", "command -v kubectl"], capture_output=True).returncode:
        pytest.skip("kubectl not installed")
    _repo(tmp_path, {"k/a b/kustomization.yaml": "resources: []\n", "t/${{ x }}/kustomization.yaml": "resources: [nope.yaml]\n"})
    cmd = dict(repo_checks.detect(tmp_path))["Kustomize build (every kustomization)"]
    assert subprocess.run(["sh", "-c", cmd], cwd=tmp_path).returncode == 0
    (tmp_path / "k" / "a b" / "kustomization.yaml").write_text("resources: [missing.yaml]\n")
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    assert subprocess.run(["sh", "-c", cmd], cwd=tmp_path, capture_output=True).returncode == 1


def test_write_commands_creates_appends_and_never_overwrites(tmp_path):
    _repo(tmp_path, INFRA)
    assert repo_checks.write_commands(tmp_path)[0] == "AGENTS.md (created with ## Commands)"
    assert "- OpenTofu format: `tofu fmt -check -recursive infra`" in (tmp_path / "AGENTS.md").read_text()
    (tmp_path / "AGENTS.md").write_text("# AGENTS.md\n\n## Rules\n- be kind\n")
    assert repo_checks.write_commands(tmp_path)[0] == "AGENTS.md (## Commands added)"
    text = (tmp_path / "AGENTS.md").read_text()
    assert text.startswith("# AGENTS.md\n\n## Rules\n- be kind\n") and "## Commands" in text
    (tmp_path / "AGENTS.md").write_text("## Commands\n- Tests: `make test`\n")       # the team's own: kept
    assert repo_checks.write_commands(tmp_path) is None
    assert (tmp_path / "AGENTS.md").read_text() == "## Commands\n- Tests: `make test`\n"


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
    assert "## Commands" in (root / "AGENTS.md").read_text() and "checks from this repo's files" in r.output
    assert "/evaluate" in r.output


def test_developer_role_doesnt_write_agents_md(tmp_path):
    root = _repo(tmp_path, INFRA)
    runner.invoke(app, ["init", str(root), "--graph-backend", "none"])
    assert not (root / "AGENTS.md").exists()                                            # /scaffold writes it for developers
