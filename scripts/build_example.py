"""
Regenerate the generated parts of examples/clinic-appointments with nexus's own tools, so they are
never hand-edited and can't drift from what nexus would produce.

    python3 scripts/build_example.py           # write them
    python3 scripts/build_example.py --check   # regenerate into a temp copy; exit 1 if anything differs

Generated:
  - the guides and BRD/PRD templates, exactly as `nexus init` writes them
  - docs/designs/careslot/design.json            (ingest_design_export)
  - TRACE_IDS in docs/dev-tasks/careslot/*.csv   (trace_tasks)
  - docs/change-requests/CR-001.json                 (record_change_request, from a real git diff:
    the docs as they were before CR-001 are committed in a temporary repo, then the current docs
    are put back and diffed)
Hand-written: the BRD, PRD, architecture doc + ADRs, design frames/tokens/export, task rows.
"""

import argparse
import filecmp
import re
import os
import shutil
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tools.epav import change_request as crm  # noqa: E402
from tools.epav import design_ingest  # noqa: E402
from tools.epav.formats import cr as cr_format  # noqa: E402
from tools.epav.formats import design as design_format  # noqa: E402
from tools.epav.formats import ids, tasks  # noqa: E402

EXAMPLE = ROOT / "examples" / "clinic-appointments"
PACK = ROOT / "examples" / "careslot-client-pack"
PACK_ZIP = ROOT / "public" / "careslot-client-pack.zip"
# The developer training starts from the example as it is: Day 0 built, tasks planned, BOOK-001 To Do.
DEV_ZIP = ROOT / "public" / "careslot-developer-start.zip"
# Role trainings that start before the code exists: the client pack plus only what was written before that
# role's step — the example's files under these prefixes, as they were before CR-001 (which arrives a month into the
# build, after the tasks are planned). Unzipped in an empty repository root.
ROLE_STARTS = {
    "architect": ("docs/requirements/",),
    "designer": ("docs/requirements/", "docs/arch-docs/"),
    "techlead": ("docs/requirements/", "docs/arch-docs/", "docs/designs/"),
}
ROLE_ZIP = {role: ROOT / "public" / f"careslot-{role}-start.zip" for role in ROLE_STARTS}
# The data engineer's training starts later: BOOK-001/003/004 built (written with nexus, checked on PostgreSQL).
DATA_OVERLAY = ROOT / "examples" / "careslot-training" / "data-engineer"
DATA_OVERLAY_DONE = ("BOOK-001", "BOOK-003", "BOOK-004")
DATA_ZIP = ROOT / "public" / "careslot-data-engineer-start.zip"
# Each start zip's README.md: what that zip holds and the role's next step (the example's own README describes the
# finished example and links paths a trainee's copy doesn't have).
TRAINING = ROOT / "examples" / "careslot-training"
START_README = {role: TRAINING / role / "README.md" for role in ("developer", "data-engineer", *ROLE_STARTS)}
_SKIP_NAMES = ("__pycache__", ".ruff_cache", ".DS_Store", "node_modules", ".venv", "db.sqlite3", "graphify-out")
_COPY_SKIP = shutil.ignore_patterns("__pycache__", ".ruff_cache", ".DS_Store", "node_modules", ".venv", "db.sqlite3", "graphify-out")
MODULE = "careslot"
TEMPLATES = {  # same mapping as nexus_cli._GUIDES (minus CODEOWNERS), plus .graphifyignore
    "docs/requirements/REQUIREMENTS-GUIDE.md": "REQUIREMENTS-GUIDE.md",
    "docs/arch-docs/ARCHITECTURE-GUIDE.md": "ARCHITECTURE-GUIDE.md",
    "docs/designs/DESIGN-GUIDE.md": "DESIGN-GUIDE.md",
    "docs/requirements/templates/BRD-TEMPLATE.md": "BRD-TEMPLATE.md",
    "docs/requirements/templates/PRD-TEMPLATE.md": "PRD-TEMPLATE.md",
    ".graphifyignore": "graphifyignore",  # what nexus init writes for graph users (nexus_cli._write_ignores)
}
CR = {"id": "CR-001", "title": "SMS reminder 2 hours before (was 24); cancellation reason required",
      "date": "2026-11-30",
      "reason": "Clinic manager: 24-hour reminders were forgotten by the next day; no-show reasons are needed for the monthly report."}

