"""Commit messages are checked by commitizen from the first commit, in every clone (nexus init)."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

import nexus_cli
from nexus_cli import app

runner = CliRunner()
_REAL_INSTALL = nexus_cli._install_commit_hook          # captured before the autouse fake replaces it
ROOT = Path(__file__).resolve().parent.parent
CFG = ".pre-commit-config.yaml"
# The shell AI tools run commands in: on Windows that is Git's (a bash.exe on PATH may be WSL's).
BASH = (nexus_cli._git_sh() or "bash") if os.name == "nt" else "bash"
# Fake executables below are shell scripts; Windows can only start .exe/.cmd files.
POSIX_ONLY = pytest.mark.skipif(sys.platform == "win32", reason="fake executables are shell scripts")


def _git_init(p: Path) -> Path:
    subprocess.run(["git", "init", "-q", "-b", "main", str(p)], check=True)
    subprocess.run(["git", "-C", str(p), "config", "user.email", "t@example.com"], check=True)
    subprocess.run(["git", "-C", str(p), "config", "user.name", "t"], check=True)
    return p


@pytest.mark.parametrize("role", ["product", "architect", "designer", "developer"])
def test_every_role_gets_the_check(tmp_path, role, _never_install_commit_hooks):
    _git_init(tmp_path)
    r = runner.invoke(app, ["init", str(tmp_path), "--role", role, "--graph-backend", "none"])
    assert r.exit_code == 0, r.output
    text = (tmp_path / CFG).read_text(encoding="utf-8")
    assert "commitizen-tools/commitizen" in text and "id: commitizen" in text
    assert "commit-msg" in text                                    # default_install_hook_types
    assert _never_install_commit_hooks == [tmp_path]               # the hook goes into this clone


@pytest.mark.parametrize("tool", ["opencode", "codex"])
def test_other_tools_get_the_check_too(tmp_path, tool, _never_install_commit_hooks):
    _git_init(tmp_path)
    runner.invoke(app, ["init", str(tmp_path), "--tool", tool, "--graph-backend", "none"])
    assert (tmp_path / CFG).is_file() and _never_install_commit_hooks == [tmp_path]


def test_an_existing_config_is_never_edited(tmp_path, _never_install_commit_hooks):
    _git_init(tmp_path)
    ours = "repos:\n  - repo: local\n    hooks: []\n"
    (tmp_path / CFG).write_text(ours, encoding="utf-8")
    r = runner.invoke(app, ["init", str(tmp_path), "--graph-backend", "none"])
    assert (tmp_path / CFG).read_text(encoding="utf-8") == ours
    assert "no commitizen check" in r.output and _never_install_commit_hooks == []


def test_no_git_repo_says_what_to_do(tmp_path, _never_install_commit_hooks):
    r = runner.invoke(app, ["init", str(tmp_path), "--graph-backend", "none"])
    assert (tmp_path / CFG).is_file() and "not a git repository yet" in r.output
    assert _never_install_commit_hooks == []


def test_sync_sets_it_up_in_an_older_project(tmp_path, _never_install_commit_hooks):
    _git_init(tmp_path)
    runner.invoke(app, ["init", str(tmp_path), "--graph-backend", "none"])
    (tmp_path / CFG).unlink()
    _never_install_commit_hooks.clear()
    r = runner.invoke(app, ["sync", str(tmp_path)])
    assert not (tmp_path / CFG).exists() and _never_install_commit_hooks == [], r.output     # only listed
    r = runner.invoke(app, ["sync", str(tmp_path), "--add-missing"])
    assert (tmp_path / CFG).is_file() and _never_install_commit_hooks == [tmp_path], r.output


def test_commands_write_messages_commitizen_accepts():
    """Every commit message a nexus command writes starts with a Conventional Commits type."""
    import re
    types = {"feat", "fix", "docs", "style", "refactor", "perf", "test", "build", "ci", "chore", "revert"}
    found = []
    for f in (ROOT / "tools" / "epav" / "skills").glob("*.md"):
        for m in re.finditer(r'git commit -m "([^"$]+)"|commit \(`([^`]+)`\)|Suggested commit message: `([^`]+)`', f.read_text(encoding="utf-8")):
            msg = m.group(1) or m.group(2) or m.group(3)
            found.append((f.name, msg))
            assert re.match(r"^[a-z]+(\([^)]+\))?!?: ", msg) and msg.split(":")[0].split("(")[0] in types, (f.name, msg)
    assert len(found) >= 5
    training = (ROOT / "public" / "training.html").read_text(encoding="utf-8")
    for msg in re.findall(r'git commit -m "([^"]+)"', training):
        assert msg.split(":")[0].split("(")[0] in types, msg


def test_the_example_project_keeps_the_check():
    assert "id: commitizen" in (ROOT / "examples" / "clinic-appointments" / CFG).read_text(encoding="utf-8")


@pytest.mark.network
def test_real_hook_refuses_a_bad_message_and_accepts_a_good_one(tmp_path, monkeypatch):
    if not (shutil.which("uvx") and shutil.which("git")):
        pytest.skip("needs uvx and git")
    monkeypatch.setattr(nexus_cli, "_install_commit_hook", _REAL_INSTALL)
    repo = _git_init(tmp_path / "repo")
    r = runner.invoke(app, ["init", str(repo), "--role", "product", "--graph-backend", "none"])
    assert "commit-msg check installed" in r.output, r.output
    hooks = repo / ".git" / "hooks"
    assert "pre-commit" in (hooks / "pre-commit").read_text(encoding="utf-8") and "pre-commit" in (hooks / "commit-msg").read_text(encoding="utf-8")
    assert "on in this clone" in runner.invoke(app, ["doctor", str(repo)]).output
    subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True)
    bad = subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "CareSlot: client pack, nexus setup"],
                         capture_output=True, text=True, timeout=600, encoding="utf-8", errors="replace")
    assert bad.returncode != 0
    good = subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "chore: add client pack and nexus setup"],
                          capture_output=True, text=True, timeout=600, encoding="utf-8", errors="replace")
    assert good.returncode == 0, good.stdout + good.stderr


def test_doctor_reports_a_missing_check(tmp_path):
    _git_init(tmp_path)
    runner.invoke(app, ["init", str(tmp_path), "--graph-backend", "none"])
    out = runner.invoke(app, ["doctor", str(tmp_path)]).output
    assert "Commit check" in out and "not installed in this clone" in out      # the install was faked


def test_no_command_commits_by_itself():
    """Only /commit commits and only /create-pr pushes or opens a pull request — the owner's rule:
    every other command writes, checks and stops, so nothing reaches git unreviewed."""
    import re
    for f in (ROOT / "tools" / "epav" / "skills").glob("*.md"):
        if f.name in ("commit.md", "create-pr.md"):
            continue
        text = f.read_text(encoding="utf-8")
        text = text.replace('GIT_INDEX_FILE="$t" git add -A', "")   # /code-review's fingerprint: a throw-away index
        assert not re.search(r"git commit\b|git push\b|gh pr create|git add\b", text), f.name
        if f.name not in ("evaluate.md", "epav.md"):              # they create a task branch, on a yes
            assert "git switch -c" not in text, f.name


def test_commit_and_pr_wait_for_a_human_yes():
    """Owner's rule: commit, push and PR happen only after a person has reviewed them."""
    skills = ROOT / "tools" / "epav" / "skills"
    for name, gate, act in (("commit.md", "READY TO COMMIT", "git commit -m"),
                            ("create-pr.md", "READY — nothing is committed or pushed yet", "git push -u")):
        text = (skills / name).read_text(encoding="utf-8")
        assert gate in text and "explicit yes" in text, name
        assert text.index(gate) < text.index(act), f"{name}: the yes must come before the git step"


