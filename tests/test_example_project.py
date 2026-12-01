"""The CareSlot example (examples/clinic-appointments) passes nexus's own checks, and its generated
parts are exactly what nexus produces — so the example can't rot."""

import asyncio
import importlib.util
import json
import re
import shutil
from pathlib import Path

import pytest
from mcp.server.fastmcp import FastMCP

from tools.epav import arch_ingest, change_request, design_ingest, task_loader
from tools.epav.formats import guides, tasks
from tools.epav.formats.ids import extract_ids, kind_of

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE = ROOT / "examples" / "clinic-appointments"
DOCS = EXAMPLE / "docs"
PRD = (DOCS / "requirements" / "PRD.md").read_text()
BRD = (DOCS / "requirements" / "BRD.md").read_text()
ARCH = "\n".join(p.read_text() for p in (DOCS / "arch-docs" / "careslot").glob("*.md"))
ROWS = [r for f in sorted((DOCS / "dev-tasks" / "careslot").glob("*.csv")) for r in tasks.read_tasks(f).rows]


def _ids(text, kind):
    return sorted({i for i in extract_ids(text) if kind_of(i) == kind})


def _tool(tool_module, name, cwd, **kw):
    m = FastMCP("t")
    getattr(tool_module, [f for f in dir(tool_module) if f.startswith("register_")][0])(m)
    with pytest.MonkeyPatch.context() as mp:
        mp.chdir(cwd)
        mp.setattr(task_loader.graph_backend, "run_query", lambda q: None)
        return json.loads(asyncio.run(m._tool_manager._tools[name].fn(**kw)))


