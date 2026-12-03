# Changelog

## [4.0.0a1] - 2026-11-22

First pre-release of nexus 4 (branch `v4`). Not on PyPI yet — run the preview as `nexus4`, next to nexus 3: `alias nexus4="uvx --refresh --from 'git+https://github.com/rcdelacruz/nexus-dev-toolkit@v4-preview' nexus"`. Once on PyPI: `curl -fsSL https://nexus.coderstudio.co/install.sh | NEXUS_CHANNEL=v4 bash` or `uv tool install 'nexus-dev-toolkit>=4.0.0a0'`. 3.x users are not affected: installers and `nexus update` on 3.x never pick pre-releases.

### Added
- TypeSafe judgments, switched on by `TYPESAFE_API_KEY` alone (no flag, no change to `.mcp.json`). nexus asks TypeSafe only where it would otherwise guess from keywords: the sections of an architecture doc that doesn't follow the guide (ADRs keep the built-in rules), design tokens its rules can't place, which technologies a doc without Choice lines really uses, and the package manager when the hint names none (confidence ≥ 0.6). Explicit sources always win, every TypeSafe error falls back to the built-in rules, and each result says which path answered (`sections_from`, `token_roles_from`, `stack_from`, `package_manager_from`). `nexus doctor` shows whether the key is set. Measured: a doc that doesn't follow the guide kept 0 sections with keywords, 3 of 4 with TypeSafe; a stack without Choice lines no longer reports Kubernetes from an "e.g. Kubernetes Secrets" mention.
- A side-by-side page of what changed from v3: [v3 vs v4](https://v4-preview.nexus-coderstudio.pages.dev/v3-vs-v4) (`public/v3-vs-v4.html`).
- **No command commits by itself.** `/brd`, `/prd`, `/requirements`, `/architect`, `/design`, `/change-request`, `/scaffold`, `/dev-tasks-planner` and the developer loop write and check their files, then stop with a suggested commit message; you review (`git diff`), then `/commit` (it makes a branch when you're on `main`) and `/create-pr` (pushes; updates the pull request if one is open; skips the code review for docs-only branches). Every role now gets `/commit` and `/create-pr`. Each command first checks whether your `main` is behind and says so — it never pulls by itself.
- **Nothing goes into git before a person has reviewed it.** `/commit` shows the branch, the files and the message and commits only after your yes; `/create-pr` shows the branch, its commits, the title and the description and pushes and opens the pull request only after your yes. A question or an edit request is not a yes — they revise and show it again.
- **`nexus sync` adds no new project files by itself.** It used to add the docs guides, BRD/PRD templates, the CODEOWNERS template and `.pre-commit-config.yaml` to any repo it ran in — including ones that aren't product projects (measured in nexus's own repo). Now it lists what's missing; `nexus sync --add-missing` adds them (`nexus init` still does). It also puts back a deleted `.mcp.json`.
- **Change requests without noise:** `ingest_architecture_doc` reads only the newest version of a doc (`ARCH-…-v2.0.md` replaces `-v1.0.md`; before, their Choice lines were merged), and `record_change_request` compares a new version with the one it replaces instead of counting every ID in it as changed. A later part of the same change — the designer's screens, merged after the requirements — is added to the same record as an `updates` entry (`new_ids`, `newly_affected_tasks`); `/dev-tasks-planner cr` re-plans only those rows.
- **Screen IDs stay put without `design.json`:** a frame that names its ID (`DES-004-book.html`, or in its `<title>`) keeps it when frames are added; `/scaffold` writes `design.json` when there's none; trace IDs whose requirement was removed drop off the screens.
- **`/pr-review` reviews every commit in a pull request** (not only the head), with the project's context and the graphify graph; without the Artifact tool (OpenCode, Codex) it prints Markdown and saves it in `.nexus/reviews/`; it posts the review to GitHub (`gh pr review`) only after your yes on the exact text.
- `trace_tasks write=true` changes only the `TRACE_IDS` cells (adding the column at the end when there is none) — it used to rewrite the whole file in nexus's layout.
- Pull request titles are Conventional Commits lines, checked with `cz check --message` before `/create-pr` shows them (a squash merge makes the title the commit on `main`).
- One "blocking" rule: a review finding of severity `important` (or `critical`/`high` in a list, or `blocked: true`) stops `/create-pr`; the code reviewer's `ReportFindings` severities never matched the old `critical`/`high` check.
- Agents have one name everywhere — the file name (`database-reviewer`, not `database`) — so the review skills reach them on OpenCode too. Reviewers stay read-only on OpenCode (`permissions` deny edits — measured on OpenCode 2.2.5); Codex has no per-agent read-only setting, so their instructions start with "Read-only". `gh pr review` and `gh pr comment` join the ask rules on all three tools.
- `/scaffold` starts `AGENTS.md` from `generate_project_rules` (previously unused); its skeleton has Commands, Structure, Design system and the review-before-git rule.
- The architect role no longer gets `/requirements` — `docs/requirements/` is the product owner's.
- **The task board.** MCP tools `next_task` (ready tasks — To Do with every dependency Done — in priority order, what waits on what, who has what in progress) and `set_task_status` (changes one row's STATUS/ASSIGNEE and no other byte of the file). `/evaluate` with no task ID shows the ready tasks and asks which; with an ID it warns when dependencies aren't Done or someone else has the task. `/apply` marks it In Progress, `/validate` marks it Done when everything passes — in the task's branch, so `main` shows it when the pull request merges.
- **`/validate` runs the project's checks** — lint, format check, type check, tests and build from `AGENTS.md` → `## Commands` (which `/scaffold` now writes) — and reports a check it couldn't run as "not run", never as passed. A criterion without a test is at most PARTIAL.
- **`/scaffold` adds Docker** (multi-stage `Dockerfile`, non-root, healthcheck; `docker-compose.yml` with the services the architecture names; `.dockerignore`) and a CI that needs no secrets: no deploys, no migrations or `db push` against a real database. Its VALIDATE runs every `AGENTS.md` command and `docker build`, and its checks are numbered 1–25 without repeats.
- **Reviewers check the project's decisions:** `/code-review` and the four specialist reviews pass the task's acceptance criteria and trace IDs, the epic's ADRs, the design files, `AGENTS.md` and `knowledge/rules/` to the reviewer, and point it at the graphify graph (docs and code) for related docs and callers. The code reviewer also checks design tokens (no raw colours or sizes) and accessibility. The database, deployment, performance and monitoring agents are read-only now, and their skills hand off to them instead of carrying their own drifted copy of the checklist.
- `/dev-tasks-planner` checks that every task names at least one real file or folder it changes.
- **DevOps and data engineers** in the team training and the CareSlot example. They join with `--role devops` or `--role data`, review the architecture (hosting and deployment; the data model and backups) and the scaffold's Docker and CI, and build their tasks with `/evaluate` … `/validate`, then `/deployment-review` / `/monitoring-review` or `/database-review`. `/dev-tasks-planner` has two more `ROLE` values, `DevOps` and `Data`. CareSlot gains an E004 Platform epic (staging on Kubernetes deployed by Argo CD, alerts, backups with a monthly restore drill — NFR-004) and the clinic manager's monthly no-show report (US-009, FR-REPORT-001); CR-001 now also re-plans the data engineer's report tasks.
- **Roles `devops` and `data`** (data = data engineers and data analysts): every command and reviewer, and `nexus init` writes the repo's own checks into `AGENTS.md` → `## Commands` when it has none — pre-commit, `tofu fmt`/`validate` per root, every kustomization builds (templates with `{{ }}` skipped), `helm lint`, ruff/pytest, `dbt parse`/`build`, `sqlfluff`, notebooks run top to bottom. Measured on an infrastructure repo: 7 checks, all ran; the kustomize and notebook checks fail when their input is broken.
- **EPAV for infrastructure, data and analysis.** `/evaluate` takes a ticket or incident and reads environments, tables and consumers, or the question and its success metric; `/plan` shows the diff, rollout and rollback (anything destroyed on its own line), reversibility and backfill, or the metric's definition and cross-checks; `/apply` changes files only — never a live system — and checks every new file reaches git; `/validate` runs the stack's checks, breaks a new check once to prove it can fail, and ends with what to verify after the merge (sync, health, use it, the logs).
- **Success metrics get IDs (`MET-001`).** The BRD template, the requirements guide (R7) and `/brd` give every success metric an ID, what is counted and the data that measures it; a change to a metric re-plans only the work that cites it (measured on CareSlot: only SCHED-004).
- **DevOps and data guides** (`/devops-guide`, `/data-guide`), built from measured worked examples; the training gains the data analyst (define the success metrics; answer "did the reminders reduce no-shows?"). CareSlot: `analysis/no_shows.py` (DuckDB, made-up data, six cross-checks).
- **Day 0 is a working app.** `/scaffold` now requires every screen to show its frame's content from mock data and every action to answer with its success or error state (nothing saved), behind a mock sign-in per role; the build gate signs in as each role. CareSlot follows: `careslot/mock_data.py` and `accounts/mock_auth.py` (any password; `patient@`, `desk@`, `dr.reyes@careslot.test`), booking, cancelling with a reason, the clinic's day with marking a no-show, a doctor's read-only day and the no-show CSV all work; the tasks now say which part of the mock they replace. Its first staging run had only empty states and a sign-in that answered "not built yet".
- **DevOps builds exactly what the architect decided — the platform document.** `/architect` now also writes the product's `docs/arch-docs/ARCH-<PROJECT>-PLATFORM-v<N>.md`: one choice per area (Hosting, Region and Data Residency, Source Control and CI, Container Registry, Deployment Method, Infrastructure as Code, Secrets, Database and Backups, Networking and TLS, Observability, Access and Approvals), each `Prescribed` by the client (with its source) or the architect's `Decision` (with an ADR or a rationale), the Environments table, the Pipeline, and Open Questions (`OQ-P<n>`, with an owner and what they block). The architecture guide gains its sections, areas and rules P1–P6. A new MCP tool, `load_platform`, reads it: each area's state (decided, partly decided, open), the environments, the open questions, **departures** (files in the repo for a tool the document doesn't name — a GitHub Actions workflow when it says GitLab CI, Terraform where it says none, Flux where it says Argo CD) and the blockers, each with who clears it. `/evaluate` reads it first for infrastructure work; `/plan` builds only on its choices and recommends the best way to build within them — a choice it needs that the document leaves open is never picked, it writes the question for the architect; `/apply` stops instead of working around a choice that doesn't work; `/validate` stops on a departure in a file the task changed; `/scaffold` writes CI for the documented CI system; `/dev-tasks-planner` plans platform tasks from its environments and pipeline and blocks a task on an open choice; the deployment reviewer reviews against it (a departure is critical). `ingest_architecture_doc` checks a platform document against its own sections (it used to report the app sections as missing). CareSlot has one (`ARCH-CARESLOT-PLATFORM-v1.0.md`, production on AWS still `OQ-P1`), and it is in the designer, tech lead, developer and data engineer start zips.
- **Every EPAV step ends with Blockers** — what only someone else can clear: `[BLOCKED]` (this step can't go on) or `[ROADBLOCK]` (the task can't reach Done until it's cleared — ask now), each with who clears it and `checked` (the command) or `not checked`. A task with something `[BLOCKED]` isn't marked Done; a failing check you can fix is an issue, not a blocker. `/scaffold` and `/dev-tasks-planner` end with them too.
- **Every role's guide has a training** — one page per role: `/product-guide`, `/architect-guide`, `/designer-guide`, `/techlead-guide` (new), `/developer-guide` (new), `/devops-guide`, `/data-guide` (data engineer and data analyst). About 2.5 hours each, self-paced: read a worked run (what our own run printed and what to notice), do the step on CareSlot with one guide card per command (type, read, answer, done), do a second item alone, then five check questions. The facilitator guides — answers questions, notices who is stuck, reviews each pull request — and runs no step for anyone. Each starts from a download made by `scripts/build_example.py`: `careslot-{architect,designer,techlead,developer,data-engineer}-start.zip` (the developer start now also holds the client pack's notes and old-system export; the data engineer's has BOOK-001/003/004 built, from `examples/careslot-training/`). Every exercise was run end to end through Claude Code on 2026-12-01 before its page was written; each page shows those times and what the runs found. Fixed along the way: BOOK-001 had a criterion no unit test can check (2 s p95 under load — now on staging); the example's `AGENTS.md` gained `## Commands`; the task board read a dependency cell with a note — `BOOK-003 (creates booking/services.py)` — as an unknown ID; PLAT-004 now matches existing doctors and books through the booking service so imported bookings get reminders; the scaffold time on the Team Training page is measured (about 40 minutes of Claude's time) instead of "about 70 minutes"; the CODEOWNERS template gave DevOps and data no folder (it predates those roles, so developers approved Docker, CI and migrations) — it now gives DevOps the `Dockerfile`, `docker-compose.yml`, `.dockerignore`, `.github/workflows/` and `deploy/`, and data every `migrations/` folder, `analysis/` and `docs/analysis/`, and a test fails when a role owns nothing.
- **`/architect` checks that pinned versions work together**, naming a package's extra (`celery[redis]`) and checking the pair: measured, it passed Celery 5.7.0 with redis-py 5.3.1, the pair that crash-looped CareSlot's worker on staging.
- **A correction is not a go.** `/brd`, `/prd`, `/requirements`, `/architect` and `/design` change the plan, show it again and wait when you correct it or narrow its scope — measured in the designer training run: "only the Booking epic's screens this time" was taken as the go-ahead and frames were written.
- **CareSlot's design system v2.** The designer's system (`docs/designs/design-system/`, also in the client pack) gains soft colour roles, a 12/16 px radius, a card shadow, an app bar with the current page marked, page heads, day and slot pickers, badges, alerts, empty states with an icon, stat tiles and tables — every text colour at least 4.5:1 in light and dark. The four frames are redrawn from it (they now show the navigation they lacked), and the scaffold's templates and theme follow: patient screens one column, the schedule wide beside the no-show report, a favicon. Still shells — no feature was added.
- **CareSlot moves its data from an old system.** The client pack gains `old-system/`: a made-up export of the clinics' old booking program (31 doctors, 14,930 patients, 6,688 appointments; Windows-1252, phone numbers typed any way, patients registered twice, doubled slots) and clinic IT's notes on it. The requirements gain `BR-007`, `US-010`, `FR-MIGR-001` and `NFR-005` (the 2 hours the old program can be stopped); the architecture gains ADR-CARESLOT-E004-003 (a re-runnable import with a dry run, a problem list and a per-day reconciliation); the data engineer's task is `PLAT-004`. The data guide's worked example, measured with a stand-in on PostgreSQL 18: every future booking is either imported or on the problem list (5,861 = 5,801 + 60), 0 mismatched doctor-days, and a second run adds nothing.
- Stack catalog: Jupyter, DuckDB, Polars, Metabase, Apache Superset, Looker, Power BI, Tableau, Great Expectations, Soda.
- **OpenCode and Codex ask before git steps too:** `opencode.json` gets `permissions` rules (`permission.bash` on OpenCode 1.x), Codex gets `.codex/rules/nexus-git.rules` (`prefix_rule` … `decision = "prompt"`); `nexus doctor` shows both. Measured: OpenCode 2.2.5 loads the rules; Codex not tested (not installed here).
- **Claude Code itself asks before every git step.** `nexus init` / `nexus sync` add `ask` rules to `.claude/settings.json` for `git commit`, `git push` and `gh pr create` — they prompt even in auto mode, on top of `/commit`'s and `/create-pr`'s own yes. `nexus doctor` shows whether they're on ("Git steps ask first"). Claude Code only; OpenCode and Codex have their own permission settings.
- `nexus doctor` ("Global command copies") and `nexus init` warn when `~/.claude/commands/` or `~/.claude/skills/` has a command with the same name as one of the project's — e.g. nexus 3 copies. Measured: such a copy ran instead of the project's `/commit`.
- The database, deployment, performance and monitoring reviewers (skills and agents) run only when asked, like `/code-review` — no more "use proactively".
- **`/create-pr` can do it all in one yes:** it commits what's left (as `/commit` would), runs the code review, pushes and opens the pull request. It doesn't review twice: `/code-review` records a fingerprint of the files it reviewed (in `.git/`, using a throw-away index — nothing is staged), and `/create-pr` reuses that review when the files are the same, in the same session or a later one. After the PR it says how to clean up once it's merged.
- **`/evaluate` and `/epav` recommend a branch for the task** when you're on `main`: named from the task (`feat/BOOK-004-free-slots`), created only when you say yes. On another task's branch they say so and recommend finishing that one first.
- **`/validate` and `/epav` end by recommending `/code-review`** (a separate reviewer reads the changes) before your own review and `/commit`. It stays optional and nothing starts it by itself: `/code-review` and the `code-reviewer` agent no longer run "proactively" after code changes. The review only reports; you pick the findings to fix. `/create-pr` reuses that review when nothing changed since.
- `/change-request` records architecture-only and design-only changes: an edited epic ADR re-plans that epic's task file, an edited screen (its `design.json` entry or its frame file) re-plans the rows that trace it. Before, both came back as "no changes".
- Commit messages are checked from the first commit: `nexus init` (every role, every clone — git hooks don't travel with `git clone`) writes `.pre-commit-config.yaml` with commitizen's `commit-msg` check and installs both git hooks through `uvx pre-commit` (so the formatter and linter `/scaffold` adds run in every clone too); `nexus doctor` shows whether the check is on; `nexus sync` does the same for older projects. An existing `.pre-commit-config.yaml` is never edited. `/design` now commits as `docs(design): …` (`design(…)` isn't a Conventional Commits type), and `/scaffold` adds the stack's hooks next to the check instead of replacing it — on husky stacks it moves the check into `.husky/commit-msg`, with no second checker such as commitlint.
- `nexus init` / `nexus sync` keep `.gitignore` and `.graphifyignore` up to date: the per-role tool folder (`.claude/`, `.opencode/`, `.codex/` + `.agents/`) and `graphify-out/` are git-ignored, and the knowledge graph skips nexus's bookkeeping, minified/vendored files and lock files. Only missing lines are appended — never removed or reordered. `/scaffold` merges the stack's own lines into both and checks them. Measured on the CareSlot team run: 1021 → 883 graph nodes, the 138 removed all from `.nexus/manifest.json` and a vendored `htmx.min.js`.
- Release channels. `nexus update` on a pre-release follows the next pre-release (a1 → a2 → b1 → rc1) and moves you to the stable channel once 4.0.0 is out. `nexus channel show | v4 | stable` switches the CLI and the current project together; going back to stable removes v4-only files nexus wrote (never ones you edited) and resets the MCP config. Upgrades use `uv tool install --reinstall` with a version range — never `uv tool upgrade` (can silently do nothing) and never a pin (never upgrades).
- MCP configs follow the CLI's channel. Plain `uvx --from nexus-dev-toolkit` picks the newest stable even when you run a pre-release, so on the pre channel nexus writes `--from 'nexus-dev-toolkit>=4.0.0a0'`; `nexus sync` moves existing `.mcp.json`, `opencode.json` and `.codex/config.toml` entries (custom commands are left alone).
- Project manifest `.nexus/manifest.json`, one per checkout (git-ignored): the nexus version and role that last synced it and the hash of every file nexus wrote. `nexus sync` now backs up a built-in you edited (`.nexus/backup/`, git-ignored) before replacing it, and removes files nexus no longer ships only if they're unedited. `nexus doctor` shows the version and role the checkout was set up with.
- Shared format definitions (`tools/epav/formats/`): task files, traceability IDs, guides, `design.json`, change-request records — each defined once with its own format version, read leniently, written in one documented layout.
- Traceability IDs follow the project's own scheme (defaults: `US-`, `FR-<AREA>-`, `NFR-`, `NFR-SEC-`, `AC-`, epics `E001`, `ADR-…-001`). `load_task` returns `trace_ids` found in the task.
- Stack from explicit decisions: `detect_from_choices()` reads `**Choice**:` lines and the "Choice" column of decision tables, ignoring superseded/rejected choices, "e.g." examples and quoted remarks.

- Role commands, each running EVALUATE → PLAN → stop for approval → APPLY → VALIDATE on `docs/` only, then stopping for your review (`/commit` and `/create-pr` do the git steps):
  - `/requirements [source]` — import or write the product's requirements into `docs/requirements/` with stable IDs in the project's own scheme; moves BRD/PRD files out of `docs/arch-docs/`.
  - `/architect <app>` — architecture document + ADRs following the team's guide, every requirement covered, decisions on `**Choice**` lines — and **the product split into epics**: one ADR file per epic (`Epic: E001 — <name>`, `Covers: US-…, FR-…`), every story and functional requirement in exactly one epic. Designs and dev tasks (one CSV per epic) follow the epics.
  - `/design <app>` — optional. `--system <path>` creates every screen, epic by epic, from the designer's own design system (tokens, components, rules, or a Claude Design design-system export) and nothing else; with an export path it reviews an existing export (folder or .zip) against the design guide and the requirements. Writes `design.json`. Designers who work in Claude Design (Claude Desktop) or Figma Make can skip it: copy the export into `docs/designs/<app>/` and `/scaffold` reads it directly.
  - `/change-request <CR-id> "<title>"` — edit requirements → architecture → designs first, then record exactly which IDs changed and which dev tasks they affect.
- `/brd` and `/prd` for product owners and business analysts — write the product's Business and Product Requirements Documents (one each, for the whole product: `docs/requirements/BRD.md`, `PRD.md`; `/brd` takes a problem description, files with the product's requirements, or nothing) from templates (`docs/requirements/templates/`), interviewing for anything the sources don't say (never invented): business rules `BR-001…` with success metrics, then personas, user stories with acceptance criteria and functional/non-functional requirements, each citing the business rule it serves. `/requirements` stays the importer for documents you already have.
- Team training (the docs page “Team Training”) and a CareSlot client pack (`examples/careslot-client-pack/`, downloadable as `careslot-client-pack.zip`): a real team — product owner, architect, designer, tech lead, developers, a facilitator — builds CareSlot with the real commands in one shared GitHub repo, each person in their own clone with their own `--role`, work reaching `main` through reviewed pull requests, ending with the client's change request. The finished `examples/clinic-appointments` is what a run looks like. The pack unzips straight into `docs/`; each step shows sample prompts for talking to Claude after the command, and `/brd` and `/prd` take the follow-up "ask me the open questions one by one".
- `nexus init` / `nexus sync` approve the nexus MCP server and its tools in `.claude/settings.json` (`enabledMcpjsonServers`, `permissions.allow: mcp__nexus__*`), merged into what's there. Claude Code applies them once the folder is trusted, so the "New MCP server found" question and the per-call prompts go away — the folder-trust question stays (a repository can't approve itself).
- A nexus installed from git (`uv tool install 'git+https://github.com/rcdelacruz/nexus-dev-toolkit@v4-preview'`) or a local wheel writes MCP configs that run that same build — a git install as `git+…@<commit>`, identical on every teammate's machine, so a team can try a build before it is on PyPI. `nexus update` on a git install reinstalls the newest commit of its branch, and `nexus sync` then moves the project's MCP entry to that commit; `nexus channel stable` goes back to PyPI. Run through uvx (the `nexus4` alias), `nexus update` and `nexus channel` install nothing — they used to replace the installed nexus 3 with the preview.
- Example project `examples/clinic-appointments` ("CareSlot", made up): BRD → PRD → architecture + ADRs (Django + htmx, deliberately not React) → designs (frames, tokens, a React export kept as reference) → the tech lead's Day 0 scaffold (Django 5.2.19, versions pinned by resolve_package_versions, `manage.py check` passes) → dev tasks planned against that code, with TRACE_IDS → change request CR-001, with a role-by-role WALKTHROUGH.md and a CR-002 exercise. Its generated parts come from nexus's own tools (`scripts/build_example.py`) and CI runs nexus's checks on it.
- `nexus init --role developer|product|architect|designer`. Product owners get `/brd`, `/prd`, `/requirements`, `/change-request`; architects and designers get only their commands and the MCP server — no reviewer agents, no graphify hooks. `sync` and `doctor` follow the role recorded in `.nexus/manifest.json`.
- Per-project guides, written once and never overwritten: `docs/requirements/REQUIREMENTS-GUIDE.md`, `docs/arch-docs/ARCHITECTURE-GUIDE.md` (9-section template, ADR template, team patterns), `docs/designs/DESIGN-GUIDE.md` (export format, states, breakpoints, colours from tokens). Each has a `nexus-guide` block with the rules and severities the role commands check; without a project guide, nexus's defaults (the same rules) apply. A CODEOWNERS template is written to `.github/CODEOWNERS.nexus-template` (not live until you rename it).
- MCP tool `ingest_design_export`: reads HTML frames, token CSS (light/dark), tailwind.config, tokens.json and code exports (React/Next/Vite/Vue/Svelte/Angular/Flutter — also without package.json) from a folder or zip, by content; skips build output; matches frame colours to tokens (hex/rgb/hsl/oklch); pairs frames with components; keeps screen IDs (DES-001…) stable across re-imports; previews by default.
- MCP tools `record_change_request` (reads the git diff of `docs/` and judges each changed line by the ID it is about — the ID it starts with, or its section heading's — so IDs merely mentioned don't count → changed/added/removed requirement IDs → the dev-task rows that trace to them; writes `docs/change-requests/CR-xxx.json`) and `trace_tasks` (proposes and fills the optional `TRACE_IDS` column from the IDs a task already cites; lists a CR's affected rows). `/dev-tasks-planner cr <CR-id>` re-plans only those rows.
- `ingest_architecture_doc` follows the project's guide: section names, the stack from `**Choice**` lines and Choice tables (prose mentions are labelled unconfirmed), only ARCH/ADR files (BRD/PRD files in arch-docs are skipped with a note), one module at a time (`module=`), explicit status with the missing sections.
- `load_task` with only a task ID (`/evaluate BOOK-004`) uses the one task file that has that ID; an ID in several files is reported as ambiguous with the files listed. `/dev-tasks-planner` gives task IDs that are unique across a module's CSVs (an epic prefix: `BOOK-001`, `SCHED-001`) and checks it.
- `ingest_architecture_doc` returns the `epics`: one per ADR file (an `Epic: E005 — <name>` line, or the file name `ADR-<PROJECT>-E005-<Name>-v1.0.md`), with its id, name, slug and the IDs on its `Covers:` line; the newest version of an epic's file wins.

### Fixed
- Stack detection ignores what a Choice line says it does not use ("Django + htmx, not a React SPA", "templates instead of the React export", "the React export is a reference only").
- `ingest_design_export`: a note that a screen does not have a state ("empty: not applicable", "no disabled state") no longer counts as that state.
- `ingest_design_export`: route pages written in plain `.js`/`.ts` (Next.js `app/<route>/page.js`, `pages/*.js`, SvelteKit `+page.ts`) are screens — a Next.js export copied in on its own gave 0 screens. Design-system / style-guide pages are not screens.
- `load_task` could not read task files with uppercase headers (`TASK_ID`, `USER_STORY`…) — the layout `/dev-tasks-planner` itself writes. It returned "not found" or blank fields without an error. Headers are now matched in any case/spacing, with or without an Excel BOM. Every result has a `status` (`found`, `empty_fields`, `not_found`, `ambiguous`, `no_file`, `invalid_file`, `out_of_range`); blank required fields are reported, never passed on silently; a name that matches files in several modules lists them instead of picking one.
- Stack detection: "React Native" no longer also reports "React".
- `record_change_request`: a new story added with its acceptance criteria is listed as added, not changed.
- `resolve_package_versions` runs package managers in a worker thread, so a long resolve no longer blocks the MCP server's other tools.

### Changed
- `.nexus/` is per checkout and git-ignores itself: each person's manifest records their own role and the files nexus wrote for it, so teammates with different roles in one repository never overwrite each other's.
- After `nexus init`, the "type …" hint names the role's own first command (`/brd`, `/architect <app>`, `/design <app>`; `/scaffold` for the tech lead).
- `nexus init` adds the three guide files to `docs/` when they are missing (3.x created folders only); `nexus sync --add-missing` does the same for older projects. Existing files are never touched or overwritten.
- `/scaffold` reads the design summary instead of the never-shipped `ingest_figma_zip`, and builds the UI in the stack the architecture doc chose — reusing a React export only when that stack is React.
- CI runs the tests on Python 3.10, 3.11, 3.12 and 3.13 (was 3.12 only). Publishing to PyPI now waits for those tests to pass (3.2.0 was published while a test failed). Pre-releases publish from `v4` only, stable releases from `main` only.
- `scripts/release.py` checks the whole release checklist and builds + tests a clean checkout before anything is pushed.
- `install.sh`: `NEXUS_CHANNEL=v4`.

## [3.2.1] - 2026-11-23

### Fixed
- `load_task` could not read the task CSVs `/dev-tasks-planner` writes. Their headers are upper case (`TASK_ID`, `DESCRIPTION`, …), and `load_task` only looked up lower-case names, so a task ID was "not found" and a loaded row came back with an empty task ID, description and acceptance criteria. Headers are now matched regardless of case, spaces, hyphens or a byte-order mark (`TASK_ID`, `Task ID` and `task-id` all read as `task_id`), and task IDs match regardless of case. `_all_fields` keeps the CSV's own column names.

## [3.2.0] - 2026-11-22

### Added
- Stack detection for most of the world's stacks: `generate_project_rules` now reads the stack from a data catalog (`tools/epav/stack_catalog.json`, 221 technologies across languages, frameworks, databases, mobile, cloud, IaC and more) instead of 8 hardcoded tags. Adding a stack is a JSON entry, not code. Matching is whole-word, so "t3" no longer matches inside other words and "go" never matches inside "mongo". Names that are also English words (Go, Rails, Swift) match only when capitalised. The stack line lists technologies in the order the doc mentions them.
- `resolve_package_versions` supports 22 package managers: npm, pnpm, yarn, bun, pip, uv, poetry, pipenv, composer, bundler, dotnet, swiftpm, cocoapods, mix, cabal, conan, maven, gradle, sbt, pub, go, cargo. Each one runs the real tool in a temp directory and reads the lock file it writes; maven, gradle and sbt read Maven Central, and CocoaPods reads its trunk API. All 22 resolved a real package before release.
- The result now carries a `status`: `resolved`, `partial`, `failed`, `unsupported` (unknown package manager or a stack it can't detect — it no longer falls back to npm) or `tool_missing` (with the install hint). In every non-resolved case the instructions say to stop and never write versions from memory.
- `/scaffold` is stack-neutral: an Ecosystem reference table (manifest, lock file, install, build, lint, pre-commit hooks per ecosystem) and design-token formats per UI stack replace the Next.js-only steps.

### Fixed
- `resolve_package_versions` returned no versions for Go and Dart/Flutter (no module/project was initialised in the temp directory). Both now resolve.
- Version specs: `~5.1` and exact `5.2.3` pins are read correctly for Python, and pre-releases (alpha, beta, RC, milestone, snapshot) are skipped when picking the newest version.

## [3.1.12] - 2026-11-06

### Added
- OpenCode v2 support, verified on v2.2.5 (v1 keeps its layout). Commands, agents and `opencode.json` are written the same for v1 and v2; the graphify plugin is the one piece that differs, because v2 doesn't run v1 plugins. `nexus init` / `nexus sync` read `opencode --version` and write `.opencode/plugins/graphify/index.ts` for v2 or `.opencode/plugins/graphify.js` for v1 (v2 when the version can't be detected). `nexus sync` never deletes the other form. The v2 plugin runs `graphify update` asynchronously and coalesces overlapping runs, so it can't stall OpenCode v2's shared background service.
- `nexus init` extends an existing `opencode.json` that is already on v2's `mcp.servers` shape instead of creating a mixed flat + `servers` file. New files keep the flat `mcp` map, which v2 accepts.
- `nexus doctor`: shows the installed OpenCode major version, accepts both `mcp` and `mcp.servers` for the `nexus-mcp` entry, and warns when the graphify plugin on disk is one your installed OpenCode won't run (or a legacy `graphify.js` v2 ignores).

- README and docs: a "Quick try-out" for training and demos — `nexus init ~/nexus-test-opencode --tool opencode --graph-backend graphify` (creates the folder, no prompts), a small sample architecture doc for `/scaffold` to read, then `nexus doctor`, `opencode` and the `/scaffold` flow.
- README and docs: how to install or upgrade to OpenCode v2 (`curl -fsSL https://opencode.ai/v2/install | bash`, `opencode upgrade --major`) — in the Setup steps and next to the OpenCode layout — and to run `nexus sync` in each project afterwards. The nexus-dev-toolkit Setup step also gets install-check commands (`nexus --version`, `uv tool list`), since other packages (e.g. `nexus-toolkit`) install a `nexus` command too.

### Fixed
- Docs page layout: a wide code line no longer pushes a whole Setup step (and its code blocks) past the column edge — the "Install graphify" and "Build the knowledge graph" steps had the same overflow before this release. The content column is also wider (max 820px → 1100px) and now shrinks with the window instead of forcing a sideways scroll.
- `nexus init --tool opencode` offered to install OpenCode with `https://opencode.ai/install`, and `nexus doctor` hinted the same command — that installer only installs OpenCode 1. Both now use `https://opencode.ai/v2/install`.
- OpenCode reviewer subagents never loaded on v2: the frontmatter written to `.opencode/agents/*.md` had its closing `---` glued onto the last field (`…after code changes.---`), so it was never closed — 0 of the 6 agents registered on OpenCode v2.2.5. The closing delimiter now sits on its own line. Run `nexus sync` in existing projects to repair them.
- OpenCode agents are now marked `mode: subagent`. Without it, v2 registers them as primary agents rather than subagents.
- The graphify auto-update hook was silently dead on OpenCode v2 (`failed to load plugin: Plugin must export a default definition with an id and an effect or setup function`).

## [3.1.11] - 2026-10-29

### Added
- `nexus init` (all tools) creates `docs/arch-docs/`, `docs/dev-tasks/`, `docs/designs/` and `docs/requirements/` — the folders the workflow reads reference docs from. Folders only: existing files in `docs/` are never touched. Re-running `init` on an existing project adds any missing ones. `nexus doctor` shows a warn-only "Docs dirs" row.

## [3.1.10] - 2026-10-29

### Added
- `nexus init --tool codex` — sets up nexus for OpenAI Codex: skills in `.agents/skills/<name>/SKILL.md` (EPAV steps get `agents/openai.yaml` with `allow_implicit_invocation: false` so Codex never starts `$apply`/`$commit` on its own), reviewer subagents converted to `.codex/agents/*.toml`, the nexus MCP server appended to `.codex/config.toml` (existing config never rewritten), and a graphify `PostToolUse` hook in `.codex/hooks.json`. `nexus sync` and `nexus doctor` understand Codex projects.

### Changed
- `code-reviewer` agent and `/code-review` skill fall back to printing findings as a numbered list when the Claude Code-only `ReportFindings` tool isn't available (OpenCode, Codex).

## [3.1.9] - 2026-09-15

### Fixed
- `nexus update --sync` (and the interactive "also sync?" prompt) silently missed any skill/agent added in the exact version just installed. Root cause: after the upgrade subprocess completed, sync ran in the same process using `_BUILTIN_SKILLS`/`_BUILTIN_AGENTS` as they were imported at process start — i.e. the pre-upgrade list — so a just-added built-in never got copied even though the on-disk package was already correct. `update` now re-execs `nexus sync` as a fresh process after a real upgrade, so it always reflects the version actually installed. A plain `nexus sync` (no preceding upgrade) was never affected.

## [3.1.8] - 2026-09-15

### Added
- `pr-review` skill and `pr-verifier` agent — deep-verify a specific commit/PR by SHA or GitHub URL against its own claims: reads every changed file's real diff, cross-references project specs/docs, and actually builds/tests the code in an isolated git worktree instead of trusting the commit message or a green CI badge.
- `dev-tasks-planner` skill — generates or reconciles `docs/dev-tasks/*.csv` files for a module/epic from its architecture doc + ADRs, following the same EVALUATE → PLAN → APPLY → VALIDATE cycle as `/scaffold`, with STATUS values reconciled against real repo state rather than the ARCH doc in the abstract.

### Fixed
- `tests/test_cli.py::test_doctor_healthy_project` asserted a hardcoded built-in skill/agent count; now derives the expected counts from `_BUILTIN_SKILLS`/`_BUILTIN_AGENTS` so it can't drift again.

## [3.1.7] - 2026-08-20

### Fixed
- `nexus install`/`nexus update --sync`/`nexus sync`/`nexus doctor` now recognize `commit.md` and `create-pr.md` as built-in skills. They were added to `tools/epav/skills/` in v3.1.5 but never added to `nexus_cli.py`'s `_BUILTIN_SKILLS` list, so they were silently skipped during install/sync and not detected by `nexus doctor`.

## [3.1.6] - 2026-08-13

### Fixed
- **Critical:** pin `mcp[cli]` to `<2.0.0`. `mcp` 2.0.0 (published 2026-07-28) removed/relocated `mcp.server.fastmcp`, which `tools/epav/__init__.py` imports — this broke `nexus` for anyone doing a fresh install or running `nexus update`/`uvx --refresh` on or after that date, with `ModuleNotFoundError: No module named 'mcp.server.fastmcp'`. v3.1.5 shipped with this dependency unpinned; upgrade to v3.1.6 to fix. Migrating to the `mcp` 2.0.0 API is tracked as follow-up work.

## [3.1.5] - 2026-08-12

### Added
- `/commit` and `/create-pr` skills (`tools/epav/skills/commit.md`, `create-pr.md`) — staged, well-formed commit creation and PR opening (with a mandatory `/code-review` gate before opening the PR). Documented in `public/docs.html` under Built-in Skills → Git.

### Changed
- `code-reviewer` agent and `/code-review` skill are now read-only: the agent reports findings via `ReportFindings` instead of editing files, defaults to scoping the review to what actually changed (git diff / commits ahead of base) instead of the whole repo, and verifies each finding against a concrete failure scenario before reporting it.

## [3.1.4] - 2026-07-18

### Added
- **codegraph support** — nexus now supports [codegraph](https://github.com/colbymchenry/codegraph) as an alternative to graphify for EPAV's knowledge-graph blast-radius checks. Pick one at `nexus init`'s interactive `--graph-backend` prompt (or pass `--graph-backend graphify|codegraph|none` to skip it); `nexus doctor` detects and reports which is active, and warns if both are installed/built in the same project (graphify wins ties by default; override with `NEXUS_GRAPH_BACKEND=codegraph`).
- `tools/epav/graph_backend.py` — shared detection/query-dispatch module used by `nexus doctor`, `load_task`, and the EPAV skill instructions.
- EPAV skills (`/evaluate`, `/plan`, `/apply`, `/validate`, `/epav`) now branch their knowledge-graph instructions between graphify and codegraph depending on which is active.
- `nexus doctor` and `nexus update` now check PyPI for the latest published version and flag when you're outdated; `public/index.html` and `public/docs.html` show the same reminder as a banner, checked client-side against PyPI directly.
- `nexus update --sync` / `-s` — also syncs the current directory's built-in skills/agents right after upgrading the CLI (skipped gracefully if the current directory isn't a nexus project). Without the flag, `nexus update` asks interactively whether to sync too (in a real terminal — scripted/CI runs skip the prompt and just print the reminder, same as `nexus init`'s existing prompts).

### Changed
- `nexus init` no longer unconditionally scaffolds the graphify `PostToolUse` hook — only when graphify is the chosen backend. codegraph manages its own sync daemon, so nothing is scaffolded for it.

## [3.1.3] - 2026-07-01

### Added
- `nexus sync` — sync built-in skills and agents to latest versions in an existing project; custom files are never touched
- `nexus doctor` — validate project setup: checks tool binaries, MCP config, built-in skills/agents, knowledge dirs, graphify install and graph

### Fixed
- `_check_and_offer_install()` now skips interactive prompt in non-interactive/CI environments (`sys.stdin.isatty()` check) — fixes GitHub Actions test failures

## [3.1.2] - 2026-07-01

### Added
- `nexus init --tool opencode` — full OpenCode support:
  - Copies skills to `.opencode/commands/`
  - Copies subagents to `.opencode/agents/` (Claude Code-only frontmatter stripped)
  - Writes `.opencode/plugins/graphify.js` for auto knowledge graph updates via `tool.execute.after`
  - Writes `opencode.json` with MCP server config
- Tool installation check: `nexus init` detects if Claude Code / OpenCode is missing and offers to install before proceeding
- Docs: OpenCode MCP config example, graphify plugin note in `/apply` section

## [3.1.1] - 2026-06-21

### Added
- `nexus --version` / `-V` flag to show installed version
- `nexus agent add <name>` — create a custom subagent in `.claude/agents/`
- `nexus agent list` — list all subagents in `.claude/agents/`
- Docs: "run inside your project folder" guidance in nexus init section
- Docs: commands table updated with agent subcommands and `--version`
- Docs: `nexus init` output tree now shows all reviewer skills and agents

## [3.1.0] - 2026-06-21

### Added
- 5 built-in reviewer skills: `/code-review`, `/database-review`, `/deployment-review`, `/performance-review`, `/monitoring-review` — copied to `.claude/commands/` on `nexus init`
- 5 built-in subagents copied to `.claude/agents/` on `nexus init` — stack-agnostic, review-focused
- Documentation URL added to PyPI project metadata

### Changed
- Package description updated to reflect Claude Code specificity (not LLM-agnostic)
- README aligned with docs.html: Day 0 flow, reference docs step, graphify step

### Fixed
- CI workflows upgraded to Node.js 24 native action versions (checkout@v7, setup-python@v6, setup-uv@v8.2.0)

## [3.0.1] - 2026-06-21

### Added
- ASCII logo displays when running `nexus` — cyan branded header with version

### Fixed
- graphify documented as prerequisite in README and docs with pros/cons trade-off
- install.sh: interactive graphify setup prompt with graceful non-interactive fallback
- CHANGELOG: corrected 3.0.0 entries to reflect actual v3 architecture

## [3.0.0] - 2026-06-21

### Added
- Initial release — Claude Code workflow toolkit, Day 0 + Day 1 EPAV methodology
- `nexus init` — writes `.claude/commands/`, `.claude/settings.json` (graphify PostToolUse hook), `knowledge/`, `.mcp.json` directly into any project
- `nexus skill add/list` — manage custom skills in `.claude/commands/`
- `nexus rule add/list` — manage project rules in `knowledge/rules/`
- `nexus update` — self-update via uv or pip
- Built-in skills: `/scaffold`, `/evaluate`, `/plan`, `/apply`, `/validate`, `/epav`
- MCP server with 4 tools: `ingest_architecture_doc`, `load_task`, `generate_project_rules`, `resolve_package_versions`
- `install.sh` — interactive installer with optional graphify setup prompt
- graphify integration: PostToolUse hook auto-updates knowledge graph after every file edit; EPAV skills query graph for blast radius and cross-file context
