"""record_change_request on mixed and non-ID changes: screens/ADRs/epics kept next to requirement IDs,
JSON list items, CRLF re-saves, architecture rows, the platform document, later parts without a title."""

import asyncio
import importlib.util
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
from mcp.server.fastmcp import FastMCP

from tools.epav import change_request as crm

ROOT = Path(__file__).parent.parent
EXAMPLE = ROOT / "examples" / "clinic-appointments"
ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "t",
       "GIT_COMMITTER_EMAIL": "t@example.com", "PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin"}

pytestmark = pytest.mark.skipif(not shutil.which("git"), reason="git not installed")


def _git(cwd, *args):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, env=ENV)


def _tool(name, **kw) -> dict:
    m = FastMCP("t")
    crm.register_change_request_tools(m)
    return json.loads(asyncio.run(m._tool_manager._tools[name].fn(**kw)))


@pytest.fixture
def careslot(tmp_path, monkeypatch):
    shutil.copytree(EXAMPLE / "docs", tmp_path / "docs", ignore=shutil.ignore_patterns("graphify-out", ".DS_Store"))
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-q", "-m", "baseline")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def _rows(r):
    return {a["task_id"]: a["ids"] for a in r["affected_tasks"]}


def _screen(root, frame):
    dj = json.loads((root / "docs/designs/careslot/design.json").read_text(encoding="utf-8"))
    return next(s for s in dj["screens"] if s["frame"] == frame)


def test_a_changed_screen_stays_in_the_record_when_a_requirement_also_changed(careslot):
    """Before: a frame edit plus an unrelated PRD edit recorded only NFR-SEC-002 — BOOK-002 (traces only the
    Book Appointment screen) was dropped."""
    frame = careslot / "docs/designs/careslot/Frame - Book Appointment.dc.html"
    frame.write_text(frame.read_text(encoding="utf-8") + "\n<p>Bigger slot buttons</p>\n", encoding="utf-8")
    screen = _screen(careslot, frame.name)
    assert "NFR-SEC-002" not in screen["trace_ids"]
    prd = careslot / "docs/requirements/PRD.md"
    prd.write_text(prd.read_text(encoding="utf-8").replace("Sessions expire after 30 minutes", "Sessions expire after 20 minutes"), encoding="utf-8")
    r = _tool("record_change_request", cr_id="CR-020", title="mixed")
    assert r["status"] == "ok"
    assert "NFR-SEC-002" in r["record"]["changed_ids"] and screen["id"] in r["record"]["changed_ids"]
    rows = _rows(r)
    assert screen["id"] in rows["BOOK-002"] and "NFR-SEC-002" in rows["SCHED-003"]


def test_a_screen_edited_for_a_changed_requirement_is_related_not_its_own_change(careslot):
    """A frame redrawn for the story the CR changes: listed as related, its rows re-planned through the story."""
    frame = careslot / "docs/designs/careslot/Frame - Sign In.dc.html"
    frame.write_text(frame.read_text(encoding="utf-8") + "\n<p>Your session ends after 20 minutes</p>\n", encoding="utf-8")
    screen = _screen(careslot, frame.name)
    assert "NFR-SEC-002" in screen["trace_ids"]
    prd = careslot / "docs/requirements/PRD.md"
    prd.write_text(prd.read_text(encoding="utf-8").replace("Sessions expire after 30 minutes", "Sessions expire after 20 minutes"), encoding="utf-8")
    r = _tool("record_change_request", cr_id="CR-021", title="shorter sessions")
    assert r["record"]["changed_ids"] == ["NFR-SEC-002"] and r["record"]["related_ids"] == [screen["id"]]
    assert list(_rows(r)) == ["SCHED-003"]


def test_a_screen_edited_for_a_new_requirement_re_plans_the_rows_that_build_it(careslot):
    """Before: a new FR added to the PRD and to the Book Appointment frame was "related" only, and a new
    FR has no rows yet, so nothing was re-planned — BOOK-002, which builds that screen, was missed."""
    prd = careslot / "docs/requirements/PRD.md"
    text = prd.read_text(encoding="utf-8")
    line = next(l for l in text.splitlines() if l.startswith("| FR-BOOK-003 |"))
    prd.write_text(text.replace(line, line + "\n| FR-BOOK-005 | The booking page shows the clinic's address. | BR-001 | US-002 |"), encoding="utf-8")
    frame = careslot / "docs/designs/careslot/Frame - Book Appointment.dc.html"
    frame.write_text(frame.read_text(encoding="utf-8") + "\n<p>Clinic address (FR-BOOK-005)</p>\n", encoding="utf-8")
    dj = careslot / "docs/designs/careslot/design.json"
    old = '"FR-BOOK-003",\n        "NFR-001"'
    assert old in dj.read_text(encoding="utf-8")
    dj.write_text(dj.read_text(encoding="utf-8").replace(old, '"FR-BOOK-003",\n        "FR-BOOK-005",\n        "NFR-001"', 1), encoding="utf-8")
    r = _tool("record_change_request", cr_id="CR-021", title="address on booking")
    assert r["status"] == "ok" and "FR-BOOK-005" in r["record"]["added_ids"]
    assert "DES-001" in _rows(r).get("BOOK-002", [])