# The docs as they were before CR-001: (file, text now, text before).
BEFORE_CR_001 = [
    ("docs/requirements/PRD.md", "| Version | 1.1 |", "| Version | 1.0 |"),
    ("docs/requirements/PRD.md", "| Date | 2026-11-30 |", "| Date | 2026-11-23 |"),
    ("docs/requirements/PRD.md",
     "made up.\n     v1.1 includes change request CR-001 (see docs/change-requests/CR-001.json). -->", "made up. -->"),
    ("docs/requirements/PRD.md",
     '- AC-016 A cancellation reason must be chosen before cancelling ("Reason is required"). *(added by CR-001)*\n', ""),
    ("docs/requirements/PRD.md", "- AC-017 The report also counts last month's cancellations per reason. *(added by CR-001)*\n", ""),
    ("docs/requirements/PRD.md",
     "per clinic and per doctor, and the count of cancellations per reason *(reasons added by CR-001)*; staff see",
     "per clinic and per doctor; staff see"),
    ("docs/requirements/PRD.md",
     "| FR-BOOK-004 | A cancellation reason (from a fixed list) is required to cancel. *(added by CR-001)* | BR-005 | US-005 |\n", ""),
    ("docs/requirements/PRD.md",
     "An SMS reminder is sent 2 hours before each appointment. *(changed by CR-001: was 24 hours)*",
     "An SMS reminder is sent 24 hours before each appointment."),
    ("docs/requirements/PRD.md", "D -. 2 h before .->", "D -. 24 h before .->"),
    ("docs/requirements/PRD.md", "E --> F[Cancel with reason]", "E --> F[Cancel]"),
    ("docs/requirements/PRD.md",
     "| 4 | Since CR-001 the reminder arrives 2 hours before the visit — exactly when online cancelling closes (BR-005), "
     "so the SMS can't offer a working cancel link. Move the cut-off, send the reminder earlier, or make the SMS link "
     "call the front desk? *(raised by CR-001)* | Clinic manager | Before the reminder task ships |\n", ""),
    ("docs/requirements/PRD.md", "FR-BOOK-001 – FR-BOOK-004,", "FR-BOOK-001 – FR-BOOK-003,"),
    ("docs/arch-docs/careslot/ARCH-CARESLOT-v1.0.md", "| Version | 1.0 (updated for CR-001 on 2026-11-30) |", "| Version | 1.0 |"),
    ("docs/arch-docs/careslot/ARCH-CARESLOT-v1.0.md", "| Sources | BRD.md v1.0, PRD.md v1.1 |", "| Sources | BRD.md v1.0, PRD.md v1.0 |"),
    ("docs/arch-docs/careslot/ARCH-CARESLOT-v1.0.md", "Book, cancel (with reason),", "Book, cancel,"),
    ("docs/arch-docs/careslot/ARCH-CARESLOT-v1.0.md", "FR-BOOK-002, FR-BOOK-003, FR-BOOK-004 |", "FR-BOOK-002, FR-BOOK-003 |"),
    ("docs/arch-docs/careslot/ARCH-CARESLOT-v1.0.md", "status (booked / cancelled / no_show), cancel_reason |",
     "status (booked / cancelled / no_show) |"),
    ("docs/arch-docs/careslot/ARCH-CARESLOT-v1.0.md", "due, no_shows, cancellations by reason |", "due, no_shows |"),
    ("docs/arch-docs/careslot/ARCH-CARESLOT-v1.0.md",
     "; cancel_reason required when status = cancelled — FR-BOOK-004", ""),
    ("docs/arch-docs/careslot/ADR-CARESLOT-E003-Notifications-v1.0.md",
     "Accepted (updated by CR-001: reminder moved from 24 h to 2 h before the appointment)", "Accepted"),
    ("docs/arch-docs/careslot/ADR-CARESLOT-E001-Booking-v1.0.md", "FR-BOOK-003, FR-BOOK-004\n", "FR-BOOK-003\n"),
    ("docs/designs/careslot/Frame - My Appointments.dc.html", "US-006, FR-BOOK-004, FR-NOTIF-001", "US-006, FR-NOTIF-001"),
    ("docs/designs/careslot/Frame - Clinic Schedule.dc.html",
     "  <h3>Cancellations by reason</h3>\n  <table><tr><th>Feeling better</th><th>Can't make it</th><th>Booked elsewhere</th></tr>\n"
     "    <tr><td>18</td><td>31</td><td>6</td></tr></table>\n", ""),
    ("docs/designs/careslot/Frame - My Appointments.dc.html", "Reminder by SMS 2 hours before", "Reminder by SMS 24 hours before"),
    ("docs/designs/careslot/Frame - My Appointments.dc.html",
     "    <label>Reason for cancelling<select><option>Feeling better</option><option>Can't make it</option>"
     "<option>Booked elsewhere</option></select></label>\n    <p class=\"err\">Reason is required</p>\n", ""),
]