def test_code_review_is_recommended_after_validate_never_started():
    """Owner's rule: after /validate, recommend /code-review; don't start it automatically."""
    skills = ROOT / "tools" / "epav" / "skills"
    v = (skills / "validate.md").read_text(encoding="utf-8")
    assert "Recommended next: `/code-review`" in v and "don't start `/code-review` yourself" in v
    assert "Don't start it yourself" in (skills / "epav.md").read_text(encoding="utf-8")
    for f in (skills / "code-review.md", ROOT / "tools" / "agents" / "code-reviewer.md"):
        assert "proactively" not in f.read_text(encoding="utf-8").lower(), f.name
    training = (ROOT / "public" / "training.html").read_text(encoding="utf-8")
    step = training[training.index("Build one task"):]
    step = step[:step.index("</div>\n      </div>")]
    assert step.index('skill">/code-review') < step.index("/commit")


def test_evaluate_recommends_a_task_branch_and_waits():
    """/evaluate and /epav recommend a branch named from the task; it is created only on a yes."""
    skills = ROOT / "tools" / "epav" / "skills"
    for name in ("evaluate.md", "epav.md"):
        text = (skills / name).read_text(encoding="utf-8")
        assert "feat/BOOK-004" in text or "branch recommendation" in text, name
        assert "only" in text[text.index("git switch -c") - 200:text.index("git switch -c") + 80], name
    assert "<type>/<TASK-ID>-<short-slug>" in (skills / "evaluate.md").read_text(encoding="utf-8")