def test_adding_an_id_to_a_design_json_list_changes_only_that_screen(careslot):
    """Before: the previous last item gained a comma and was recorded as changed (NFR-001 → BOOK-001)."""
    dj = careslot / "docs/designs/careslot/design.json"
    t = dj.read_text(encoding="utf-8")
    old = '"FR-BOOK-003",\n        "NFR-001"\n'
    assert old in t
    dj.write_text(t.replace(old, '"FR-BOOK-003",\n        "NFR-001",\n        "FR-BOOK-004"\n'), encoding="utf-8")
    r = _tool("record_change_request", cr_id="CR-022", title="trace")
    assert r["record"]["changed_ids"] == ["DES-001"] and r["record"]["added_ids"] == []
    assert "BOOK-001" not in _rows(r)


def test_a_file_resaved_with_crlf_changes_nothing(careslot):
    """Before: every ID in the PRD was changed and every task row affected."""
    prd = careslot / "docs/requirements/PRD.md"
    prd.write_bytes(prd.read_bytes().replace(b"\n", b"\r\n"))
    r = _tool("record_change_request", cr_id="CR-023", title="crlf")
    assert r["status"] == "no_changes" and r["affected_tasks"] == []


def test_a_crlf_file_with_one_real_edit_records_only_that_edit(careslot):
    prd = careslot / "docs/requirements/PRD.md"
    text = prd.read_text(encoding="utf-8").replace("Sessions expire after 30 minutes", "Sessions expire after 20 minutes")
    prd.write_bytes(text.replace("\n", "\r\n").encode())
    r = _tool("record_change_request", cr_id="CR-024", title="crlf + edit")
    assert r["record"]["changed_ids"] == ["NFR-SEC-002"]


def test_an_architecture_row_that_does_not_start_with_an_id_changes_the_ids_it_cites(careslot):
    """Before: status no_changes. The accounts component row cites US-001, FR-AUTH-001, NFR-SEC-002."""
    a = careslot / "docs/arch-docs/careslot/ARCH-CARESLOT-v1.0.md"
    (a.parent / "ARCH-CARESLOT-v1.1.md").write_text(
        a.read_text(encoding="utf-8").replace("Sign-in, lockout, sessions, roles", "Sign-in, lockout, sessions, roles, two-factor codes"), encoding="utf-8")
    r = _tool("record_change_request", cr_id="CR-025", title="2FA")
    assert r["status"] == "ok"
    assert r["record"]["changed_ids"] == ["FR-AUTH-001", "NFR-SEC-002", "US-001"]
    assert "SCHED-003" in _rows(r)


def test_an_id_added_to_a_covers_line_is_that_id_not_the_whole_epic(careslot):
    adr = careslot / "docs/arch-docs/careslot/ADR-CARESLOT-E002-Schedule-v1.0.md"
    t = adr.read_text(encoding="utf-8")
    line = next(l for l in t.splitlines() if l.startswith("Covers:"))
    adr.write_text(t.replace(line, line + ", US-010"), encoding="utf-8")
    d = crm.diff_ids("HEAD")
    assert d["changed"] == ["US-010"] and "E002" not in d["other"]


def test_an_edit_that_cites_no_id_is_reported_not_called_no_changes(careslot):
    a = careslot / "docs/arch-docs/careslot/ARCH-CARESLOT-v1.0.md"
    t = a.read_text(encoding="utf-8")
    line = next(l for l in t.splitlines() if "**Choice**" in l)
    a.write_text(t.replace(line, line + " (pinned)", 1), encoding="utf-8")
    r = _tool("record_change_request", cr_id="CR-026", title="pin", write=True)
    assert r["status"] == "untraced_changes" and r["files_written"] == []
    assert r["untraced_changes"][0]["file"] == "docs/arch-docs/careslot/ARCH-CARESLOT-v1.0.md"
    assert line.strip() + " (pinned)" in r["untraced_changes"][0]["lines"]


def test_a_platform_document_change_is_recorded_with_its_area_and_devops_rows(careslot):
    """Before: no_changes — platform areas have no IDs. Source Control and CI is named by no task: every
    DevOps row comes out; Container Registry is named by PLAT-001: only PLAT-001."""
    d = careslot / "docs/arch-docs/ARCH-CARESLOT-PLATFORM-v1.0.md"
    d.write_text(d.read_text(encoding="utf-8").replace("- **Choice**: GitHub, with GitHub Actions for CI",
                                       "- **Choice**: GitHub, with GitLab CI runners for CI"), encoding="utf-8")
    r = _tool("record_change_request", cr_id="CR-027", title="CI", write=True)
    assert r["status"] == "ok" and r["record"]["platform_areas"] == ["Source Control and CI"]
    assert set(_rows(r)) == {"EPIC-PLATFORM", "PLAT-001", "PLAT-002"}      # the DevOps rows, not the Data ones
    traced = _tool("trace_tasks", cr_id="CR-027")
    assert traced["platform_areas"] == ["Source Control and CI"] and {a["task_id"] for a in traced["affected_tasks"]} == set(_rows(r))

    _git(careslot, "checkout", "-q", "--", ".")
    t = d.read_text(encoding="utf-8")
    line = next(l for l in t.splitlines() if l.startswith("- **Choice**: GitHub Container Registry"))
    d.write_text(t.replace(line, line + ", kept 90 days"), encoding="utf-8")
    r = _tool("record_change_request", cr_id="CR-028", title="registry")
    assert r["record"]["platform_areas"] == ["Container Registry"] and list(_rows(r)) == ["PLAT-001"]


