"""ingest_design_export on the CareSlot designs: stable IDs across a rename, D2 without requirement_ids,
D3 on a design-system folder, D6 breakpoints and D8 assets."""

import asyncio
import json
import re
import shutil
from pathlib import Path

import pytest
from mcp.server.fastmcp import FastMCP

from tools.epav import design_ingest

EXAMPLE = Path(__file__).parent.parent / "examples" / "clinic-appointments"


@pytest.fixture
def careslot(tmp_path, monkeypatch):
    monkeypatch.delenv("TYPESAFE_API_KEY", raising=False)
    shutil.copytree(EXAMPLE / "docs", tmp_path / "docs", ignore=shutil.ignore_patterns("graphify-out", ".DS_Store"))
    monkeypatch.chdir(tmp_path)
    return tmp_path


def _ingest(**kw) -> dict:
    m = FastMCP("t")
    design_ingest.register_design_ingest_tool(m)
    return json.loads(asyncio.run(m._tool_manager._tools["ingest_design_export"].fn(**kw)))


def _rules(r):
    return {f["rule"]: f for f in r["findings"]}


def test_a_renamed_frame_keeps_its_screen_id(careslot):
    """Before: Sign In → Log In became DES-005, DES-004 vanished, nothing was reported."""
    d = careslot / "docs/designs/careslot"
    (d / "Frame - Sign In.dc.html").rename(d / "Frame - Log In.dc.html")
    r = _ingest(module="careslot")
    screens = {s["name"]: s for s in r["manifest"]["screens"]}
    assert screens["Log In"]["id"] == "DES-004" and screens["Log In"]["component"]
    assert r["screen_changes"] == {"renamed": [{"id": "DES-004", "from": "Sign In", "to": "Log In"}], "gone": []}
    assert "D7" not in _rules(r)


def test_a_frame_that_is_gone_is_reported(careslot):
    d = careslot / "docs/designs/careslot"
    (d / "Frame - Sign In.dc.html").unlink()
    r = _ingest(module="careslot")
    assert r["screen_changes"]["gone"] == [{"id": "DES-004", "name": "Sign In"}]


def test_d2_runs_without_requirement_ids(careslot):
    """Before: D2 ran only when requirement_ids was passed, so /design VALIDATE and /scaffold never saw it."""
    d = careslot / "docs/designs/careslot"
    (d / "Frame - Book Appointment.dc.html").unlink()
    r = _ingest(module="careslot")
    d2 = _rules(r)["D2"]
    assert d2["severity"] == "FIX NOW"
    for i in ("US-002", "US-003", "FR-BOOK-001", "FR-BOOK-002"):
        assert i in d2["message"]
    # confirmed UI IDs keep the guide's BLOCKER
    assert _ingest(module="careslot", requirement_ids=["US-002"])["status"] == "blocked"


def test_a_no_screen_line_clears_d2(careslot):
    prd = careslot / "docs/requirements/PRD.md"   # the example's PRD carries the line: take it out first
    prd.write_text("".join(l for l in prd.read_text(encoding="utf-8").splitlines(keepends=True) if "No screen:" not in l), encoding="utf-8")
    r = _ingest(module="careslot")
    assert "US-010" in _rules(r)["D2"]["message"] and "FR-MIGR-001" in _rules(r)["D2"]["message"]
    (careslot / "docs/designs/careslot/notes.md").write_text("No screen: US-010, FR-MIGR-001 (the import runs on launch eve)\n", encoding="utf-8")
    r = _ingest(module="careslot")
    assert r["status"] == "ok" and r["findings"] == []


def test_a_design_system_folder_is_not_told_its_screens_come_from_an_export(careslot):
    """Before: D3 "screens come only from the code export" — there is no code export."""
    d3 = _rules(_ingest(module="design-system"))["D3"]
    assert "design system" in d3["message"] and "screens come only from the code export" not in d3["message"]


def test_d6_breakpoints_when_the_requirements_ask_for_phone_and_desktop(careslot):
    """Before: D6 was in the guide but never computed. CareSlot's personas table asks for both
    ("Mobile first, desktop too" / "Desktop"); its frames have width @media rules, so D6 passes."""
    prd = careslot / "docs/requirements/PRD.md"
    assert design_ingest.asks_for_mobile_and_desktop(prd.read_text(encoding="utf-8"))
    assert not design_ingest.asks_for_mobile_and_desktop("Stores the patient's mobile number. Desk staff only.")
    assert "D6" not in _rules(_ingest(module="careslot"))
    for f in (careslot / "docs/designs/careslot").glob("Frame - *.html"):
        f.write_text(re.sub(r"@media[^{]*\{", "@supports (display: grid) {", f.read_text(encoding="utf-8")), encoding="utf-8")
    d6 = _rules(_ingest(module="careslot"))["D6"]
    assert "Sign In" in d6["message"] and d6["severity"] == "FIX NOW"
    f = careslot / "docs/designs/careslot/Frame - Sign In.dc.html"
    f.write_text(f.read_text(encoding="utf-8") + "\n<!-- One layout serves all widths. -->\n", encoding="utf-8")
    assert "Sign In" not in _rules(_ingest(module="careslot"))["D6"]["message"]


def test_d8_assets_outside_assets_folder(careslot):
    """Before: D8 was in the guide but never computed."""
    assert "D8" not in _rules(_ingest(module="careslot"))
    f = careslot / "docs/designs/careslot/Frame - Sign In.dc.html"
    f.write_text(f.read_text(encoding="utf-8").replace('src="assets/careslot-logo.svg"', 'src="https://cdn.example.com/logo.png"', 1), encoding="utf-8")
    (careslot / "docs/designs/careslot/hero.png").write_bytes(b"\x89PNG")
    d8 = _rules(_ingest(module="careslot"))["D8"]
    assert "https://cdn.example.com/logo.png" in d8["message"] and "hero.png" in d8["message"]
