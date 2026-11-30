"""The CareSlot client pack's made-up export of the old booking program (PLAT-004's input)."""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACK = ROOT / "examples" / "careslot-client-pack" / "old-system"
_spec = importlib.util.spec_from_file_location("make_old_system_export", ROOT / "scripts" / "make_old_system_export.py")
gen = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gen)


def test_committed_export_is_what_the_script_writes(tmp_path):
    counts = gen.write(tmp_path)
    assert counts == {"doctors.csv": 31, "patients.csv": 14930, "appointments.csv": 6688}
    for name in counts:
        assert (tmp_path / name).read_bytes() == (PACK / name).read_bytes(), f"run python3 scripts/make_old_system_export.py ({name})"


def test_export_keeps_the_problems_the_guide_measures():
    patients = (PACK / "patients.csv").read_bytes()
    try:
        patients.decode("utf-8")
        raise AssertionError("patients.csv must stay Windows-1252, like the old program writes it")
    except UnicodeDecodeError:
        pass
    assert "Muñoz".encode("cp1252") in patients
    appts = (PACK / "appointments.csv").read_bytes()
    assert appts.count(b"\n") - 1 > 6688                       # line breaks inside REASON: lines ≠ rows
    assert b"LIM-R" in (PACK / "doctors.csv").read_bytes() and b",N\r\n" in (PACK / "doctors.csv").read_bytes()
    assert (PACK / "README.md").is_file()