def test_an_answered_platform_question_changes_the_areas_that_cite_it(careslot):
    d = careslot / "docs/arch-docs/ARCH-CARESLOT-PLATFORM-v1.0.md"
    t = d.read_text(encoding="utf-8")
    line = next(l for l in t.splitlines() if l.startswith("- **OQ-P1**"))
    d.write_text(t.replace(line, line + " Answered: EKS."), encoding="utf-8")
    areas = crm.diff_ids("HEAD")["platform_areas"]
    assert {"Hosting", "Infrastructure as Code", "Database and Backups"} <= set(areas) and "Open Questions" not in areas


def test_a_later_part_needs_no_title(careslot):
    prd = careslot / "docs/requirements/PRD.md"
    prd.write_text(prd.read_text(encoding="utf-8").replace("Sessions expire after 30 minutes", "Sessions expire after 20 minutes"), encoding="utf-8")
    assert _tool("record_change_request", cr_id="CR-029", title="Shorter sessions", write=True)["status"] == "ok"
    _git(careslot, "add", "-A")
    _git(careslot, "commit", "-q", "-m", "part 1")
    frame = careslot / "docs/designs/careslot/Frame - Book Appointment.dc.html"
    frame.write_text(frame.read_text(encoding="utf-8") + "\n<p>Bigger slot buttons</p>\n", encoding="utf-8")
    later = _tool("record_change_request", cr_id="CR-029", base="HEAD~1", write=True)
    assert later["status"] == "ok" and later["new_ids"] == ["DES-001"]
    saved = json.loads((careslot / "docs/change-requests/CR-029.json").read_text(encoding="utf-8"))
    assert saved["title"] == "Shorter sessions" and saved["updates"][-1]["ids"] == ["DES-001"]
    # a new record still needs one
    assert _tool("record_change_request", cr_id="CR-030")["status"] == "invalid"


def test_outside_a_git_repository_the_error_says_so(tmp_path, monkeypatch):
    (tmp_path / "docs" / "requirements").mkdir(parents=True)
    monkeypatch.chdir(tmp_path)
    if subprocess.run(["git", "rev-parse"], capture_output=True).returncode == 0:
        pytest.skip("tmp_path is inside a git repository")
    r = _tool("record_change_request", cr_id="CR-031", title="x")
    assert r["status"] == "git_error" and r["error"].startswith("not a git repository") and "usage" not in r["error"]


def test_long_git_errors_are_cut_at_a_line_and_say_so():
    text = "\n".join(f"line {i} " + "x" * 50 for i in range(200))
    msg = crm._git_message(text)
    assert len(msg) < len(text) and msg.endswith("more characters)") and "line 0 " in msg
    assert crm._git_message("fatal: bad revision 'nope'") == "fatal: bad revision 'nope'"


def test_cr_001_regenerated_from_the_real_diff_gives_the_same_rows(tmp_path, monkeypatch):
    """The example's docs before CR-001 (scripts/build_example.py) → the record keeps the same requirement IDs and
    the same five rows; the screens, ADR and epic edited for those requirements are listed as related."""
    spec = importlib.util.spec_from_file_location("build_example", ROOT / "scripts" / "build_example.py")
    be = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(be)
    repo = tmp_path / "repo"
    be.before_cr_docs(EXAMPLE, repo)
    _git(repo, "init", "-q")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "before CR-001")
    shutil.rmtree(repo / "docs")
    shutil.copytree(EXAMPLE / "docs", repo / "docs", ignore=shutil.ignore_patterns("change-requests", *be._SKIP_NAMES))
    monkeypatch.chdir(repo)
    r = _tool("record_change_request", cr_id="CR-001", title="x")
    stored = json.loads((EXAMPLE / "docs/change-requests/CR-001.json").read_text(encoding="utf-8"))
    assert r["record"]["changed_ids"] == stored["changed_ids"] and r["record"]["added_ids"] == stored["added_ids"]
    assert [a["task_id"] for a in r["affected_tasks"]] == ["BOOK-005", "BOOK-006", "NOTIF-002", "SCHED-004", "SCHED-005"]
    assert {"DES-002", "DES-003", "E003"} <= set(r["record"]["related_ids"])
    os.chdir(tmp_path)