@contextmanager
def _cwd(path: Path):
    old = Path.cwd()
    os.chdir(path)
    try:
        yield
    finally:
        os.chdir(old)


def build_templates(root: Path) -> None:
    for rel, name in TEMPLATES.items():
        dst = root / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / "tools" / "templates" / name, dst)


def build_design(root: Path) -> design_format.DesignManifest:
    src = root / "docs" / "designs" / MODULE
    out = src / "design.json"
    previous = design_format.read_manifest(out) if out.is_file() else None
    manifest, _ = design_ingest.build_manifest(src, MODULE, previous, sources=[f"docs/designs/{MODULE}"])
    design_format.write_manifest(out, manifest)
    return manifest


def build_traces(root: Path) -> None:
    for f in sorted((root / "docs" / "dev-tasks" / MODULE).glob("*.csv")):
        tf = tasks.read_tasks(f)
        proposal = {p["task_id"]: p["proposed"] for p in crm.propose_trace_ids(f)}
        for r in tf.rows:
            r["trace_ids"] = ids.format_id_list(proposal.get(r.get("task_id", ""), []))
        tasks.write_tasks(f, tf.rows, tf.extra_columns)


def _git(cwd: Path, *args: str) -> None:
    env = dict(os.environ, GIT_AUTHOR_NAME="nexus example", GIT_AUTHOR_EMAIL="example@invalid",
               GIT_COMMITTER_NAME="nexus example", GIT_COMMITTER_EMAIL="example@invalid")
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, env=env)


def before_cr_docs(root: Path, repo: Path) -> None:
    """repo/docs = root's docs as they were before CR-001 (no change-requests, no dev tasks re-planned)."""
    shutil.copytree(root / "docs", repo / "docs", ignore=shutil.ignore_patterns("change-requests", *_SKIP_NAMES))
    undo_cr_001(repo)


def undo_cr_001(repo: Path) -> None:
    """Turn repo/docs (the docs as they are now) back into the docs as they were before CR-001."""
    for rel, now, before in BEFORE_CR_001:
        p = repo / rel
        text = p.read_text(encoding="utf-8")
        if text.count(now) != 1:
            raise SystemExit(f"build_example: expected exactly one {now[:60]!r} in {rel} — update BEFORE_CR_001")
        p.write_text(text.replace(now, before), encoding="utf-8", newline="\n")
    (repo / "docs" / "designs" / MODULE / "design.json").unlink()   # the importer keeps confirmed links
    build_design(repo)                                   # design.json as it was before CR-001


def build_cr(root: Path) -> cr_format.ChangeRequest:
    with tempfile.TemporaryDirectory(prefix="nexus-example-cr-") as tmp:
        repo = Path(tmp)
        before_cr_docs(root, repo)
        _git(repo, "init", "-q")
        _git(repo, "add", "-A")
        _git(repo, "commit", "-q", "-m", "before CR-001")
        shutil.rmtree(repo / "docs")
        shutil.copytree(root / "docs", repo / "docs", ignore=shutil.ignore_patterns("change-requests", *_SKIP_NAMES))
        with _cwd(repo):
            d = crm.diff_ids("HEAD")
    record = crm.record_from_diff(CR["id"], CR["title"], CR["date"], d, CR["reason"])   # + related_ids
    cr_format.write_cr(root / "docs" / "change-requests" / f"{CR['id']}.json", record)
    return record


def build(root: Path) -> None:
    build_templates(root)
    build_design(root)
    build_traces(root)
    build_cr(root)


def build_pack(example: Path, pack: Path) -> None:
    """The client pack's design system is the example's (one source)."""
    dst = pack / "design-system"
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(example / "docs" / "designs" / "design-system", dst, ignore=_COPY_SKIP)


def _pack_target(rel: Path) -> str:
    """Where a pack file lands in the project: the zip is unzipped in the repository root, so its
    paths are the project's (notes → docs/requirements/sources/, design system → docs/designs/)."""
    if rel.parts[0] == "design-system":
        return Path("docs/designs", *rel.parts).as_posix()
    return Path("docs/requirements/sources", *rel.parts).as_posix()


_LOCAL_OUTPUT = {"graphify-out", "__pycache__", ".DS_Store", ".ruff_cache", ".pytest_cache", "node_modules", ".venv"}


