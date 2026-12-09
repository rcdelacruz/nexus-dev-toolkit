"""
The site as it will read at the 4.0.0 launch: a copy of public/ with the preview wording replaced.
public/ itself is not changed.

    python3 scripts/launch_pages.py --out <dir>                       # launch: nexus.coderstudio.co, GitHub main
    python3 scripts/launch_pages.py --out <dir> \\
        --host https://staging.nexus-coderstudio.pages.dev --ref v4-preview   # a look at it before launch

--host is where the page's own downloads (the CareSlot zips) are fetched from, --ref the GitHub branch the
example links open. Before launch they must stay on a host and branch that have the files, or the
commands on the page fail. The CareSlot zips in the copy get the same wording in their READMEs.
Prints every line still saying "nexus4", "preview" or "4.0.0a" for review.

    .venv/bin/python scripts/launch_pages.py --repo --date YYYY-MM-DD   # in the release commit, after the version bump

writes the launch wording into the repo itself: README.md (the PyPI page), the example READMEs and the zips built from
them, every page in public/ (so a later deploy of public/ keeps it) and changelog.html's template; adds the [4.0.0]
entry to CHANGELOG.md from scripts/release-notes-4.0.0.md, then runs build_example.py and build_changelog.py.
Standard library only, except that --repo runs build_example.py, which needs the repo's Python.
"""
import argparse
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NOTES = ROOT / "scripts" / "release-notes-4.0.0.md"   # becomes the [4.0.0] entry of CHANGELOG.md at launch