def _fingerprint_cmd(skill):
    text = (ROOT / "tools" / "epav" / "skills" / skill).read_text(encoding="utf-8")
    return next(l.strip() for l in text.splitlines() if l.strip().startswith("t=$(mktemp -u)"))


def test_create_pr_reuses_an_earlier_review_of_the_same_files():
    skills = ROOT / "tools" / "epav" / "skills"
    assert _fingerprint_cmd("code-review.md") == _fingerprint_cmd("create-pr.md")
    cr = (skills / "code-review.md").read_text(encoding="utf-8")
    assert "nexus-code-review" in cr and "tree <the fingerprint>" in cr
    pr = (skills / "create-pr.md").read_text(encoding="utf-8")
    assert "Same fingerprint as the record" in pr and "don't review again" in pr
    assert pr.index("### 3 — Code review") < pr.index("### 4 — Show it all") < pr.index("git commit -m")


@pytest.mark.skipif(shutil.which("git") is None, reason="needs git")
def test_the_fingerprint_matches_the_commit_and_stages_nothing(tmp_path):
    """Measured on a real repo: the fingerprint taken before /commit equals the commit's tree."""
    cmd = _fingerprint_cmd("code-review.md")
    # cp -p keeps the index's time: with a fresh time git trusts the stat data of a file edited in the same
    # second as the commit and misses the edit (8 in 300 runs, measured 2026-12-10; 0 in 300 with -p).
    assert cmd.startswith('t=$(mktemp -u); cp -p "$(git rev-parse --git-path index)"')
    run = lambda *a: subprocess.run(a, cwd=tmp_path, capture_output=True, text=True, check=True, encoding="utf-8", errors="replace").stdout.strip()
    run("git", "init", "-q"); run("git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "chore: start")
    (tmp_path / ".gitignore").write_text("*.log\n", encoding="utf-8"); (tmp_path / "x.log").write_text("noise", encoding="utf-8")
    (tmp_path / "a.py").write_text("a = 1\n", encoding="utf-8"); run("git", "add", ".gitignore")
    staged = run("git", "diff", "--cached", "--name-only")
    fp = run(BASH, "-c", cmd)
    assert run("git", "diff", "--cached", "--name-only") == staged            # nothing staged by it
    run("git", "add", "-A"); run("git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "-m", "feat: a")
    assert fp == run("git", "rev-parse", "HEAD^{tree}")
    (tmp_path / "a.py").write_text("a = 2\n", encoding="utf-8")
    assert run(BASH, "-c", cmd) != fp                                        # an edit means a new review
    empty = tmp_path / "fresh"; empty.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=empty, check=True); (empty / "b.txt").write_text("b", encoding="utf-8")
    assert subprocess.run([BASH, "-c", cmd], cwd=empty, capture_output=True, text=True, encoding="utf-8", errors="replace").stdout.strip()   # works before the first commit


def test_claude_code_asks_before_git_steps(tmp_path):
    """Claude Code itself prompts before git commit / push / gh pr create (ask beats allow, even in auto mode)."""
    import json
    assert runner.invoke(app, ["init", str(tmp_path), "--graph-backend", "none"]).exit_code == 0
    s = json.loads((tmp_path / ".claude" / "settings.json").read_text(encoding="utf-8"))
    assert s["permissions"]["ask"] == nexus_cli._GIT_ASK_RULES
    assert "Git steps ask first" in runner.invoke(app, ["doctor", str(tmp_path)]).output


def test_ask_rules_merge_into_existing_settings(tmp_path):
    import json
    (tmp_path / ".claude").mkdir()
    (tmp_path / ".claude" / "settings.json").write_text(json.dumps({"permissions": {"ask": ["Bash(rm *)", "Bash(git push *)"]}}), encoding="utf-8")
    nexus_cli._write_claude_settings(tmp_path, graphify_hook=False)
    ask = json.loads((tmp_path / ".claude" / "settings.json").read_text(encoding="utf-8"))["permissions"]["ask"]
    assert ask == ["Bash(rm *)", "Bash(git push *)", "Bash(git commit *)", "Bash(gh pr create *)", "Bash(gh pr review *)", "Bash(gh pr comment *)"]


def test_global_copies_are_reported(tmp_path, monkeypatch):
    home = tmp_path / "home-claude"; (home / "commands").mkdir(parents=True)
    (home / "commands" / "commit.md").write_text("# v3 /commit", encoding="utf-8")
    monkeypatch.setattr(nexus_cli, "_GLOBAL_CLAUDE_DIR", home)
    proj = tmp_path / "p"; proj.mkdir()
    r = runner.invoke(app, ["init", str(proj), "--graph-backend", "none"], env={"COLUMNS": "400"})
    flat = " ".join(r.output.split())                           # rich wraps long lines (CI's temp paths are longer)
    assert "commands/: commit (1) — same names as this project's commands" in flat, r.output
    d = runner.invoke(app, ["doctor", str(proj)], env={"COLUMNS": "400"}).output
    assert "Global command copies" in d and "commands/: commit (1)" in d


def test_opencode_asks_before_git_steps_v2(tmp_path, monkeypatch):
    import json
    monkeypatch.setattr(nexus_cli, "_opencode_major", lambda: 2)
    assert runner.invoke(app, ["init", str(tmp_path), "--tool", "opencode", "--graph-backend", "none"]).exit_code == 0
    cfg = json.loads((tmp_path / "opencode.json").read_text(encoding="utf-8"))
    assert cfg["permissions"] == [{"action": "shell", "resource": c, "effect": "ask"} for c in nexus_cli._GIT_ASK_COMMANDS]
    assert not nexus_cli._write_opencode_ask_rules(tmp_path)              # second run adds nothing
    d = runner.invoke(app, ["doctor", str(tmp_path)], env={"COLUMNS": "300"}).output
    assert "Git steps ask first (OpenCode)" in d and "on — OpenCode asks" in d


def test_opencode_v1_file_keeps_its_shape(tmp_path, monkeypatch):
    import json
    monkeypatch.setattr(nexus_cli, "_opencode_major", lambda: 1)
    (tmp_path / "opencode.json").write_text(json.dumps({"permission": {"bash": "allow", "edit": "ask"}}), encoding="utf-8")
    assert nexus_cli._write_opencode_ask_rules(tmp_path)
    cfg = json.loads((tmp_path / "opencode.json").read_text(encoding="utf-8"))
    assert cfg["permission"]["edit"] == "ask" and "permissions" not in cfg
    assert cfg["permission"]["bash"] == {"*": "allow", **{c: "ask" for c in nexus_cli._GIT_ASK_COMMANDS}}
    assert nexus_cli._opencode_asks_first(cfg)


def test_codex_asks_before_git_steps(tmp_path):
    assert runner.invoke(app, ["init", str(tmp_path), "--tool", "codex", "--graph-backend", "none"]).exit_code == 0
    rules = (tmp_path / nexus_cli._CODEX_RULES_REL).read_text(encoding="utf-8")
    for pattern in ('["git", "commit"]', '["git", "push"]', '["gh", "pr", "create"]', '["gh", "pr", "review"]', '["gh", "pr", "comment"]'):
        assert f"pattern = {pattern}" in rules
    assert rules.count('decision = "prompt"') == 5
    d = runner.invoke(app, ["doctor", str(tmp_path)], env={"COLUMNS": "300"}).output
    assert "Git steps ask first (Codex)" in d and "on —" in d
    (tmp_path / nexus_cli._CODEX_RULES_REL).unlink()
    runner.invoke(app, ["sync", str(tmp_path)])
    assert (tmp_path / nexus_cli._CODEX_RULES_REL).read_text(encoding="utf-8") == rules     # sync puts it back


def test_pr_review_covers_every_commit_and_posts_only_after_a_yes():
    s = (ROOT / "tools" / "epav" / "skills" / "pr-review.md").read_text(encoding="utf-8")
    assert "every commit in the PR" in s and "git merge-base" in s
    assert "Without it" in s and ".nexus/reviews/" in s                      # no Artifact tool → Markdown
    assert "only after a yes" in s and "never post on your own" in s
    assert s.index("Post only after an explicit yes") > s.index("gh pr review <n> --approve")
    assert "every commit in the range" in (ROOT / "tools" / "agents" / "pr-verifier.md").read_text(encoding="utf-8")


# ── the hook survives `uv cache clean`; doctor runs it; sync repairs it ──────

_PRE_COMMIT_HOOK = """#!/usr/bin/env bash
# File generated by pre-commit: https://pre-commit.com
# ID: 138fd403232d2ddd5efb44317e38bf03

# start templated
INSTALL_PYTHON={python}
ARGS=(hook-impl --config=.pre-commit-config.yaml --hook-type={kind})
# end templated

HERE="$(cd "$(dirname "$0")" && pwd)"
ARGS+=(--hook-dir "$HERE" -- "$@")

if [ -x "$INSTALL_PYTHON" ]; then
    exec "$INSTALL_PYTHON" -mpre_commit "${{ARGS[@]}}"
elif command -v pre-commit > /dev/null; then
    exec pre-commit "${{ARGS[@]}}"
else
    echo '`pre-commit` not found.  Did you forget to activate your virtualenv?' 1>&2
    exit 1
fi
"""


def _hooks_from_uvx(repo: Path, python: str) -> None:
    """The hooks `uvx pre-commit install` writes, pointing at a uv-cache Python (measured 2026-12-04)."""
    for kind in ("pre-commit", "commit-msg"):
        h = repo / ".git" / "hooks" / kind
        h.write_text(_PRE_COMMIT_HOOK.format(python=python, kind=kind), encoding="utf-8")
        h.chmod(0o755)


def _fake_bin(tmp_path: Path, name: str, body: str = "exit 0") -> str:
    b = tmp_path / "fakebin"
    b.mkdir(exist_ok=True)
    (b / name).write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
    (b / name).chmod(0o755)
    return str(b / name)


def test_a_hook_whose_cached_python_is_gone_is_broken(tmp_path, monkeypatch):
    """Measured 2026-12-04: after `uv cache clean` every commit failed, and doctor still said ✓."""
    repo = _git_init(tmp_path / "repo")
    _hooks_from_uvx(repo, str(tmp_path / "uv-cache" / "archive-v0" / "x" / "bin" / "python"))
    monkeypatch.setattr(nexus_cli.shutil, "which", lambda b: None)          # no pre-commit, no uvx on PATH
    state, detail = nexus_cli._commit_hook_state(repo)
    assert state == "broken" and "Python is gone" in detail
    assert not nexus_cli._commit_hook_installed(repo)


def test_the_uvx_fallback_is_added_once_and_makes_the_hook_work(tmp_path, monkeypatch):
    repo = _git_init(tmp_path / "repo")
    _hooks_from_uvx(repo, str(tmp_path / "gone" / "python"))
    uvx = _fake_bin(tmp_path, "uvx")
    monkeypatch.setattr(nexus_cli.shutil, "which", lambda b: uvx if b == "uvx" else None)
    assert nexus_cli._harden_hooks(repo) == ["pre-commit", "commit-msg"]
    assert nexus_cli._harden_hooks(repo) == []                                      # once
    text = (repo / ".git" / "hooks" / "commit-msg").read_text(encoding="utf-8")
    assert text.index('exec pre-commit "${ARGS[@]}"') < text.index(nexus_cli._HOOK_MARK) < text.index("else\n")
    assert 'exec uvx pre-commit "${ARGS[@]}"' in text and f"elif [ -x {Path(uvx).as_posix()} ]" in text
    assert "# ID: 138fd403232d2ddd5efb44317e38bf03" in text                         # still pre-commit's own hook
    if sys.platform != "win32":                                                    # the fake uvx is a shell script
        assert nexus_cli._commit_hook_state(repo) == ("ok", "through uvx")


@POSIX_ONLY
@pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")
def test_git_runs_the_hardened_hook_through_uvx(tmp_path):
    """The hook script itself (not only nexus's check): its Python is gone, pre-commit isn't on PATH, uvx is."""
    repo = _git_init(tmp_path / "repo")
    _hooks_from_uvx(repo, str(tmp_path / "gone" / "python"))
    log = tmp_path / "uvx.log"
    _fake_bin(tmp_path, "uvx", f'echo "$@" >> {log}')
    nexus_cli._harden_hooks(repo)
    env = {"PATH": f"{tmp_path / 'fakebin'}:/usr/bin:/bin", "HOME": str(tmp_path)}
    r = subprocess.run(["git", "-C", str(repo), "commit", "-q", "--allow-empty", "-m", "chore: x"],
                       capture_output=True, text=True, env=env, encoding="utf-8", errors="replace")
    assert r.returncode == 0, r.stderr
    assert "pre-commit hook-impl --config=.pre-commit-config.yaml --hook-type=commit-msg" in log.read_text(encoding="utf-8")


def test_doctor_fails_a_broken_hook_and_sync_repairs_it(tmp_path, monkeypatch, _never_install_commit_hooks):
    repo = _git_init(tmp_path / "repo")
    runner.invoke(app, ["init", str(repo), "--role", "product"])
    _hooks_from_uvx(repo, str(tmp_path / "gone" / "python"))
    monkeypatch.setattr(nexus_cli.shutil, "which", lambda b: None)
    _never_install_commit_hooks.clear()
    d = runner.invoke(app, ["doctor", str(repo)], env={"COLUMNS": "300"})
    assert "broken in this clone" in d.output and "every git commit fails" in d.output and d.exit_code == 1
    r = runner.invoke(app, ["sync", str(repo)], env={"COLUMNS": "300"})
    assert _never_install_commit_hooks == [repo] and "commit-msg check repaired" in r.output


@POSIX_ONLY
def test_doctor_runs_the_commit_msg_hook(tmp_path, monkeypatch):
    """A launcher that starts but whose hook can't build commitizen (measured: Python 3.9 first on PATH)."""
    repo = _git_init(tmp_path / "repo")
    runner.invoke(app, ["init", str(repo), "--role", "product"])
    py = _fake_bin(tmp_path, "python", 'case "$*" in *--version*) exit 0;; esac\n'
                   "echo \"ERROR: Package 'commitizen' requires a different Python: 3.9.6 not in '<4.0,>=3.10'\" >&2; exit 3")
    _hooks_from_uvx(repo, py)
    d = runner.invoke(app, ["doctor", str(repo)], env={"COLUMNS": "400"})
    assert "rejects a valid message: ERROR: Package 'commitizen' requires a different Python" in d.output
    py_ok = _fake_bin(tmp_path, "python", "exit 0")
    _hooks_from_uvx(repo, py_ok)
    assert "on in this clone" in runner.invoke(app, ["doctor", str(repo)], env={"COLUMNS": "400"}).output


@pytest.mark.network
def test_real_hook_survives_uv_cache_clean(tmp_path, monkeypatch):
    """End to end: init with a scratch uv cache, `uv cache clean`, commit — through the uvx fallback."""
    if not (shutil.which("uvx") and shutil.which("git")):
        pytest.skip("needs uvx and git")
    import os
    monkeypatch.setattr(nexus_cli, "_install_commit_hook", _REAL_INSTALL)
    tools = tmp_path / "bin"                         # uv and uvx, but no pre-commit anywhere on PATH
    tools.mkdir()
    for b in ("uv", "uvx"):
        (tools / b).symlink_to(shutil.which(b))
    path = [str(tools)] + [d for d in os.environ["PATH"].split(os.pathsep) if d and not (Path(d) / "pre-commit").exists()]
    env = {**os.environ, "UV_CACHE_DIR": str(tmp_path / "uv-cache"), "HOME": str(tmp_path / "home"), "PATH": os.pathsep.join(path)}
    for k in ("UV_CACHE_DIR", "HOME", "PATH"):
        monkeypatch.setenv(k, env[k])
    repo = _git_init(tmp_path / "repo")
    assert "commit-msg check installed" in runner.invoke(app, ["init", str(repo), "--role", "product"]).output
    assert nexus_cli._HOOK_MARK in (repo / ".git" / "hooks" / "commit-msg").read_text(encoding="utf-8")
    subprocess.run(["uv", "cache", "clean"], env=env, capture_output=True, check=True)
    assert not (tmp_path / "uv-cache" / "archive-v0").exists()
    good = subprocess.run(["git", "-C", str(repo), "commit", "-q", "--allow-empty", "-m", "chore: after uv cache clean"],
                          capture_output=True, text=True, env=env, timeout=600, encoding="utf-8", errors="replace")
    assert good.returncode == 0, good.stderr
    bad = subprocess.run(["git", "-C", str(repo), "commit", "-q", "--allow-empty", "-m", "not conventional"],
                         capture_output=True, text=True, env=env, timeout=600, encoding="utf-8", errors="replace")
    assert bad.returncode != 0