def _git_list(src: Path, *paths: str) -> list[str]:
    """The git-tracked files under `src`, relative to it. Only tracked files ship: an untracked file (a stray, local
    tool output) never lands in a zip, and `--check` names it (`_strays`)."""
    out = subprocess.run(["git", "ls-files", "-z", "--", *(paths or (".",))], cwd=src, check=True,
                         capture_output=True).stdout.decode()
    return sorted(r for r in out.split("\0") if r and not _LOCAL_OUTPUT & set(Path(r).parts))


def _git_files(src: Path, *paths: str, read_from: Path | None = None) -> dict[str, bytes]:
    """`_git_list(src)` with each file's bytes, read from `read_from` (a scratch copy in --check) or `src`."""
    base = read_from or src
    return {r: (base / r).read_bytes() for r in _git_list(src, *paths) if (base / r).is_file()}


def _strays() -> list[str]:
    """Untracked (not ignored) files in the folders the zips are built from — they would not ship."""
    dirs = [str(d.relative_to(ROOT)) for d in (EXAMPLE, PACK, TRAINING)]
    out = subprocess.run(["git", "ls-files", "-z", "--others", "--exclude-standard", "--", *dirs], cwd=ROOT,
                         check=True, capture_output=True).stdout.decode()
    return [f"(untracked, in no zip — git add or delete it) {r}" for r in sorted(out.split("\0")) if r]