def test_generated_parts_are_up_to_date():
    spec = importlib.util.spec_from_file_location("build_example", ROOT / "scripts" / "build_example.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    if not shutil.which("git"):
        pytest.skip("git not installed")
    assert mod.main(["--check"]) == 0, "run: python3 scripts/build_example.py"


def test_brd_and_prd_have_the_guides_sections():
    g = guides.load_guide(DOCS / "requirements" / "REQUIREMENTS-GUIDE.md", "requirements")
    assert g.problems == []
    for doc, text in (("BRD", BRD), ("PRD", PRD)):
        heads = {guides.heading_key(h) for h in re.findall(r"(?m)^## .+$", text)}
        missing = [s for s in g.documents[doc] if guides.heading_key(s) not in heads]
        assert missing == [], (doc, missing)


def test_every_success_metric_has_an_id_and_its_data():
    metrics = _ids(BRD, "metric")
    assert metrics == ["MET-001", "MET-002", "MET-003", "MET-004"]
    rows = [l for l in BRD.splitlines() if l.startswith("| MET-")]
    assert len(rows) == 4 and all(len([c for c in r.split("|") if c.strip()]) == 6 for r in rows)   # ID … Measured by, Serves
    traced = {i for r in ROWS for i in extract_ids(r["trace_ids"])}
    assert "MET-001" in traced                                    # the monthly figures (SCHED-004) measure it


def test_every_business_rule_is_served_and_every_story_cites_one():
    brs = _ids(BRD, "business")
    assert brs == [f"BR-00{i}" for i in range(1, 8)]          # BR-007: the move from the old program
    for br in brs:
        assert br in PRD, f"{br} is served by nothing in the PRD"
    stories = re.findall(r"(?ms)^### (US-\d+)[^\n]*\n(.*?)(?=^- AC|^###|^## )", PRD)
    assert len(stories) == 10                     # the check really looked at every story
    for sid, body in stories:
        assert "serves BR-" in body, f"{sid} cites no business rule"


def test_architecture_covers_every_requirement_and_keeps_react_out():
    r = _tool(arch_ingest, "ingest_architecture_doc", EXAMPLE, module="careslot", save_summary=False)
    assert r["status"] == "ok" and r["stack_source"] == "choices"
    assert {"Django", "htmx", "PostgreSQL", "Celery"} <= set(r["stack"]) and "React" not in r["stack"]
    prd_ids = _ids(PRD, "user_story") + _ids(PRD, "functional") + _ids(PRD, "non_functional")
    uncovered = [i for i in prd_ids if i not in ARCH]
    assert uncovered == []


def test_epics_split_the_product_and_match_the_task_files():
    r = _tool(arch_ingest, "ingest_architecture_doc", EXAMPLE, module="careslot", save_summary=False)
    epics = r["epics"]
    assert [(e["id"], e["slug"]) for e in epics] == [("E001", "booking"), ("E002", "schedule"), ("E003", "notifications"),
                                                      ("E004", "platform")]
    need = _ids(PRD, "user_story") + _ids(PRD, "functional")
    covered = [i for e in epics for i in e["covers"] if kind_of(i) in ("user_story", "functional")]
    assert sorted(covered) == sorted(need)                                      # each story / FR in exactly one epic
    platform = next(e for e in epics if e["id"] == "E004")                      # the DevOps / data epic
    assert platform["covers"] == ["US-010", "FR-MIGR-001", "NFR-002", "NFR-004", "NFR-005"]   # + the old program's data
    assert sorted(f.name for f in (DOCS / "dev-tasks" / "careslot").glob("*.csv")) == sorted(f"{e['slug']}-tasks.csv" for e in epics)


def test_requirements_are_product_wide():
    assert sorted(p.name for p in (DOCS / "requirements").iterdir() if p.is_file()) == ["BRD.md", "PRD.md", "REQUIREMENTS-GUIDE.md"]


def test_design_is_clean_and_covers_every_story():
    stories = [s for s in _ids(PRD, "user_story") if s != "US-010"]   # US-010 has no screen: the import runs on launch eve
    r = _tool(design_ingest, "ingest_design_export", EXAMPLE, module="careslot", requirement_ids=stories)
    assert r["status"] == "ok" and r["findings"] == []
    screens = r["manifest"]["screens"]
    assert len(screens) == 4 and all(s["component"] for s in screens)
    assert r["manifest"]["unmatched_colours"] == {}
    assert set(stories) <= {i for s in screens for i in s["trace_ids"]}


def test_every_task_loads_and_every_requirement_has_a_task():
    for f in sorted((DOCS / "dev-tasks" / "careslot").glob("*.csv")):
        for row in tasks.read_tasks(f).rows:
            r = _tool(task_loader, "load_task", EXAMPLE, csv_path=str(f.relative_to(EXAMPLE)), task_id=row["task_id"])
            assert r["status"] == "found", (f.name, row["task_id"], r.get("empty_fields"))
    traced = {i for r in ROWS for i in extract_ids(r["trace_ids"])}
    needed = _ids(PRD, "user_story") + _ids(PRD, "functional")
    assert [i for i in needed if i not in traced] == []


def test_cr_001_records_exactly_its_changes_and_tasks():
    record = json.loads((DOCS / "change-requests" / "CR-001.json").read_text())
    assert record["changed_ids"] == ["FR-NOTIF-001", "FR-REPORT-001", "US-005", "US-009"]   # US-009: AC-017 under it
    assert record["added_ids"] == ["AC-016", "AC-017", "FR-BOOK-004"]
    assert record["removed_ids"] == []
    r = _tool(change_request, "trace_tasks", EXAMPLE, cr_id="CR-001")
    assert [a["task_id"] for a in r["affected_tasks"]] == ["BOOK-005", "BOOK-006", "NOTIF-002", "SCHED-004", "SCHED-005"]
    untouched = [t["task_id"] for t in ROWS if not t["task_id"].startswith("EPIC-")
                 and t["task_id"] not in {a["task_id"] for a in r["affected_tasks"]}]
    assert len(untouched) == 13                   # the pages say "13 others untouched"


def test_client_pack_zip_is_what_the_team_gets_on_day_one():
    import zipfile
    pack = ROOT / "examples" / "careslot-client-pack"
    names = set(zipfile.ZipFile(ROOT / "public" / "careslot-client-pack.zip").namelist())
    # unzipped in the repository root, the files land where the commands read them
    assert "docs/requirements/sources/kickoff-notes.md" in names and "docs/designs/design-system/tokens.css" in names
    assert all(n.startswith(("docs/requirements/sources/", "docs/designs/design-system/")) for n in names)
    assert not any("later" in n for n in names)                           # the change request arrives later
    assert (pack / "later" / "cr-001-client-email.md").is_file()
    assert (pack / "design-system" / "tokens.css").read_text() == (DOCS / "designs" / "design-system" / "tokens.css").read_text()


def test_developer_start_zip_is_careslot_where_developers_start():
    """public/careslot-developer-start.zip — the developer training's starting point: the whole
    repository (no caches or tool output), Day 0 built, BOOK-001 ready, the checks listed for /validate."""
    import io
    import zipfile
    z = zipfile.ZipFile(ROOT / "public" / "careslot-developer-start.zip")
    names = set(z.namelist())
    assert {"AGENTS.md", "manage.py", "careslot/mock_data.py", "docs/dev-tasks/careslot/booking-tasks.csv"} <= names
    assert not any(p in n for n in names for p in ("__pycache__", "graphify-out", ".venv/", "db.sqlite3", ".ruff_cache"))
    assert "## Commands" in z.read("AGENTS.md").decode()
    import csv
    reader = csv.DictReader(io.StringIO(z.read("docs/dev-tasks/careslot/booking-tasks.csv").decode()))
    book = {r["TASK_ID"]: r for r in reader}
    assert book["BOOK-001"]["STATUS"] == "To Do" and book["BOOK-001"]["DEPENDENCIES"] == "None"
    # no criterion a unit test can't check: the load target is measured on staging, not in BOOK-001
    assert not any(line.strip().startswith("- p95") for line in book["BOOK-001"]["ACCEPTANCE_CRITERIA"].splitlines())
    assert book["BOOK-002"]["DEPENDENCIES"] == "BOOK-001"                                          # the task done alone


@pytest.mark.parametrize("role,must_have,must_not", [
    ("architect", "docs/requirements/PRD.md", "docs/arch-docs/careslot/"),
    ("designer", "docs/arch-docs/careslot/ARCH-CARESLOT-v1.0.md", "docs/designs/careslot/"),
    ("techlead", "docs/designs/careslot/design.json", "docs/dev-tasks/"),
])
def test_role_start_zips_hold_only_what_was_written_before_that_role(role, must_have, must_not):
    import zipfile
    names = zipfile.ZipFile(ROOT / "public" / f"careslot-{role}-start.zip").namelist()
    assert "docs/requirements/sources/kickoff-notes.md" in names and must_have in names
    assert not any(n.startswith(must_not) for n in names)
    assert not any(n.endswith(".py") for n in names)                       # no code before the scaffold


def test_data_engineer_start_zip_has_the_booking_rules_built():
    """PLAT-004's import needs BOOK-004's double-booking rule: the start has BOOK-001/003/004 built and Done."""
    import csv
    import io
    import zipfile
    z = zipfile.ZipFile(ROOT / "public" / "careslot-data-engineer-start.zip")
    names = set(z.namelist())
    assert {"booking/services.py", "booking/migrations/0003_appointment_one_booking_per_slot.py",
            "docs/requirements/sources/old-system/appointments.csv"} <= names
    book = {r["TASK_ID"]: r["STATUS"] for r in csv.DictReader(io.StringIO(z.read("docs/dev-tasks/careslot/booking-tasks.csv").decode()))}
    assert [book[t] for t in ("BOOK-001", "BOOK-003", "BOOK-004")] == ["Done"] * 3 and book["BOOK-002"] == "To Do"


def test_every_role_guide_has_its_training():
    pub = ROOT / "public"
    for page, anchors in {"product-guide": ["training"], "architect-guide": ["training"], "designer-guide": ["training"],
                          "devops-guide": ["training"], "data-guide": ["training-engineer", "training-analyst"]}.items():
        html = (pub / f"{page}.html").read_text()
        for a in anchors:
            assert f'id="{a}"' in html, (page, a)
    for page in ("developer-guide", "techlead-guide"):
        assert (pub / f"{page}.html").is_file()
    assert not list(pub.glob("*-training.html"))                             # one page per role, named <role>-guide
