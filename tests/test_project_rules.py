"""generate_project_rules: never overwrites a team's own files, says what it couldn't read, and works
after `nexus init --role devops|data` has written AGENTS.md → ## Commands."""

import asyncio
import json
from pathlib import Path

import pytest
from mcp.server.fastmcp import FastMCP

from tools.epav import project_rules, repo_checks

DJANGO = "# Arch\n\n## Backend\n- **Choice**: Django 5.2 on Python 3.13, PostgreSQL 17\n"
NEXT = "# Arch\n\n## Frontend\n- **Choice**: Next.js 16 with TypeScript\n"


@pytest.fixture
def run(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    m = FastMCP("t")
    project_rules.register_project_rules_tool(m)
    fn = m._tool_manager._tools["generate_project_rules"].fn
    return lambda **kw: json.loads(asyncio.run(fn(**kw)))


def _doc(tmp_path: Path, text, name="ARCH.md") -> str:
    p = tmp_path / "docs" / "arch-docs" / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(text if isinstance(text, bytes) else text.encode())
    return f"docs/arch-docs/{name}"


def test_a_hand_edited_coding_standards_is_kept(tmp_path, run):
    """Measured 2026-12-04: 'MY TEAM RULES' was rewritten without overwrite."""
    std = tmp_path / "knowledge" / "rules" / "coding-standards.md"
    std.parent.mkdir(parents=True)
    std.write_text("MY TEAM RULES\n", encoding="utf-8")
    r = run(arch_doc_path=_doc(tmp_path, DJANGO))
    assert std.read_text(encoding="utf-8") == "MY TEAM RULES\n" and "knowledge/rules/coding-standards.md" in r["files_kept"][0]
    (tmp_path / "AGENTS.md").unlink()
    r = run(arch_doc_path=_doc(tmp_path, DJANGO), overwrite=True)
    assert "MY TEAM RULES" not in std.read_text(encoding="utf-8") and "knowledge/rules/coding-standards.md" in r["files_written"]


def test_a_missing_arch_doc_path_is_an_error_not_a_silent_fallback(tmp_path, run):
    """Measured 2026-12-04: a wrong path quietly used knowledge/rules/arch-summary.md instead."""
    summary = tmp_path / "knowledge" / "rules" / "arch-summary.md"
    summary.parent.mkdir(parents=True)
    summary.write_text("Next.js 16 TypeScript\n", encoding="utf-8")
    r = run(arch_doc_path="docs/arch-docs/NOPE.md")
    assert "arch_doc_path not found: docs/arch-docs/NOPE.md" in r["error"] and not (tmp_path / "AGENTS.md").exists()
    assert run()["source_used"] == "knowledge/rules/arch-summary.md"          # an empty path still uses it


def test_a_non_utf8_doc_is_read_and_flagged(tmp_path, run):
    """Measured 2026-12-04: "Unexpected error: 'utf-8' codec can't decode byte 0xe9"."""
    r = run(arch_doc_path=_doc(tmp_path, DJANGO.encode() + "Caf\xe9 owners book visits\n".encode("cp1252")))
    assert r["stack_detected"].startswith("Django") and "not UTF-8" in r["warnings"][0]


@pytest.mark.parametrize("doc,has,hasnt", [
    (DJANGO, "No print()", "console.log"),
    (NEXT, "No console.log", "print()"),
])
def test_the_rules_match_the_stack(tmp_path, run, doc, has, hasnt):
    """Measured 2026-12-04: a Django project's AGENTS.md said 'No console.log in production code'."""
    run(arch_doc_path=_doc(tmp_path, doc))
    for f in ("AGENTS.md", "knowledge/rules/coding-standards.md"):
        text = (tmp_path / f).read_text(encoding="utf-8")
        assert has in text and hasnt not in text, f


def test_works_after_nexus_init_wrote_agents_md(tmp_path, run):
    """`nexus init --role devops|data` writes AGENTS.md with only ## Commands; the tool used to refuse."""
    (tmp_path / ".pre-commit-config.yaml").write_text("repos: []\n", encoding="utf-8")
    assert repo_checks.write_commands(tmp_path)[0] == "AGENTS.md (created with ## Commands)"
    r = run(arch_doc_path=_doc(tmp_path, DJANGO))
    text = (tmp_path / "AGENTS.md").read_text(encoding="utf-8")
    assert "error" not in r and r["files_written"][0] == "AGENTS.md (its ## Commands section kept)"
    assert "uvx pre-commit run --all-files" in text and "**Stack:** Django" in text and text.count("## Commands") == 1
    assert (tmp_path / "knowledge" / "rules" / "coding-standards.md").is_file()


def test_a_team_agents_md_still_needs_overwrite_and_keeps_its_commands(tmp_path, run):
    mine = "# AGENTS.md\n\n## Commands\n\n- Tests: `make test`\n\n## Our rules\n\n- be nice\n"
    (tmp_path / "AGENTS.md").write_text(mine, encoding="utf-8")
    r = run(arch_doc_path=_doc(tmp_path, DJANGO))
    assert "already exists" in r["error"] and (tmp_path / "AGENTS.md").read_text(encoding="utf-8") == mine
    r = run(arch_doc_path=_doc(tmp_path, DJANGO), overwrite=True)
    assert "- Tests: `make test`" in (tmp_path / "AGENTS.md").read_text(encoding="utf-8")