def pack_zip_bytes(pack: Path) -> bytes:
    """careslot-client-pack.zip — what the team receives on day one (no later/), byte-for-byte
    reproducible (sorted entries, fixed timestamps). Unzipped in the repository root."""
    import io
    import zipfile
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for rel, data in sorted(_git_files(PACK, read_from=pack).items()):
            if Path(rel).parts[0] == "later":                                  # the CR email arrives later
                continue
            info = zipfile.ZipInfo(_pack_target(Path(rel)), date_time=(2026, 11, 23, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, data)
    return buf.getvalue()


def _zip(files: dict[str, bytes]) -> bytes:
    """A byte-for-byte reproducible zip: sorted entries, fixed timestamps, 0644."""
    import io
    import zipfile
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name in sorted(files):
            info = zipfile.ZipInfo(name, date_time=(2026, 12, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, files[name])
    return buf.getvalue()


def _pack_sources(pack: Path = PACK) -> dict[str, bytes]:
    """The client pack at its project paths (no later/: the change request arrives mid-build)."""
    return {_pack_target(Path(rel)): data for rel, data in _git_files(PACK, read_from=pack).items()
            if Path(rel).parts[0] != "later"}


def dev_files(example: Path, pack: Path) -> dict[str, bytes]:
    """The team repository as developers receive it: the client pack's notes and old-system export (the real
    repository has them from day one) plus the example's tracked files (git ls-files: no caches, no build
    output, no local tool output), with the start README instead of the finished example's."""
    return {**_pack_sources(pack), **_git_files(example), "README.md": START_README["developer"].read_bytes()}


def dev_zip_bytes(example: Path, pack: Path = PACK) -> bytes:
    """careslot-developer-start.zip — unzipped in an empty repository root."""
    return _zip(dev_files(example, pack))


def data_engineer_zip_bytes(example: Path, pack: Path = PACK, overlay: Path = DATA_OVERLAY) -> bytes:
    """careslot-data-engineer-start.zip — the developer start with BOOK-001/003/004 built (the overlay's tracked
    files, its README included) and marked Done: PLAT-004's import needs the double-booking rule BOOK-004 adds."""
    files = dev_files(example, pack)
    files.update(_git_files(overlay))
    rel = "docs/dev-tasks/careslot/booking-tasks.csv"
    with tempfile.TemporaryDirectory() as tmp:
        csv_path = Path(tmp) / "booking-tasks.csv"
        csv_path.write_bytes(files[rel])
        for task_id in DATA_OVERLAY_DONE:
            tasks.set_cells(csv_path, task_id, {"status": "Done"})
        tasks.set_cells(csv_path, "EPIC-BOOKING", {"status": "In Progress"})   # some of its tasks Done, not all
        files[rel] = csv_path.read_bytes()
    return _zip(files)


def role_files(example: Path, pack: Path, role: str) -> dict[str, bytes]:
    """The client pack plus the example's tracked docs under the role's prefixes, as they were before CR-001
    (CR-001 arrives after the tasks are planned, so no upstream role has seen it), and the role's start README."""
    docs = {r: d for r, d in _git_files(example, "docs").items() if not r.startswith("docs/change-requests/")}
    with tempfile.TemporaryDirectory(prefix="nexus-example-role-") as tmp:
        repo = Path(tmp)
        for r, data in docs.items():
            (repo / r).parent.mkdir(parents=True, exist_ok=True)
            (repo / r).write_bytes(data)
        undo_cr_001(repo)
        before = {r: (repo / r).read_bytes() for r in docs if r.startswith(ROLE_STARTS[role])}
    return {**_pack_sources(pack), **before, "README.md": START_README[role].read_bytes()}


def role_zip_bytes(example: Path, pack: Path, role: str) -> bytes:
    """careslot-<role>-start.zip — unzipped in an empty repository root."""
    return _zip(role_files(example, pack, role))


def _zip_diff(path: Path, built: bytes) -> list[str]:
    """[] when the committed zip holds what was just built: the same entries, times, modes and file bytes. The
    compressed bytes are not compared — zlib builds may deflate differently (Windows' Python vs Linux's)."""
    import io
    import zipfile
    if not path.is_file():
        return [f"{path.relative_to(ROOT).as_posix()} (missing)"]
    if path.read_bytes() == built:
        return []
    entries = lambda z: {i.filename: (i.date_time, i.external_attr, z.read(i)) for i in z.infolist()}  # noqa: E731
    with zipfile.ZipFile(path) as old, zipfile.ZipFile(io.BytesIO(built)) as new:
        a, b = entries(old), entries(new)
    names = sorted(n for n in a.keys() | b.keys() if a.get(n) != b.get(n))
    return [f"{path.relative_to(ROOT).as_posix()}: {', '.join(names[:5])}"] if names else []


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true", help="regenerate into a temp copy and compare")
    args = ap.parse_args(argv)
    if not args.check:
        build(EXAMPLE)
        build_pack(EXAMPLE, PACK)
        PACK_ZIP.write_bytes(pack_zip_bytes(PACK))
        DEV_ZIP.write_bytes(dev_zip_bytes(EXAMPLE))
        DATA_ZIP.write_bytes(data_engineer_zip_bytes(EXAMPLE))
        for role in ROLE_STARTS:
            ROLE_ZIP[role].write_bytes(role_zip_bytes(EXAMPLE, PACK, role))
        zips = [PACK_ZIP, DEV_ZIP, DATA_ZIP, *ROLE_ZIP.values()]
        print(f"rebuilt generated parts of {EXAMPLE.relative_to(ROOT)} and {PACK.relative_to(ROOT)}, and "
              f"{len(zips)} zips: " + ", ".join(str(z.relative_to(ROOT)) for z in zips))
        strays = _strays()
        if strays:
            print("not shipped:\n  " + "\n  ".join(strays), file=sys.stderr)
        return 0

    def tree_diff(built: Path, committed: Path) -> list[str]:
        files = lambda d: {p.relative_to(d) for p in d.rglob("*") if p.is_file() and "__pycache__" not in p.parts  # noqa: E731
                           and p.name not in (".DS_Store", "db.sqlite3") and ".ruff_cache" not in p.parts and "graphify-out" not in p.parts}
        a, b = files(built), files(committed)
        changed = [str(r) for r in sorted(a & b) if not filecmp.cmp(built / r, committed / r, shallow=False)]
        return changed + [f"(missing) {r}" for r in sorted(a - b)] + [f"(extra) {r}" for r in sorted(b - a)]

    with tempfile.TemporaryDirectory(prefix="nexus-example-check-") as tmp:
        copy, pack = Path(tmp) / "example", Path(tmp) / "pack"
        shutil.copytree(EXAMPLE, copy, ignore=_COPY_SKIP)
        build(copy)
        shutil.copytree(PACK, pack, ignore=_COPY_SKIP)
        build_pack(copy, pack)
        diffs = tree_diff(copy, EXAMPLE) + [f"client-pack/{d}" for d in tree_diff(pack, PACK)]
        new = _zip_diff(PACK_ZIP, pack_zip_bytes(pack)) + _zip_diff(DEV_ZIP, dev_zip_bytes(EXAMPLE))
        new += _zip_diff(DATA_ZIP, data_engineer_zip_bytes(EXAMPLE))
        for role in ROLE_STARTS:
            new += _zip_diff(ROLE_ZIP[role], role_zip_bytes(EXAMPLE, PACK, role))
        new += _strays()
    if diffs or new:
        print("example out of date — run python3 scripts/build_example.py:\n  " + "\n  ".join(diffs + new), file=sys.stderr)
        return 1
    print("example up to date")
    return 0


if __name__ == "__main__":
    sys.exit(main())
