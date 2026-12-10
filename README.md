# nexus-dev-toolkit


Developer workflow toolkit for Claude Code, OpenCode and Codex. Gives any team a structured Day 0 scaffold and repeatable Day 1 feature cycle via the EPAV methodology.

**[Documentation](https://nexus.coderstudio.co/docs)**

---

## Why

Ad-hoc AI prompting doesn't scale. Every dev prompts differently, context drifts, and nobody knows what the AI was told last sprint.

nexus-dev-toolkit gives your team a single workflow:

- **Day 0** — scaffold the project once, production-grade, zero credentials needed
- **Day 1** — every feature follows the same four steps: evaluate → plan → apply → validate

Every skill, every rule, every pattern lives in the project repo — versioned, shared, and enforced.

---

## Setup

### 1. Install prerequisites

**uv** (recommended package manager):
```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

**Claude Code:**
```bash
npm install -g @anthropic-ai/claude-code
claude login
```

**OpenCode v2** _(instead of, or alongside, Claude Code)_ — `https://opencode.ai/install` only installs v1:
```bash
curl -fsSL https://opencode.ai/v2/install | bash   # new install
opencode upgrade --major                           # or: upgrade an existing v1 install
```
Remove a package-managed v1 (npm, brew, …) first. After upgrading, run `nexus sync` in each project — details under [What `nexus init` Creates](#what-nexus-init-creates).

**graphify** _(strongly recommended)_ — builds a queryable knowledge graph of your codebase. EPAV skills query this graph to understand blast radius and cross-file dependencies before touching any code.

| | With graphify | Without graphify |
|---|---|---|
| Context loading | Scoped subgraph — fast, low token cost | Full file reads — slow, high token cost |
| Blast radius | Accurate, graph-backed | Best-effort, grep-based |
| Auto-update | PostToolUse hook keeps graph current | N/A |
| EPAV skills | Full capability | Degraded but functional |

```bash
uv tool install graphifyy   # PyPI package name has double y; command is "graphify"
graphify install             # registers /graphify skill into Claude Code
```

**codegraph** _(alternative to graphify)_ — a different knowledge-graph tool EPAV skills can use instead. Pick one, not both; `nexus doctor` warns if it finds graphs from both built in the same project.

```bash
npm i -g @colbymchenry/codegraph
codegraph install   # wires codegraph into Claude Code / OpenCode / etc.
```

### 2. Install nexus-dev-toolkit

```bash
uv tool install nexus-dev-toolkit
```

Check it installed:
```bash
nexus --version   # prints nexus-dev-toolkit vX.Y.Z
uv tool list      # lists the nexus and nexus-mcp commands
```
`command not found`? Run `uv tool update-shell` and restart your terminal. If `--version` prints a different name, another package is providing a `nexus` command — `uv tool list` shows which.

**On nexus 3 already?** Don't reinstall — see [Upgrading from nexus 3](#upgrading-from-nexus-3).

### 3. Initialize your project

Run `nexus init` once in **every clone**, with the role of the person using it — git doesn't carry the commands, so each teammate runs it in their own copy:

```bash
cd my-project
nexus init . --role developer        # developer is the default; the tech lead uses it too
nexus init . --role product          # or architect, designer, devops, data
nexus init . --tool opencode         # or --tool codex; Claude Code is the default
```

`--graph-backend graphify|codegraph|none` picks the knowledge graph (asked when left out; only developer, devops and data get one). Left out, `--role` keeps the role the clone was set up with (`.nexus/manifest.json`), or `developer` on a new one; a different role switches the clone — the old role's files nexus wrote and you didn't edit are removed, the ones you edited are kept and named.

| Role | Commands |
|---|---|
| `developer` | all 21: `/scaffold`, `/evaluate`, `/plan`, `/apply`, `/validate`, `/epav`, `/dev-tasks-planner`, `/commit`, `/create-pr`, `/pr-review`, the five reviews (`/code-review`, `/database-review`, `/deployment-review`, `/performance-review`, `/monitoring-review`), and `/brd`, `/prd`, `/requirements`, `/architect`, `/design`, `/change-request` — plus the 6 reviewer agents; in a repo that already has an app, an `AGENTS.md` whose `## Commands` lists its checks |
| `devops`, `data` | all 21 and the 6 reviewer agents, plus an `AGENTS.md` whose `## Commands` lists the repo's own checks |
| `product` | `/brd`, `/prd`, `/requirements`, `/change-request`, `/commit`, `/create-pr` |
| `architect` | `/architect`, `/change-request`, `/commit`, `/create-pr` |
| `designer` | `/design`, `/change-request`, `/commit`, `/create-pr` |

**Try it on CareSlot** (the example clinic booking app; a throwaway folder). Its tech lead start pack holds what `/scaffold` needs — the requirements, the architecture with one ADR file per epic, the platform document and the screens:

```bash
mkdir careslot-try && cd careslot-try && git init -q
curl -fLO https://nexus.coderstudio.co/careslot-techlead-start.zip && unzip -q careslot-techlead-start.zip && rm careslot-techlead-start.zip
nexus init . --role developer --graph-backend none
nexus doctor     # ✓ ok, ⚠ optional, ✗ fix before you go on
claude           # then type /scaffold
```

### 4. The docs/ folder

`nexus init` creates these folders with their guides (never overwritten); each role writes its part and the next role builds on it:

```
docs/
├── requirements/    ← BRD, PRD, requirements — /brd, /prd, /requirements (REQUIREMENTS-GUIDE.md)
├── arch-docs/       ← architecture per app with ADRs, the platform document — /architect (ARCHITECTURE-GUIDE.md)
├── designs/         ← screens and the design system — copied from Claude Design / Figma Make, or /design (DESIGN-GUIDE.md)
├── dev-tasks/       ← task CSVs, one per epic — /dev-tasks-planner
└── change-requests/ ← written by /change-request
```

Keep requirements out of `arch-docs/`: `ingest_architecture_doc` scans that folder, so a PRD there gets parsed as architecture. See the [docs folder guide](https://nexus.coderstudio.co/docs#docs-folder).

### 5. Start Day 0

The tech lead, once, after the requirements, architecture and screens are merged (no screens for an API, service or worker with no UI): open the project in Claude Code and type `/scaffold`. On a repo that already has an app it stops: start with `/evaluate` there. It reviews the docs (EVALUATE) and stops; reply **go** and it writes the blueprint (PLAN) and stops again; reply **go** and it writes the code and checks it (APPLY, VALIDATE). Reply **go** — typing `/plan` or `/apply` starts the developer's own commands. It never commits: review with `git status` / `git diff`, then `/commit` and `/create-pr`.

### 6. Build the knowledge graph

After `/scaffold` completes, build whichever backend you chose at init:
```
/graphify .                              # if you chose graphify
codegraph install && codegraph init      # if you chose codegraph, run in your terminal
```

This generates `graphify-out/graph.json` or `.codegraph/codegraph.db` — EPAV skills use whichever is present, or fall back to full file reads if neither is built yet. Run `nexus doctor` any time to check which backend is active.

---

## Upgrading from nexus 3

Tested on 2026-12-04 from 3.2.1 with Claude Code, OpenCode and Codex projects. Projects keep working in between: nexus 4 still has the four MCP tools nexus 3's commands call, with the same inputs.

```bash
nexus update --sync        # in one project: installs nexus 4, then updates this project
nexus sync                 # in every other project
nexus sync --add-missing   # once per project: the three guides, BRD/PRD templates, CODEOWNERS template, commit check
nexus doctor
```

Installed with pip instead of uv? `pip install --upgrade nexus-dev-toolkit`, then `nexus sync`. Don't use `nexus update` there: when uv is also installed, nexus 3 tries `uv tool upgrade`, which fails, and still prints "Done" — `nexus --version` stays 3.x. Teammates in other roles run `nexus init . --role <role>` in their own clone.

What it changes in a project:
- **Built-in commands and agents** are replaced. The previous copies are saved in `.nexus/backup/<time>/` — nexus 3 kept no record of which ones you edited, so all are saved; `git diff` shows your edits.
- **New commands** for the clone's role (developer when it has none): `/brd`, `/prd`, `/requirements`, `/architect`, `/design`, `/change-request`. Your own commands are not touched.
- **`.mcp.json`** is kept as it is. **`.claude/settings.json`** is written: it approves the nexus MCP server and tools, and git commit, git push and gh pr steps ask first.
- **`.gitignore`** gains `graphify-out/`. `.claude/` is added only when git doesn't track it already — a team that commits `.claude/` keeps it in git, and sync says how to take it out.
- **Task CSVs** need the `TASK_ID`, `USER_STORY`, `DESCRIPTION` and `ACCEPTANCE_CRITERIA` columns. nexus 3's `/dev-tasks-planner` writes them; nexus 3 also read files without the last two.
- **Copies in `~/.claude/commands/`** run instead of the project's commands with the same name: `nexus doctor` lists them ("Global command copies") — move them aside.


### Going back to nexus 3

nexus 3.2.1 stays on PyPI. Tested on 2026-12-10.

```bash
uv tool install --force 'nexus-dev-toolkit==3.2.1'   # pip: pip install 'nexus-dev-toolkit==3.2.1'
# in each project:
git revert --no-commit <upgrade commit>              # the commit with what nexus update --sync / nexus sync changed
uvx pre-commit uninstall -t pre-commit -t commit-msg # only if sync --add-missing added the commit check; each teammate in their clone
git commit -m "chore: back to nexus 3"
```

Don't run `nexus update` afterwards: it installs nexus 4 again. A nexus 3 project's MCP server (`uvx --refresh --from nexus-dev-toolkit nexus-mcp`) runs the newest nexus, so nexus 4; its four tools take nexus 3's inputs. To keep it on 3.2.1, change `--from nexus-dev-toolkit` to `--from nexus-dev-toolkit==3.2.1` in `.mcp.json`, `opencode.json` or `.codex/config.toml` (nexus 3's `sync` leaves it), and take the pin out when you upgrade.

---

## Uninstalling

Run this in each project first, then remove the CLI (once it's gone: `uvx --from nexus-dev-toolkit nexus uninstall`). It works on one checkout at a time, and it only deletes what nexus wrote and nobody changed since. Everything else is listed, with the command to remove it.

```bash
nexus uninstall --dry-run   # shows what would go and what you'd delete by hand; changes nothing
nexus uninstall             # shows it again and asks (--yes skips the question)
uv tool uninstall nexus-dev-toolkit   # then the CLI (pip: pip uninstall nexus-dev-toolkit)
uv cache clean nexus-dev-toolkit      # nexus's own package in uv's cache (uv cache prune: unused dependencies)
```

- **Deleted:** unedited built-in commands and agents, and the OpenCode graphify plugin and Codex git rules. Also nexus's own entries in `.mcp.json`, `opencode.json`, `.codex/config.toml`, `.claude/settings.json` and `.codex/hooks.json`: the MCP server, its approval and permission, the graphify hook and the ask-first rules for git. Other entries stay. Also `.nexus/` and empty `knowledge/` and `docs/` folders.
- **Warnings:** your AI tool stops asking before `git commit`, `git push` and `gh pr` in that checkout. Restart it, because a running session keeps the nexus MCP server. If your team commits `.claude/`, the deletions show in `git status`, and committing them removes the commands for everyone.
- **Left for you:**
  - Built-ins you edited.
  - `.nexus/backup/`, which may hold your edits.
  - `docs/` and `knowledge/`, your team's work.
  - The guides and templates, `.gitignore` lines, `.pre-commit-config.yaml` and `AGENTS.md`. These are shared through git, so remove them only if the team agrees.
  - This clone's git hooks: `uvx pre-commit uninstall -t pre-commit -t commit-msg`.
  - `graphify-out/` and `.graphifyignore`.
  - Copies in `~/.claude/commands/`.
- Full list: [docs → Uninstall](https://nexus.coderstudio.co/docs#uninstall).

## The Workflow

### The team

```
/brd · /prd · /requirements   →   /architect   →   designs (export or /design)   →   /scaffold (Day 0)   →   /dev-tasks-planner   →   developers
           product                  architect              designer                    tech lead               tech lead            /evaluate … /validate
```

A client change goes through `/change-request`: the docs change first, then only the dev tasks it affects are re-planned.

### Day 0 — `/scaffold` (once per project)

A working app from the requirements, architecture and screens: the stack from the architecture's Choice lines, a mock sign-in per role, every screen on mock data, the design system, `AGENTS.md`, Docker and CI — zero external dependencies. With no UI (an API, a service, a worker) there are no screens: every endpoint answers from mock data, with a mock token per role. Only for a new app — on a repo that already has one, `/scaffold` stops and the work starts with `/evaluate`.

### Day 1 — EPAV (every task)

```
/evaluate <task>  →  /plan  →  /apply  →  /validate
```

Each step is a built-in command. Every task starts from the dev tasks CSV and ends with its acceptance criteria verified.

---

## What `nexus init` Creates

**Claude Code** (`nexus init .`, developer):
```
.claude/
├── commands/          ← the role's commands (21 for developer, devops, data)
├── agents/            ← code, database, deployment, performance, monitoring reviewers + pr-verifier
└── settings.json      ← approves the nexus MCP server and tools; git commit/push and gh pr steps ask first
                          (graphify: also its auto-update hook)
.mcp.json              ← the nexus MCP server — commit it
docs/                  ← requirements/, arch-docs/, designs/, dev-tasks/ with the three guides and BRD/PRD templates
knowledge/             ← rules/, patterns/, prompts/dev/, retros/
.github/CODEOWNERS.nexus-template   ← who reviews which folder; rename it to .github/CODEOWNERS
.pre-commit-config.yaml             ← the commit-message check (commitizen), installed in this clone
.gitignore             ← + .claude/ and graphify-out/ (lines added, none removed)
.nexus/manifest.json   ← this clone's role, nexus version and the files nexus wrote (ignored by git)
```
With `--graph-backend graphify` there is also a `.graphifyignore`.

**OpenCode** (`nexus init . --tool opencode`):
```
.opencode/
├── commands/          ← the role's commands
├── agents/            ← the reviewer agents (adapted for OpenCode, marked `mode: subagent`)
└── plugins/graphify/index.ts  ← graphify auto-update (graphify backend only; v1: graphify.js)
opencode.json          ← the nexus MCP server; git commit, git push and gh pr steps ask first
docs/ knowledge/ .github/ .pre-commit-config.yaml .gitignore .nexus/   ← as for Claude Code
```

**Installing or upgrading OpenCode** (see [OpenCode's migration guide](https://opencode.ai/v2/docs/migrate-v1/)):
```bash
curl -fsSL https://opencode.ai/v2/install | bash   # install v2 (https://opencode.ai/install only installs v1)
opencode upgrade --major                           # upgrade an existing v1 install to v2
nexus sync                                         # then, in each project: repairs agent files, adds the v2 plugin
```
The v2 installer replaces the v1 binary (both live in `~/.opencode/bin`); remove a package-managed v1 (npm, brew, …) first. v1 and v2 read the same config files, so don't point v1 at a config you've converted to v2's native shape.

**Codex** (`nexus init . --tool codex`):
```
.agents/skills/<name>/SKILL.md   ← the role's commands: $evaluate, $plan, … (EPAV steps explicit-only)
.codex/
├── agents/*.toml      ← the reviewer subagents (converted to Codex TOML)
├── config.toml        ← [mcp_servers.nexus] (appended — your existing config is never rewritten)
├── rules/nexus-git.rules  ← git commit, git push and gh pr steps ask first
└── hooks.json         ← graphify auto-update (graphify backend only)
docs/ knowledge/ .github/ .pre-commit-config.yaml .gitignore .nexus/   ← as for Claude Code
```

Codex only loads project `.codex/` config and hooks for **trusted** projects — trust the project when Codex asks.

---

## Architecture

nexus is two small Python programs in one package. The **CLI** (`nexus`) copies a workflow — 21 Markdown skills and 6 reviewer agents — into a project for Claude Code, OpenCode or Codex. The **MCP server** (`nexus-mcp`) gives those skills 10 tools for the parts that must not be guessed: reading the team's documents, pinning package versions, tracking tasks and change requests. The AI tool does the writing; nexus decides what it reads, what it may touch, and when it must stop for a person.

```mermaid
flowchart LR
    pypi["PyPI: nexus-dev-toolkit"] -- "uv tool install" --> cli["nexus (CLI)<br/>nexus_cli.py<br/>init · sync · update · doctor · uninstall"]
    user(["Team member types /evaluate"]) --> ai["AI coding tool<br/>Claude Code · OpenCode · Codex"]
    ai <-- "MCP tool calls (stdio)" --> mcp["nexus-mcp (MCP server)<br/>FastMCP · 10 tools · tools/epav/<br/>started by uvx from .mcp.json"]
    mcp -- "runs / asks" --> ext["Outside nexus<br/>22 package managers<br/>graphify / codegraph<br/>TypeSafe (only with a key)"]
    subgraph repo["Project repository"]
        tooldir[".claude/ · .opencode/ · .codex/<br/>skills, agents, hooks"]
        cfg[".mcp.json · .nexus/manifest.json"]
        docs["docs/<br/>requirements · arch-docs · designs<br/>dev-tasks · change-requests"]
        rules["AGENTS.md · knowledge/"]
        kg["graphify-out/"]
        code["app code"]
    end
    cli -- "init · sync write" --> tooldir
    cli --> cfg
    ai -- "reads skills" --> tooldir
    ai -- "edits" --> code
    ai -- "hook: graphify update" --> kg
    mcp -- "reads & writes" --> docs
```

Nothing of nexus runs on its own: the CLI runs when a person types `nexus …`, and the MCP server runs only while the AI tool has the project open. Everything else lives as files in the repository. `nexus_server.py` creates `FastMCP("nexus-dev-toolkit")`, reports nexus's own version to MCP clients and calls `register_epav_tools`; the tools are listed under [MCP Tools](#mcp-tools).

### From client brief to merged code: one ID chain

Each role writes one folder of `docs/` and cites the IDs of the folder before it. IDs are never renumbered, so a change request re-plans only the task rows that trace to what changed.

```mermaid
flowchart LR
    p["Product<br/>/brd /prd /requirements<br/>BRD.md · PRD.md<br/>BR- US- FR- AC-"] --> a["Architect<br/>/architect app<br/>ARCH doc + one ADR per epic<br/>PLATFORM doc"]
    a --> d["Designer<br/>/design app<br/>design.json<br/>DES- screens"]
    d --> s["Tech lead<br/>/scaffold (Day 0)<br/>pinned boilerplate<br/>AGENTS.md"]
    s --> t["Planner<br/>/dev-tasks-planner<br/>one CSV per epic<br/>rows with trace_ids"]
    t --> e["Dev · DevOps · Data<br/>EPAV per task<br/>/commit · /create-pr"]
    cr["/change-request<br/>edits requirements, arch, designs<br/>→ CR-n.json"] -. "trace_tasks: re-plan only traced rows" .-> t
```

### The EPAV loop

| Evaluate | Plan | ⛔ Gate | Apply | Validate |
|---|---|---|---|---|
| Stops if behind `origin/main`; `next_task` board, `load_task` row; graph query for blast radius; AGENTS.md, requirements, `ingest_architecture_doc`, design.json, `knowledge/`; infra: `load_platform` | `graphify path` / `codegraph impact` per file; numbered steps and files touched; infra: diff, rollout, rollback; data: backfill, locks; no code | Waits for **go** or `/apply` | `set_task_status` → In Progress; exactly the plan; files only — never `tofu apply`, `kubectl apply` or a write query | Runs AGENTS.md → Commands with exit codes; each acceptance criterion PASS / FAIL / PARTIAL; fixes BLOCKER / FIX NOW, logs BACKLOG; patterns to `knowledge/` |

Every step ends with a **Blockers** line: `[BLOCKED]` stops the step, `[ROADBLOCK]` will stop the task later. After Validate the person reviews `git diff`, then runs `/commit` and `/create-pr`; each shows what it will do and waits. The six reviewer agents run only when asked.

### Rules built into the code

- **Versions come from package managers** — `resolve_package_versions` runs the real lock step and returns exact pins; the model never picks a version (`tools/epav/package_resolver.py`).
- **The stack is what the architect chose** — only **Choice** lines count; detection uses a 231-entry catalog in `stack_catalog.json` with whole-word matching, so a new stack is data, not code.
- **Each file format is defined once** — task CSVs, design.json, CR records, guides and IDs each have one module in `tools/epav/formats/` that writer and reader both import; lenient reading, strict writing.
- **No silent guesses** — tools answer `ambiguous`, `empty_fields`, `not_found`, `tool_missing`, and the skill asks the person.
- **AI judgment only as a fallback** — TypeSafe is asked only with `TYPESAFE_API_KEY` set and only where rules would guess; any error falls back to the built-in rules (`tools/epav/judgment.py`).
- **People own git and live systems** — no skill commits, pushes or opens a PR; init adds ask-first rules for `git commit`, `git push`, `gh pr create/review/comment`; Codex skills can't start themselves.
- **Team files are never overwritten** — guides and templates are written once; `.gitignore` and settings are merged, append-only.
- **The graph is optional** — graphify, then codegraph, then plain file reads; `NEXUS_GRAPH_BACKEND` picks one only if its graph is built (`tools/epav/graph_backend.py`).

### One source, three AI tools

Skills and agents are written once, for Claude Code; init and sync translate them.

| | Claude Code | OpenCode | Codex |
|---|---|---|---|
| Skills | `.claude/commands/*.md` | `.opencode/commands/*.md` | `.agents/skills/<name>/SKILL.md`; EPAV steps get `allow_implicit_invocation: false` |
| Agents | `.claude/agents/*.md` | Claude-only fields stripped, `mode: subagent` | converted to `.codex/agents/*.toml` |
| MCP server | `.mcp.json`, approved in settings.json | `opencode.json` → `nexus-mcp` | `[mcp_servers.nexus]` appended to `config.toml` |
| Graph hook | settings.json PostToolUse | v1 `graphify.js`, v2 `graphify/index.ts` (async, coalesced) | `hooks.json` PostToolUse on `Edit\|Write` |
| Git asks first | `permissions.ask` | ask rules in `opencode.json` | `.codex/rules` `prefix_rule` "prompt" |

### Roles

| Role (`nexus init --role`) | Gets | First command |
|---|---|---|
| developer | All 21 skills, 6 reviewer agents, graph hook | `/scaffold` |
| devops · data | Same as developer, plus their repo's own checks (OpenTofu, kustomize, Helm, dbt, SQL, notebooks) in AGENTS.md | `/evaluate` |
| product | `/brd`, `/prd`, `/requirements`, `/change-request`, `/commit`, `/create-pr` | `/brd` |
| architect | `/architect`, `/change-request`, `/commit`, `/create-pr` | `/architect <app>` |
| designer | `/design`, `/change-request`, `/commit`, `/create-pr` | `/design <app>` |

### Upgrades that keep people's edits

- **Manifest** — `.nexus/manifest.json` stores the version, the role and a hash of every file nexus shipped. On sync, an edited file is copied to `.nexus/backup/` before it is replaced, and kept if nexus stopped shipping it.
- **Channels** — stable, or the 4.0 pre-releases. `uvx --from nexus-dev-toolkit` picks the newest stable, so on the pre channel the MCP config names `nexus-dev-toolkit>=4.0.0a0`. Versions are never pinned with `==`.
- **Unreleased builds** — installed from a git branch, the CLI writes `git+…@<commit>` into MCP configs so every teammate runs the same build; `NEXUS_MCP_FROM` points them at a local checkout.

### Repo map

| Path | Lines | Role |
|---|---:|---|
| `nexus_cli.py` | 2,680 | The CLI: init per tool, sync, update, doctor, uninstall, channel, skill/rule/agent |
| `nexus_server.py` | 28 | MCP entry point |
| `tools/channel.py` | 212 | Versions, channels, manifest, backups, prune |
| `tools/epav/package_resolver.py` | 909 | Exact package versions |
| `tools/epav/design_ingest.py` | 855 | Design exports → design.json |
| `tools/epav/formats/` | 634 | Task, design, CR, guide and ID formats |
| `tools/epav/change_request.py` | 832 | CR records and traceability |
| `tools/epav/arch_ingest.py` | 405 | Architecture docs, stack, epics |
| `tools/epav/task_loader.py` | 345 | Task board, task rows, status |
| `tools/epav/platform.py` | 527 | Platform document for DevOps |
| `tools/epav/project_rules.py` | 319 | AGENTS.md and knowledge/ |
| `tools/epav/stack_catalog.py` | 144 | Stack detection (231 technologies in the JSON) |
| `tools/epav/repo_checks.py` | 174 | Existing DevOps/data repo checks |
| `tools/epav/graph_backend.py` | 92 | graphify / codegraph selection |
| `tools/epav/judgment.py` | 58 | TypeSafe fallback |
| `tools/epav/skills/` | 21 files | The skills — the workflow itself, in Markdown |
| `tools/agents/` · `tools/templates/` | 6 · 8 files | Reviewer agents; guides, BRD/PRD templates, CODEOWNERS, pre-commit |
| `tests/` | 635 tests | 24 files; CI runs them on Python 3.10–3.15 (Linux) and 3.12 (Windows) |
| `public/` | — | nexus.coderstudio.co: docs, role guides, training |

---

## Commands

```bash
nexus init .                      # Claude Code — set up .claude/ + knowledge/ + .mcp.json
nexus init . --tool opencode      # OpenCode — set up .opencode/ + knowledge/ + opencode.json
nexus init . --tool codex         # Codex — set up .agents/skills/ + .codex/ + knowledge/
nexus --version                   # show installed version
nexus update                      # update the CLI itself; asks whether to also sync in a real terminal
nexus update --sync               # skip the prompt, always sync the current project's skills/agents too
nexus sync                        # sync built-in skills & agents to latest (custom files untouched)
nexus doctor                      # validate project setup
nexus uninstall --dry-run         # what nexus uninstall would remove, and what you'd delete by hand
nexus uninstall                   # remove nexus from this checkout (asks first) — see Uninstalling

nexus skill list                  # list all skills in .claude/commands/
nexus skill add my-review         # create a custom skill

nexus agent list                  # list all subagents in .claude/agents/
nexus agent add my-agent          # create a custom subagent

nexus rule list                   # list all rules in knowledge/rules/
nexus rule add api-standards      # create a project rule
```

---

## MCP Server

`nexus init` writes `.mcp.json` automatically. For Claude Desktop, add manually:

```json
{
  "mcpServers": {
    "nexus": {
      "command": "uvx",
      "args": ["--refresh", "--from", "nexus-dev-toolkit", "nexus-mcp"]
    }
  }
}
```

### MCP Tools

The nexus MCP server registers 10 tools. The commands call them; you rarely call one by hand.

| Tool | Parameters (default) | What it does |
|---|---|---|
| `ingest_architecture_doc` | `doc_path` (""), `module` (""), `save_summary` (false) | Reads `docs/arch-docs/` (or one app's folder): the stack from the **Choice** lines, the epics with their `Covers:` lines, ADR IDs, each document's required sections found and missing. With `save_summary` it also writes `knowledge/rules/arch-summary.md` |
| `load_platform` | `project_dir` (".") | Reads the product's platform document (`docs/arch-docs/ARCH-<PROJECT>-PLATFORM-v<N>.md`): each area's choice and state, environments, open questions, the repo's departures from it, the guide rules it breaks, and the blockers |
| `generate_project_rules` | `arch_doc_path` (""), `project_name` (""), `overwrite` (false) | Writes the `AGENTS.md` skeleton, `knowledge/rules/coding-standards.md` and `knowledge/patterns/` from the architecture |
| `resolve_package_versions` | `packages` (required), `package_manager` (""), `stack_hint` ("") | Exact pinned versions from the real package manager or registry (22 supported, from npm to cargo, cabal and conan) |
| `ingest_design_export` | `path` (""), `module` (""), `write` (false), `requirement_ids` (none) | Reads a design export (folder or .zip, any framework): screens with DES IDs, tokens, export components, rule findings; `write` saves `docs/designs/<app>/design.json`; without `requirement_ids`, D2 checks the PRD's US-/FR- IDs (FIX NOW) |
| `load_task` | `csv_path` (""), `task_id` (""), `row_index` (0) | Loads one task row (by ID across `docs/dev-tasks/`, or by file and row) with its `trace_ids` |
| `next_task` | `module` (""), `task_id` ("") | The task board: tasks ready to start (To Do, every dependency Done), who has what in progress, or one task's readiness |
| `set_task_status` | `task_id` (required), `status` (required), `assignee` ("") | Sets one task's STATUS (and ASSIGNEE) in its task file, changing only that row |
| `record_change_request` | `cr_id` (required), `title` (required for a new record; a later part keeps the record's), `base` ("HEAD"), `reason` (""), `write` (false) | Works out which requirement, ADR, epic and screen IDs and which platform-document areas a change request changed in `docs/` and which tasks it affects; `write` saves `docs/change-requests/<CR-id>.json` |
| `trace_tasks` | `csv_path` (""), `cr_id` (""), `write` (false) | Traceability for dev tasks: for one task file, the requirement, design and ADR IDs each row's text cites, proposed for TRACE_IDS (`write` fills them in, keeping existing ones); with `cr_id`, the rows across `docs/dev-tasks/` that trace to that change request's IDs |

---

## Custom Skills

```bash
nexus skill add my-code-review
# Edit .claude/commands/my-code-review.md
# Type /my-code-review in Claude Code
```

Custom skills live alongside built-in skills in `.claude/commands/` — versioned in your repo, shared across the team.

---

## License

[MIT](LICENSE)