def _changelog_builder():
    import importlib.util
    spec = importlib.util.spec_from_file_location("build_changelog", ROOT / "scripts" / "build_changelog.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _local_links(h: str) -> str:
    """Links to this site in the notes open on the site being built, in the same tab."""
    return re.sub(r'<a href="https://nexus\.coderstudio\.co(/[^"]*)" target="_blank">', r'<a href="\1">', h)


def release_notes(version: str, date: str) -> tuple[str, str, str]:
    """(What's new block for docs.html, the release for changelog.html, its sidebar link) from NOTES."""
    bc = _changelog_builder()
    rel = bc.parse(NOTES.read_text(encoding="utf-8"), include_pre=True)[0]
    rel["version"], rel["date"] = version, date
    intro, groups = [], []
    for line in rel["lines"]:
        if line.startswith("### "):
            groups.append((line[4:].strip(), []))
        elif line.startswith("- ") and groups:
            m = re.match(r"\*\*(.+?)\*\*", line[2:].strip())
            groups[-1][1].append(m.group(1) if m else bc._highlight(line[2:].strip()))
        elif not groups:
            intro.append(line.strip())
    paras = [p for p in " ".join(l if l else "\n" for l in intro).split("\n") if p.strip()]
    ind = "    "
    out = [f'{ind}<p class="whats-new-title"><strong>v{version}</strong>{f" ({date})" if date else ""}</p>']
    out += [f"{ind}<p>{bc._inline(p.strip())}</p>" for p in paras]
    for heading, leads in groups:
        out.append(f"{ind}<p><strong>{bc._inline(heading)}</strong></p>")
        out.append(f"{ind}<ul>")
        out += [f"{ind}  <li>{bc._inline(x)}</li>" for x in leads]
        out.append(f"{ind}</ul>")
    out.append(f'{ind}<p><a href="/changelog#nexus-{version}">Full {version} notes →</a> · <a href="/changelog">all releases</a></p>')
    page = bc.render_releases([rel], "nexus")
    nav = f'    <a href="#nexus-{version}" class="sub" onclick="showTab(\'nexus\')">→ v{version}</a>'
    return _local_links("\n".join(out)), _local_links(page), nav

PREVIEW_HOST = "https://v4-preview.nexus-coderstudio.pages.dev"
ALIAS = "alias nexus4=\"uvx --refresh --from 'git+https://github.com/rcdelacruz/nexus-dev-toolkit@v4-preview' nexus\""
INSTALL = "uv tool install nexus-dev-toolkit"
NOW_ON_3 = ('<p>On nexus 3 already? <code>nexus update --sync</code> moves the CLI and the project you run it in to '
            'nexus 4 — <a href="/docs#upgrade" style="color:var(--cyan)">upgrading from nexus 3</a>.</p>')



def sub(text: str, pattern: str, repl: str, flags: int = 0) -> str:
    return re.sub(pattern, repl, text, flags=flags)


GIT_UVX = "uvx --from 'git+https://github.com/rcdelacruz/nexus-dev-toolkit@v4-preview' nexus"


def launch_md(text: str, host: str, ref: str) -> str:
    """The launch wording for the README, the example READMEs and the README files in the CareSlot zips."""
    # the install line in a code block: the preview alias becomes the PyPI install
    text = sub(text, r"^alias nexus4=\"uvx --refresh --from 'git\+https://github\.com/rcdelacruz/nexus-dev-toolkit@v4-preview' nexus\"[^\n]*$",
               INSTALL + "                  # on nexus 3: nexus update --sync", re.M)
    text = text.replace(f"{GIT_UVX} uninstall", "uvx --from nexus-dev-toolkit nexus uninstall")
    text = sub(text, r"\n *- The `nexus4` alias line in your shell profile\.", "")
    # "nexus4 init …   # comment": keep the comment column when nexus4 loses a letter
    text = sub(text, r"^nexus4( [^\n#]*? {2,})#", r"nexus\1 #", re.M)
    text = sub(text, r"\bnexus4\b", "nexus")
    text = text.replace(PREVIEW_HOST + "/docs.html#", PREVIEW_HOST + "/docs#")
    text = text.replace(PREVIEW_HOST, host.rstrip("/"))
    text = text.replace("github.com/rcdelacruz/nexus-dev-toolkit/blob/v4-preview/", f"github.com/rcdelacruz/nexus-dev-toolkit/blob/{ref}/")
    text = text.replace("github.com/rcdelacruz/nexus-dev-toolkit/tree/v4-preview/", f"github.com/rcdelacruz/nexus-dev-toolkit/tree/{ref}/")
    return text


def _preview_left(text: str) -> list[str]:
    return [l for l in text.splitlines() if re.search(r"nexus4|v4-preview|4\.0\.0a\d", l)]


def launch_zip(path: Path, host: str, ref: str) -> list[str]:
    """Rewrites the text files in a CareSlot zip that say nexus4 or link the preview site; entry order,
    timestamps and modes stay, so the zip stays reproducible. Returns the lines still saying preview."""
    import io
    import zipfile
    src = zipfile.ZipFile(path)
    buf = io.BytesIO()
    left = []
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for info in src.infolist():
            data = src.read(info)
            try:
                text = data.decode("utf-8")
            except UnicodeDecodeError:
                text = None
            if text is not None and ("nexus4" in text or PREVIEW_HOST in text):
                text = launch_md(text, host, ref)
                data = text.encode("utf-8")
            if text is not None:
                left += [f"{path.name}:{info.filename}: {l.strip()[:160]}" for l in _preview_left(text)]
            z.writestr(info, data)
    src.close()
    path.write_bytes(buf.getvalue())
    return left


def launch_repo(version: str, date: str) -> None:
    """At the release commit: the README (the PyPI page), the example READMEs and the CareSlot zips say
    nexus and link nexus.coderstudio.co and GitHub main; CHANGELOG.md gets the [4.0.0] entry."""
    import subprocess
    import sys
    host, ref = "https://nexus.coderstudio.co", "main"
    files = [ROOT / "README.md"] + sorted((ROOT / "examples").rglob("README.md"))
    for f in files:
        t = f.read_text(encoding="utf-8")
        n = launch_md(t, host, ref)
        if n != t:
            f.write_text(n, encoding="utf-8", newline="\n")
            print(f"rewrote {f.relative_to(ROOT)}")
    log = ROOT / "CHANGELOG.md"
    t = log.read_text(encoding="utf-8")
    if "## [4.0.0]" not in t.replace("## [4.0.0a", ""):
        notes = NOTES.read_text(encoding="utf-8").strip().replace("## [4.0.0]", f"## [4.0.0] - {date}", 1)
        i = t.index("\n## [") + 1
        log.write_text(t[:i] + notes + "\n\n" + t[i:], encoding="utf-8", newline="\n")
        print("CHANGELOG.md: [4.0.0] entry added")
    subprocess.run([sys.executable, str(ROOT / "scripts" / "build_example.py")], check=True, cwd=ROOT)
    print("rebuilt the CareSlot zips (scripts/build_example.py)")
    left = []
    for f in files:
        left += [f"{f.relative_to(ROOT)}: {l.strip()[:160]}" for l in _preview_left(f.read_text(encoding="utf-8"))]
    # the pages: public/ becomes the launch copy, so a later deploy of public/ keeps the launch wording
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        site = Path(tmp) / "site"
        left += build_site(site, version, host, ref, date)
        for f in sorted(site.glob("*.html")):
            if f.name != "changelog.html":   # rendered by build_changelog below, from CHANGELOG.md
                shutil.copyfile(f, ROOT / "public" / f.name)
    tpl = ROOT / "scripts" / "changelog_template.html"
    tpl.write_text(launch_changelog_chrome(tpl.read_text(encoding="utf-8"), version), encoding="utf-8", newline="\n")
    subprocess.run([sys.executable, str(ROOT / "scripts" / "build_changelog.py")], check=True, cwd=ROOT)
    print("public/: launch pages written; changelog.html and docs What's new rebuilt (scripts/build_changelog.py)")
    _report(left)


def launch(text: str, name: str, version: str, host: str, ref: str) -> str:
    # labels and badges
    text = text.replace('<a href="/docs#v4">nexus v4 (preview)</a>', '<a href="/docs#v4">nexus v4</a>')
    text = text.replace('<a href="/docs#v4">v4 preview</a>', '<a href="/docs#v4">nexus v4</a>')
    text = text.replace("nexus v4 — preview (pre-release)", f"nexus v{version}")
    text = sub(text, r'<div class="nav-version">v[0-9.]+</div>', f'<div class="nav-version">v{version}</div>')
    text = sub(text, r'<span id="site-version">v[0-9.]+</span>', f'<span id="site-version">v{version}</span>')
    # "Preview. nexus v4 isn't on PyPI yet …" callouts (one line each)
    text = sub(text, r'\s*<div class="callout warn"><strong>Preview\.</strong>.*?</div>\n', "\n")
    # the install line and what explains it
    text = text.replace('<span class="cmd">alias</span> nexus4="uvx --refresh --from \'git+https://github.com/rcdelacruz/nexus-dev-toolkit@v4-preview\' nexus"',
                        '<span class="cmd">uv</span> tool install nexus-dev-toolkit')
    text = sub(text, r'<span class="comment"># the nexus 4 preview[^<]*</span>', '<span class="comment"># nexus 4</span>')
    text = text.replace("# 1. install the nexus 4 preview", "# 1. install nexus 4")
    text = sub(text, r'<p><code>nexus4</code> is the preview under its own name:.*?</p>', NOW_ON_3, re.S)
    text = sub(text, r'<code>nexus4</code> is the preview under its own name:.*?In the careslot repository always use <code>nexus4</code>\. '
                     r'<code>nexus4</code> runs through <code>uvx</code>, which comes with uv: without uv the first <code>nexus4</code> command fails with "uvx: command not found"\.',
               'nexus installs with uv: without uv, <code>uv tool install</code> fails with "uv: command not found".', flags=re.S)
    text = sub(text, r'(<span class="cmd">nexus4</span> --version\s+<span class="comment"># nexus-dev-toolkit )v4\.0\.0a\d+',
               rf"\g<1>v{version}")
    text = text.replace("the nexus 4 preview", "nexus 4")
    text = text.replace(ALIAS, INSTALL)
    # page-specific blocks
    if name == "index.html":
        # the preview install box keeps its roles and links, without the alias line
        text = sub(text, r'<div class="install-box" style="border-color: var\(--yellow\);">(\s*)<div class="install-label" style="color: var\(--yellow\);">Preview — nexus v4 \(not on PyPI yet\)</div>\s*<div class="install-cmd">.*?</div>',
                   r'<div class="install-box">\1<div class="install-label">New in nexus 4</div>', flags=re.S)
        text = text.replace('Runs as <code style="color:var(--cyan)">nexus4</code>, next to your <code style="color:var(--cyan)">nexus</code> 3, which stays as it is. ', "")
    if name == "docs.html":
        text = text.replace('<div class="nav-section" style="color: var(--yellow);">Preview</div>', '<div class="nav-section">nexus v4</div>')
        text = text.replace("<!-- nexus v4 preview -->", "<!-- nexus v4 -->")
        text = text.replace('<h2 id="v4">nexus v4 — Preview</h2>', '<h2 id="v4">nexus v4</h2>')
        text = sub(text, r'\n    <div class="callout warn">\s*<strong>Preview\.</strong> nexus 4\.0 will ship.*?</div>\n', "\n", flags=re.S)
        text = text.replace("<strong>v4 preview.</strong>", "<strong>New in v4.</strong>")
        text = text.replace("v4 preview: ", "v4: ")
        text = text.replace("nexus 3 registers the first four; nexus 4 registers all ten.", "nexus 3 registers the first four; nexus 4 all ten.")
        # the preview's install table (alias, channels, going back) — at launch Setup and "Upgrade from nexus 3" say it
        text = sub(text, r'    <h3 id="v4-install">Install, upgrade, go back</h3>\s*<table>.*?</table>\n', "", flags=re.S)
        text = text.replace('see <a href="#v4-install">Install, upgrade, go back</a>', 'see <a href="#upgrade">Upgrade from nexus 3</a>')
    if name == "v3-vs-v4.html":
        text = sub(text, r'v4 is the 4\.0\.0a1 preview on the\s*<code>v4-preview</code> branch\.', f"v4 is {version}, the release on PyPI.")
        text = text.replace("v3 is 3.2.1, the release on PyPI.", "v3 is 3.2.1, the last nexus 3.")
        text = sub(text, r'<tr><td>Version</td><td>3\.2\.1 — on PyPI, the stable release</td><td>.*?</td></tr>',
                   f'<tr><td>Version</td><td>3.2.1 — the last nexus 3</td><td>{version} — on PyPI, the stable release</td></tr>')
        text = sub(text, r'<tr><td>Run it as</td>.*?</tr>', '<tr><td>Run it as</td><td><code>nexus</code></td><td><code>nexus</code></td></tr>')
        text = sub(text, r'(<tr><td>Install</td><td>.*?</td><td>)Once on PyPI:.*?</td></tr>',
                   r'\1the same: <code>uv tool install nexus-dev-toolkit</code>; from 3.x, <code>nexus update --sync</code></td></tr>')
        text = sub(text, r'<tr><td>Website</td>.*?</tr>', '<tr><td>Website</td><td>nexus.coderstudio.co</td><td>nexus.coderstudio.co</td></tr>')
        text = text.replace('<h2 id="both">v3 and v4 on One Machine</h2>', '<h2 id="both">Moving from v3</h2>')
        text = sub(text, r'\s*<li><code>nexus</code> stays v3 and <code>nexus4</code> runs the preview;.*?</li>', "")
        text = text.replace(" (at 4.0.0)", "")
        text = text.replace("While you work on v4,\n        move those copies aside (for example to <code>~/.claude/commands-v3/</code>) and back when you return to v3.",
                            "Move those copies aside (for example to <code>~/.claude/commands-v3/</code>).")
    if name == "workflow.html":
        text = text.replace("This diagram is nexus 3, the stable release. For nexus 4 —", "This diagram is nexus 3. For nexus 4 —")
        text = text.replace("the v4 preview's /scaffold", "v4's /scaffold")
    if name == "docs.html":
        # Uninstall: the preview alias is gone at launch, and PyPI then has an `nexus uninstall`
        text = sub(text, r'\s*<div class="step-desc">Ran the preview as <code>nexus4</code>\? There is nothing to uninstall:.*?</div>', "", re.S)
        text = text.replace("uvx --from 'git+https://github.com/rcdelacruz/nexus-dev-toolkit@v4-preview' nexus uninstall",
                            "uvx --from nexus-dev-toolkit nexus uninstall")
        text = sub(text, r"\s*For the <code>nexus4</code> alias, delete its line from your shell profile\.", "")
    text = merge_v4(text, name)
    # every other mention, then where downloads and example links point
    text = sub(text, r"\bnexus4\b", "nexus")
    text = text.replace(PREVIEW_HOST, host.rstrip("/"))
    text = text.replace("github.com/rcdelacruz/nexus-dev-toolkit/blob/v4-preview/", f"github.com/rcdelacruz/nexus-dev-toolkit/blob/{ref}/")
    text = text.replace("github.com/rcdelacruz/nexus-dev-toolkit/tree/v4-preview/", f"github.com/rcdelacruz/nexus-dev-toolkit/tree/{ref}/")
    return text


TEAM_NAV = """    <div class="nav-section">The Team</div>
    <a href="#v4">Roles and workflow</a>
    <a href="#v4-roles" class="sub">→ Roles &amp; commands</a>
"""


def merge_v4(text: str, name: str) -> str:
    """At launch v4 is nexus: no "nexus v4" section, badge or nav entry next to the rest — its content
    becomes the team part of the docs."""
    text = text.replace('<a href="/docs#v4">nexus v4</a>', '<a href="/docs#v4">roles</a>')
    text = sub(text, r'\n\s*<div class="badge">nexus v[0-9.]+</div>', "")
    text = sub(text, r"(<title>[^<]*?) — nexus v4</title>", r"\1 — nexus</title>")
    text = text.replace("Developer Workflow Toolkit v3</title>", "Developer Workflow Toolkit</title>")
    text = text.replace('<span class="comment"># nexus 4</span>', "").replace("tool install nexus-dev-toolkit   \n", "tool install nexus-dev-toolkit\n")
    text = text.replace("# 1. install nexus 4", "# 1. install nexus")
    text = text.replace("nexus sync --add-missing</code> adds the v4 guides", "nexus sync --add-missing</code> adds the guides")
    text = text.replace("everything in 3.x + all the commands below", "the developer loop, the reviewers and all the commands below")
    if name == "docs.html":
        # sidebar: the "nexus v4" group becomes "The Team", right after Getting Started
        m = re.search(r'    <div class="nav-section">nexus v4</div>\n    <a href="#v4">nexus v4</a>\n    <a href="#v4-install"[^\n]*\n    <a href="#v4-roles"[^\n]*\n((?:    <a href="/[^\n]*\n)+)\n', text)
        if m:
            guides = m.group(1)
            text = text.replace(m.group(0), "")
            text = text.replace('    <div class="nav-section">Day 0</div>', TEAM_NAV + guides + '\n    <div class="nav-section">Day 0</div>', 1)
        # body: the section moves up, after nexus init, under its own name
        m = re.search(r'    <!-- nexus v4 -->\n.*?(?=    <!-- nexus-jev -->)', text, re.S)
        if m:
            block = m.group(0).replace('<h2 id="v4">nexus v4</h2>', '<h2 id="v4">Roles and the Team Workflow</h2>')
            text = text.replace(m.group(0), "")
            text = text.replace("    <!-- docs folder -->", block + "    <!-- docs folder -->", 1)
        text = text.replace("nexus 3 helps developers. nexus 4 brings in the people", "Besides developers, nexus brings in the people")
        text = text.replace("<strong>New in v4.</strong> ", "")
        text = sub(text, r"\bv4: (\w)", lambda m: m.group(1).upper())
        text = text.replace("nexus 3 registers the first four; nexus 4 all ten.", "The server registers all ten.")
    # TypeSafe is built into nexus 4: nexus-jev is only a separate experimental package, not "the TypeSafe build"
    text = text.replace("Experimental — TypeSafe/Jev build", "Experimental — nexus-jev, a separate package")
    text = text.replace('<a href="/docs#jev" style="color: var(--cyan-dim);">→ full details</a>',
                        'TypeSafe itself is built into nexus: <a href="/docs#typesafe" style="color: var(--cyan-dim);">TypeSafe</a>. '
                        '<a href="/docs#jev" style="color: var(--cyan-dim);">→ full details</a>')
    if name == "docs.html":
        text = text.replace('<h2 id="jev">nexus-jev — Experimental TypeSafe/Jev Build</h2>', '<h2 id="jev">nexus-jev — Experimental, a Separate Package</h2>')
        text = text.replace('<a href="#jev">nexus-jev (TypeSafe)</a>', '<a href="#jev">nexus-jev</a>')
        text = text.replace("existing <code>nexus</code> install.\n    </div>",
                            'existing <code>nexus</code> install. TypeSafe itself is built into nexus — see <a href="#typesafe">TypeSafe</a>.\n    </div>', 1)
    if name == "index.html":
        text = text.replace('<div class="install-label">New in nexus 4</div>', '<div class="install-label">For the whole team</div>')
        text = text.replace("Roles for the whole team — product owner, architect", "Product owner, architect")
    if name == "workflow.html":
        text = sub(text, r"This diagram is nexus 3\. For nexus 4 — roles for the whole team — see",
                   "This diagram is the developer's loop. For the whole team — product owner, architect, designer, DevOps, data — see")
        text = text.replace("(nexus 3; v4's /scaffold checks 25 points, Docker and CI among them.)", "(25 checks, Docker and CI among them.)")
    keep = "in to nexus 4 — "                       # the "On nexus 3 already?" line names both on purpose
    text = text.replace(keep, "\0")
    up = re.search(r"    <!-- upgrade -->\n.*?(?=    <!-- )", text, re.S)   # "Upgrade from nexus 3" names both versions
    if up:
        text = text.replace(up.group(0), "\1")
    text = sub(text, r"\bnexus v?4\b(?!\.)", "nexus")
    text = text.replace("\0", keep)
    if up:
        text = text.replace("\1", up.group(0))
    return text


def _cmd(c: str, d: str) -> str:
    return f'      <div class="cmd-row"><span class="c">{c}</span><span class="d">{d}</span></div>'


def _card(title: str, cmd: str, href: str, label: str) -> str:
    return (f'      <div class="uc-card">\n        <div class="uc-title">{title}</div>\n'
            f'        <div class="uc-cmd">{cmd}</div>\n        <a href="{href}" class="uc-link">→ {label}</a>\n      </div>\n')


LANDING_BODY = ("""  <div class="use-cases">
    <div class="use-cases-label">The team</div>
    <div class="uc-grid">

""" + "\n".join([
    _card("Product owner — the requirements", "/brd → /prd → /requirements", "/product-guide", "product guide"),
    _card("Architect — the architecture and its epics", "/architect &lt;app&gt;", "/architect-guide", "architect guide"),
    _card("Designer — the screens", "copy a Claude Design / Figma Make export, or /design &lt;app&gt;", "/designer-guide", "designer guide"),
    _card("Tech lead — Day 0 and the task lists", "/scaffold → /dev-tasks-planner", "/techlead-guide", "tech lead guide"),
    _card("Developers, DevOps, data — every task", "/evaluate → /plan → /apply → /validate", "/developer-guide", "developer guide"),
    _card("A client change — only the tasks it affects", "/change-request → /dev-tasks-planner cr &lt;CR-id&gt;", "/docs#v4", "how the team works"),
]) + """
    </div>
  </div>

  <div class="commands">
    <div class="commands-label">Commands</div>
    <div class="cmd-list">

      <div class="cmd-group-label">Project setup</div>
""" + "\n".join([
    _cmd("nexus init . --role &lt;role&gt;", "set up this clone for a role: developer (default), product, architect, designer, devops, data"),
    _cmd("nexus init . --tool opencode", "OpenCode (or --tool codex); Claude Code is the default"),
    _cmd("nexus init . -g codegraph", "codegraph instead of graphify; skips the prompt"),
    _cmd("nexus update --sync", "update nexus, then the project you're in"),
    _cmd("nexus sync", "bring a project's commands to this version — your edits are backed up first"),
    _cmd("nexus sync --add-missing", "also add the guides, templates and commit check a project lacks"),
    _cmd("nexus doctor", "check the setup: version, role, MCP config, commands, commit check, graph, TypeSafe"),
    _cmd("nexus --version", "show the installed version"),
]) + """

      <div class="cmd-group-label">Your team's own commands, agents and rules</div>
""" + "\n".join([
    _cmd("nexus skill add &lt;name&gt;", "a command of your own (nexus skill list shows them)"),
    _cmd("nexus agent add &lt;name&gt;", "a subagent of your own (nexus agent list)"),
    _cmd("nexus rule add &lt;name&gt;", "a project rule in knowledge/rules/ (nexus rule list)"),
]) + """

      <div class="cmd-group-label">Product, architect, designer (in your AI tool)</div>
""" + "\n".join([
    _cmd("/brd · /prd", "the business and the product requirements"),
    _cmd("/requirements", "requirements with IDs, checked against the team's guide"),
    _cmd("/architect &lt;app&gt;", "the architecture, one ADR file per epic, the platform document"),
    _cmd("/design &lt;app&gt;", "screens from your design system, or a review of an export"),
    _cmd('/change-request &lt;CR-id&gt; "&lt;title&gt;"', "a client change: the docs first, then only the affected tasks"),
]) + """

      <div class="cmd-group-label">Tech lead</div>
""" + "\n".join([
    _cmd("/scaffold", "Day 0, once: a working app on mock data — reply go between its phases"),
    _cmd("/dev-tasks-planner", "one task CSV per epic; with cr &lt;CR-id&gt;, re-plans only the affected rows"),
]) + """

      <div class="cmd-group-label">Every task</div>
""" + "\n".join([
    _cmd("/evaluate &lt;task&gt;", "orient: the task, its requirements, the blast radius"),
    _cmd("/plan", "the blueprint — no code yet; waits for your go"),
    _cmd("/apply", "implement the approved plan"),
    _cmd("/validate", "run the checks, verify the acceptance criteria, fix blockers"),
    _cmd("/commit · /create-pr", "show what they will do and wait for your yes"),
    _cmd("/code-review · /pr-review", "reviews, only when you ask (also database, deployment, performance, monitoring)"),
]) + """

    </div>
  </div>

""")

UPGRADE_BOX = """  <div class="install-box">
    <div class="install-label">On nexus 3?</div>
    <div class="install-cmd">
      <code>
        <span class="prompt">$</span>
        <span class="cmd"> nexus update --sync</span>
      </code>
      <button class="copy-btn" onclick="copy(this, 'nexus update --sync')">copy</button>
    </div>
    <div style="color: var(--muted); font-size: 0.7rem; margin-top: 0.6rem;">
      Updates nexus and the project you're in; then <code style="color:var(--cyan)">nexus sync</code> in each other project.
      <a href="/docs#upgrade" style="color: var(--cyan-dim);">→ upgrade steps</a>
    </div>
  </div>

"""


def launch_landing(text: str) -> str:
    """The home page at launch: nexus is for the whole team, the workflow by role, nexus 4's commands."""
    text = text.replace('<p class="subtitle">developer workflow toolkit &nbsp;·&nbsp;',
                        '<p class="subtitle">AI workflow for the whole software team &nbsp;·&nbsp;')
    i, j = text.index('  <div class="use-cases">'), text.index('  <div class="footer">')
    text = text[:i] + LANDING_BODY + text[j:]
    anchor = '  <div class="install-box" style="border-color: var(--yellow);">\n    <div class="install-label" style="color: var(--yellow);">Experimental'
    assert text.count(anchor) == 1, "landing: jev box"
    return text.replace(anchor, UPGRADE_BOX + anchor, 1)


def launch_changelog_chrome(t: str, version: str) -> str:
    """changelog.html's own wording at launch (also its template, which build_changelog renders from)."""
    t = t.replace('<a href="/docs#v4">nexus v4 (preview)</a>', '<a href="/docs#v4">nexus v4</a>')
    t = t.replace('onclick="showTab(\'v4\')">v4 preview</a>', 'onclick="showTab(\'v4\')">4.0 pre-releases</a>')
    t = t.replace('<a href="/docs#v4">nexus v4</a>', '<a href="/docs#v4">roles</a>')
    t = t.replace('onclick="showTab(\'v4\')">v4 preview</button>', 'onclick="showTab(\'v4\')">4.0 pre-releases</button>')
    # the pre-releases tab: its "until they are on PyPI, run nexus4" callout is over at launch
    t, n = re.subn(r'<div class="callout warn">nexus 4\.0 will ship as pre-releases.*?</div>',
                   f'<div class="callout">The pre-releases that led to {version}. On nexus 3? '
                   '<a href="/docs#upgrade">Upgrade from nexus 3</a></div>', t, count=1)
    assert n == 1, "changelog: the v4 preview callout was not found"
    return t


def build_site(out: Path, version: str, host: str, ref: str, date: str) -> list[str]:
    """Writes the launch copy of public/ to out; returns the lines still saying nexus4 / preview / 4.0.0aN."""
    src = ROOT / "public"
    if out.resolve() == src.resolve():
        raise SystemExit("--out must not be public/ itself")
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(src, out)
    whats_new, release, release_nav = release_notes(version, date)
    left = []
    for f in sorted(out.glob("*.html")):
        if f.name == "changelog.html":   # release notes stay as written; the 4.0.0 entry comes from CHANGELOG.md
            t = f.read_text(encoding="utf-8")
            t = sub(t, r'<div class="nav-version">v[0-9.]+</div>', f'<div class="nav-version">v{version}</div>')
            t = launch_changelog_chrome(t, version)
            t = t.replace("<!-- changelog:nexus:start -->\n", "<!-- changelog:nexus:start -->\n" + release + "\n\n", 1)
            t = t.replace("""onclick="showTab('nexus')">nexus-dev-toolkit</a>\n""",
                          """onclick="showTab('nexus')">nexus-dev-toolkit</a>\n""" + release_nav + "\n", 1)
            f.write_text(t, encoding="utf-8", newline="\n")
            continue
        new = launch(f.read_text(encoding="utf-8"), f.name, version, host, ref)
        if f.name == "index.html":
            new = launch_landing(new)
        if f.name == "docs.html":
            new = re.sub(r"(<!-- whats-new:nexus:start -->\n).*?(<!-- whats-new:nexus:end -->)",
                         lambda m: m.group(1) + whats_new + "\n" + m.group(2), new, count=1, flags=re.S)
        f.write_text(new, encoding="utf-8", newline="\n")
        for i, line in enumerate(new.splitlines(), 1):
            if re.search(r"nexus4|[Pp]review\b|4\.0\.0a\d", line):
                left.append(f"{f.name}:{i}: {re.sub(r'<[^>]+>', '', line).strip()[:160]}")
    for z in sorted(out.glob("*.zip")):   # the CareSlot downloads: their READMEs say what to run next
        left += launch_zip(z, host, ref)
    return left


def _report(left: list[str]) -> None:
    print(f"{len(left)} lines still mention nexus4 / preview / 4.0.0aN:" if left else "no preview wording left")
    for line in left:
        print("  " + line)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path)
    ap.add_argument("--version", default="4.0.0")
    ap.add_argument("--host", default="https://nexus.coderstudio.co")
    ap.add_argument("--ref", default="main")
    ap.add_argument("--date", default="", help="the launch date shown with the 4.0.0 notes (YYYY-MM-DD)")
    ap.add_argument("--repo", action="store_true",
                    help="in the release commit, after the version bump: the launch wording in public/, README.md, "
                         "the example READMEs and zips, and the [4.0.0] entry in CHANGELOG.md")
    a = ap.parse_args()
    if a.repo:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", a.date):
            raise SystemExit("--repo needs --date YYYY-MM-DD (the release date in CHANGELOG.md)")
        launch_repo(a.version, a.date)
        return
    if a.out is None:
        raise SystemExit("--out is required (or --repo)")
    left = build_site(a.out, a.version, a.host, a.ref, a.date)
    print(f"wrote {a.out} (v{a.version}, downloads from {a.host}, example links on {a.ref})")
    _report(left)


if __name__ == "__main__":
    main()
