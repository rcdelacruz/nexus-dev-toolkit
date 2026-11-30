# /evaluate

**EVALUATE** — Step 1 of the E→P→A→V cycle. Orient fully before writing any plan or code.

## Arguments

`/evaluate [task ID | task description | CSV path]`

No argument → pick the task from the board: run the `next_task` MCP tool (with `module=<module>` when there's more than one), show the **ready** tasks (STATUS To Do, every dependency Done) in its order — task ID, priority, summary — plus who has what **in progress**, and ask which one to start. Never pick for the user.

## Steps

### 0 — Up to date?

Start from the team's latest work: `git fetch -q origin` (skip it when `git remote` prints nothing); if `git rev-list --count HEAD..origin/main` is above 0, say how many commits behind the user is and that they should pull `main` first (`git switch main && git pull`) — then wait for them.

### 1 — Orient with your knowledge graph (if one exists)

Check which backend this project has built, and use the matching query:

- `graphify-out/graph.json` exists → `graphify query "<task context from args>"`
- `.codegraph/codegraph.db` exists → `codegraph explore "<task context from args>"`
- If both exist, graphify is used by default — set `NEXUS_GRAPH_BACKEND=codegraph` to prefer codegraph instead (`nexus doctor` shows which is active).
- Neither exists → suggest `/graphify .` (or `codegraph init`) then continue without it.

Note which communities/symbols and high-degree nodes are in the blast radius.

### 2 — Load context in priority order

1. **CSV task** — if `docs/dev-tasks/` exists, load the matching row. Fields `user_story`, `description`, `acceptance_criteria`, `dependencies` are the context.
2. **AGENTS.md** — load coding standards from project root if present.
3. **Requirements** — the task's `trace_ids` (from `load_task`) point into `docs/requirements/` (product-wide); read those requirements and their acceptance criteria.
4. **Architecture doc** — `ingest_architecture_doc` with `module=<module>` (or scan `docs/arch-docs/<module>/`) for the relevant section; the stack is what its **Choice** lines say.
5. **Design** — if the task has UI, read `docs/designs/<module>/design.json` for the screens (DES-ids) it touches — or, when the designs were copied in without `/design`, the frames themselves (`ingest_design_export`, write=false).
6. **knowledge/** — check `knowledge/rules/`, `knowledge/patterns/`, `knowledge/prompts/dev/` for prior patterns.

**Infrastructure, data and analysis work** (DevOps, data engineers, data analysts — often a ticket or an incident, passed as
a description). Name the kind of work, then read what it needs — read-only, never a change:
- **Infrastructure** (`*.tf`, kustomize, Helm, CI, Dockerfiles): which environment, cluster/namespace and apps it touches;
  their current state (`kubectl get`/`describe`/`logs`, the GitOps tool's status); what depends on them.
- **Data engineering** (migrations, pipelines, dbt models, backups): the tables or models, their size (`count(*)` on
  staging), every consumer (reports, APIs, other jobs), whether existing rows need a backfill.
- **Data analysis** (a question, a metric, a report): the question in one sentence and who asks it; the success metric it
  measures (`MET-` in the BRD) and its definition; sources, grain, date range and time zone; known caveats. Data is read
  from staging or a read replica — never written, never production unless the person says so.

If `load_task` returns a status other than `found` (`empty_fields`, `ambiguous`, `not_found`, `invalid_file`), report it and ask — never fill a blank field or pick a file yourself.

**Can this task start?** Run `next_task` with `task_id=<id>` and check its `task`:
- `ready: false` → name each dependency that isn't Done and its status ("BOOK-004 waits on BOOK-003 — To Do"), and ask whether to start anyway or pick a ready task.
- STATUS `In Progress` with someone else's ASSIGNEE, or `Done` → say so and ask before going on.
- STATUS `Blocked` → show the row's **Fallback** and ask.

### 3 — Output this summary, nothing else

```
EVALUATE SUMMARY
────────────────
Task:        <what we are building>
Kind:        <code / infrastructure / data engineering / data analysis>
Touches:     <files / modules / graph communities or symbols — infra: environments, apps; data: tables, consumers; analysis: question, MET-, sources>
Depends on:  <what must already exist>
Constraints: <from AGENTS.md, arch doc, acceptance criteria>
Risk:        <god nodes or high-degree nodes in blast radius>
Ready:       <yes / waits on: BOOK-003 (To Do)>
Branch:      <current branch> — <"this task's branch" / "recommended: a new branch, see below">
```

### 4 — Recommend a branch for this task

Each task gets its own branch, so its pull request holds only this task. Check `git branch --show-current`:

- **On `main`** (or `master`, the repo's default branch) → recommend a new branch named from the task: `<type>/<TASK-ID>-<short-slug>` — `feat` for new behaviour, `fix` for a bug, `refactor`/`test`/`docs` when that's the whole task; the slug is 2–5 lowercase words from the task title, e.g. `feat/BOOK-004-free-slots`. If that name exists, add `-2`, `-3`…. If there are uncommitted changes, say they'll come along to the new branch.
- **On a branch whose name has this task's ID** → nothing to do; say so on the Branch line.
- **On another task's branch** → say so, and recommend finishing that one first (`/commit`), then `git switch main && git pull`, then this task's branch.

Recommend it — don't create it on your own. Create the branch (`git switch -c <name>`) only when the user says yes; nothing else in git changes.

### 5 — Stop

Do NOT plan. Do NOT write code. End with:

> "Ready to /plan. Recommended first: a branch for this task — `feat/BOOK-004-free-slots`; say yes and I'll create it. Then type `/plan` for the implementation blueprint."

(Leave out the branch sentence when the user is already on this task's branch.)
