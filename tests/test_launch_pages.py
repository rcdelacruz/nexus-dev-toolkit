"""scripts/launch_pages.py: the launch wording reaches the README, the example READMEs and the CareSlot zips."""
import importlib.util
import io
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("launch_pages", ROOT / "scripts" / "launch_pages.py")
lp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(lp)

HOST, REF = "https://nexus.coderstudio.co", "main"


def _markdown():
    return [ROOT / "README.md"] + sorted((ROOT / "examples").rglob("README.md"))


def test_readmes_have_no_preview_wording_after_launch():
    for f in _markdown():
        out = lp.launch_md(f.read_text(encoding="utf-8"), HOST, REF)
        assert "nexus4" not in out, f.name
        assert "v4-preview" not in out, f.name


def test_install_line_and_comment_column():
    text = (ROOT / "examples" / "clinic-appointments" / "README.md").read_text(encoding="utf-8")
    out = lp.launch_md(text, HOST, REF)
    install = next(l for l in out.splitlines() if l.startswith("uv tool install nexus-dev-toolkit"))
    init = next(l for l in out.splitlines() if l.startswith("nexus init . --role product"))
    export = next(l for l in out.splitlines() if l.startswith("export TYPESAFE_API_KEY"))
    assert install.index("#") == init.index("#") == export.index("#")


def test_uninstall_wording():
    out = lp.launch_md((ROOT / "README.md").read_text(encoding="utf-8"), HOST, REF)
    assert "uvx --from nexus-dev-toolkit nexus uninstall" in out
    assert "alias line in your shell profile" not in out
    assert f"{HOST}/docs#uninstall" in out


def test_zip_rewrite_keeps_entries(tmp_path):
    src = ROOT / "public" / "careslot-techlead-start.zip"
    z = tmp_path / src.name
    z.write_bytes(src.read_bytes())
    assert lp.launch_zip(z, HOST, REF) == []
    old, new = zipfile.ZipFile(src), zipfile.ZipFile(io.BytesIO(z.read_bytes()))
    assert [(i.filename, i.date_time, i.external_attr) for i in old.infolist()] == \
           [(i.filename, i.date_time, i.external_attr) for i in new.infolist()]
    readme = new.read("README.md").decode()
    assert "nexus init . --role developer" in readme and f"{HOST}/techlead-guide" in readme
