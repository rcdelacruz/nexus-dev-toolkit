"""load_platform: the product's platform document — DevOps builds exactly what the architect wrote."""

import asyncio
import json
import shutil
from pathlib import Path

import pytest
from mcp.server.fastmcp import FastMCP

from tools.epav import arch_ingest, platform
from tools.epav.formats import guides

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE = ROOT / "examples" / "clinic-appointments"
DOC = "docs/arch-docs/ARCH-CARESLOT-PLATFORM-v1.0.md"
SKILLS = ROOT / "tools" / "epav" / "skills"


def _load(root: Path) -> dict:
    m = FastMCP("t")
    platform.register_platform_tool(m)
    return json.loads(m._tool_manager._tools["load_platform"].fn(project_dir=str(root)))


@pytest.fixture
def careslot(tmp_path):
    """A copy of the example's docs, CI and deploy files — enough for the platform checks."""
    for rel in ("docs", ".github"):
        shutil.copytree(EXAMPLE / rel, tmp_path / rel, ignore=shutil.ignore_patterns("graphify-out"))
    return tmp_path


def _rewrite(root: Path, old: str, new: str) -> None:
    p = root / DOC
    text = p.read_text()
    assert old in text
    p.write_text(text.replace(old, new))


def test_careslot_platform_doc_is_complete_and_the_repo_follows_it(careslot):
    r = _load(careslot)
    assert r["status"] == "ok" and r["file"] == DOC
    assert r["sections_missing"] == [] and r["areas_missing"] == [] and r["problems"] == []
    assert set(r["areas"]) == set(guides.DEFAULT_PLATFORM_AREAS)
    ci = r["areas"]["Source Control and CI"]
    assert ci["state"] == "decided" and ci["type"] == "Decision" and ci["rationale"]
    assert r["areas"]["Deployment Method"]["type"] == "Prescribed" and "team-constraints" in r["areas"]["Deployment Method"]["source"]
    assert [e["Environment"] for e in r["environments"]] == ["Local", "CI", "Staging", "Production"]
    assert r["departures"] == []


def test_only_the_open_production_parts_are_blockers(careslot):
    r = _load(careslot)
    assert r["areas"]["Hosting"]["state"] == "partly decided"
    oq = r["open_questions"][0]
    assert oq["id"] == "OQ-P1" and oq["owner"].startswith("architect") and "Infrastructure as Code" in oq["blocks"]
    blocked = {b["area"] for b in r["blockers"] if b["kind"] == "BLOCKED"}
    assert blocked == {"Hosting", "Infrastructure as Code", "Database and Backups"}
    assert all("Production" in " ".join(b["open_part"]) for b in r["blockers"])
    assert all(b["clears_it"].startswith("architect") for b in r["blockers"])


def test_no_platform_document_blocks_devops(tmp_path):
    (tmp_path / "docs" / "arch-docs").mkdir(parents=True)
    r = _load(tmp_path)
    assert r["status"] == "not_found"
    assert r["blockers"][0]["kind"] == "BLOCKED" and "architect" in r["blockers"][0]["clears_it"]


def test_a_ci_file_the_document_does_not_name_is_a_departure(careslot):
    _rewrite(careslot, "- **Choice**: GitHub, with GitHub Actions for CI", "- **Choice**: GitLab CI on the client's GitLab")
    r = _load(careslot)
    d = r["departures"]
    assert [(x["area"], x["found"], x["files"]) for x in d] == [("Source Control and CI", "GitHub Actions", [".github/workflows/ci.yml"])]
    assert any(b["kind"] == "DEPARTURE" for b in r["blockers"])


def test_iac_files_where_the_document_says_none_are_a_departure(careslot):
    (careslot / "infra").mkdir()
    (careslot / "infra" / "main.tf").write_text('resource "null_resource" "x" {}\n')
    r = _load(careslot)
    assert [(x["area"], x["files"]) for x in r["departures"]] == [("Infrastructure as Code", ["infra/main.tf"])]


def test_a_gitops_tool_the_document_does_not_name_is_found_in_yaml(careslot):
    (careslot / "deploy").mkdir()
    (careslot / "deploy" / "sync.yaml").write_text("apiVersion: kustomize.toolkit.fluxcd.io/v1\nkind: Kustomization\n")
    r = _load(careslot)
    assert [(x["area"], x["found"]) for x in r["departures"]] == [("Deployment Method", "Flux")]


def test_a_gap_and_an_unsourced_prescription_are_problems_for_the_architect(careslot):
    _rewrite(careslot, "- **Choice**: GitHub Container Registry, `ghcr.io/careslot-clinic/careslot`, images tagged with the commit SHA\n", "")
    _rewrite(careslot, "- **Source**: team-constraints.md, \"Hosting\" (\"deployed from git\")\n", "")
    r = _load(careslot)
    rules = {(p["rule"], p["text"].split(":")[0]) for p in r["problems"]}
    assert ("P2", "Container Registry") in rules and ("P3", "Access and Approvals") in rules
    reg = next(b for b in r["blockers"] if b.get("area") == "Container Registry")
    assert reg["kind"] == "BLOCKED" and reg["clears_it"] == "architect"


def test_an_unknown_tool_is_reported_not_guessed(careslot):
    _rewrite(careslot, "- **Choice**: GitHub, with GitHub Actions for CI", "- **Choice**: Buildkite")
    r = _load(careslot)
    assert r["departures"] == [] and r["unchecked"][0]["area"] == "Source Control and CI"


def test_two_platform_documents_are_ambiguous_but_versions_are_not(careslot):
    shutil.copy(careslot / DOC, careslot / "docs/arch-docs/ARCH-CARESLOT-PLATFORM-v2.0.md")
    r = _load(careslot)
    assert r["status"] == "ok" and r["file"].endswith("v2.0.md") and r["older_versions"] == [DOC]
    shutil.copy(careslot / DOC, careslot / "docs/arch-docs/ARCH-OTHER-PLATFORM-v1.0.md")
    assert _load(careslot)["status"] == "ambiguous"


def test_ingest_checks_the_platform_document_against_its_own_sections(careslot, monkeypatch):
    monkeypatch.chdir(careslot)
    m = FastMCP("t")
    arch_ingest.register_arch_ingest_tool(m)
    r = json.loads(asyncio.run(m._tool_manager._tools["ingest_architecture_doc"].fn(save_summary=False)))
    doc = next(d for d in r["documents"] if d["file"].endswith("PLATFORM-v1.0.md"))
    assert doc["kind"] == "platform" and doc["required_sections_missing"] == []
    assert r["status"] == "ok" and "Argo CD" in doc["stack"]


def test_the_guide_template_carries_the_platform_rules():
    g = guides.default_guide("architecture")
    assert g.documents["platform"] == guides.DEFAULT_PLATFORM_SECTIONS
    assert g.platform_areas == guides.DEFAULT_PLATFORM_AREAS
    assert {r["id"] for r in g.rules} >= {"P1", "P2", "P3", "P4", "P5", "P6"}
    old = guides.parse_guide('```nexus-guide\n{"kind": "architecture", "documents": {"BRD": ["x"]}}\n```', "architecture")
    assert old.documents["platform"] == guides.DEFAULT_PLATFORM_SECTIONS      # a guide written before keeps the defaults


@pytest.mark.parametrize("skill", ["evaluate", "plan", "apply", "validate"])
def test_every_epav_step_reports_blockers_and_follows_the_platform_document(skill):
    text = (SKILLS / f"{skill}.md").read_text()
    assert "Blockers:" in text and "load_platform" in text
    assert "[BLOCKED]" in text or skill != "evaluate"


def test_blockers_name_who_clears_them():
    text = (SKILLS / "evaluate.md").read_text()
    assert "[ROADBLOCK]" in text and "clears it" in text and "not checked" in text


def test_architect_writes_the_platform_document_and_devops_never_redecides_it():
    assert "ARCH-<PROJECT>-PLATFORM" in (SKILLS / "architect.md").read_text()
    assert "never re-decides" in (SKILLS / "architect.md").read_text()
    assert "load_platform" in (SKILLS / "scaffold.md").read_text() and "load_platform" in (SKILLS / "dev-tasks-planner.md").read_text()
    agent = (ROOT / "tools" / "agents" / "deployment-reviewer.md").read_text()
    assert "platform-departure" in agent and "platform-gap" in agent
