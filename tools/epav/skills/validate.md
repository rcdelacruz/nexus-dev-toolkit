# /validate

**VALIDATE** — Step 4 of the E→P→A→V cycle. Verify the implementation before calling it done.

## Prerequisite

APPLY must be complete.

## Steps

### 1 — Knowledge graph blast radius check

- `graphify-out/graph.json` exists → `graphify query "<what we just built>"`
- `.codegraph/codegraph.db` exists → `codegraph explore "<what we just built>"`
- Neither exists → skip, and note in VALIDATE COMPLETE that this check was unavailable.

Check: does anything that references the changed files now behave unexpectedly? Flag any community/symbol boundary crossings that weren't in the plan.

### 2 — Run the project's checks

Run every check the project defines and read the output — never report a check you didn't run:
- The commands are in `AGENTS.md` → `## Commands` (`/scaffold` writes them): lint, format check, type check, tests, build. No such section → use the stack's row in `/scaffold`'s Ecosystem reference (Build gate, Lint / format) and the project's test runner, and say that AGENTS.md lacks the commands.
- Run them one by one. For each: the command, its exit code, and for a failure the lines that matter.
- A failing check is a `[BLOCKER]`. A check that can't run here (a missing tool, a service that isn't up) is reported as **not run** with the reason — never as passed.
- New behaviour needs a test: an acceptance criterion with no test that exercises it is at most `PARTIAL`.
- A check that can't fail proves nothing: when you add one, break its input once and see it fail.

The checks that fit the kind of work (when `## Commands` lacks them, run them and say so):
- **Infrastructure:** `load_platform` again — a `departures` entry in a file this task created or changed is a
  `[BLOCKER]` (the document decides; change the file, or the architect changes the document); departures elsewhere are
  listed, not fixed here. Then format and validate (`tofu fmt -check`, `tofu validate`), every kustomization builds, `helm lint`,
  a server-side dry run (`kubectl apply --dry-run=server`) when you have read access, and the plan or diff you expected —
  an unexpected destroy or replace is a `[BLOCKER]`.
- **Data engineering:** `dbt build`/tests on staging; a migration run up (and down) on a scratch database; row counts and
  freshness before and after; for a backup change, a restore into something throwaway with a marker row checked.
- **Data analysis:** run it twice — same numbers; totals reconcile with the source; no join multiplies rows; nulls and
  time zones handled; no value that can't be right; a notebook runs top to bottom; the answer states the question, the
  number, its definition and its caveats.

### 3 — Check against acceptance criteria

Load the acceptance criteria from the CSV task (or EVALUATE summary). For each criterion:

```
[ ] <criterion> — PASS / FAIL / PARTIAL
```

### 4 — Classify all issues found

```
[BLOCKER]   — prevents merge, must fix now
[FIX NOW]   — significant issue, fix before moving to next task
[BACKLOG]   — minor, log to knowledge/retros/ and defer
```

### 5 — Fix all BLOCKERs and FIX NOWs before continuing

Do not move to the next task until the implementation passes all acceptance criteria.

### 6 — If a pattern was discovered, contribute it back

If APPLY revealed a better approach or a non-obvious constraint:

```bash
# Append to knowledge/patterns/ or knowledge/rules/coding-standards.md
```

### 6b — After the merge: verify where it runs

Green checks and a healthy dashboard prove the process answers, not that the change works. For infrastructure and anything
deployed, list what the person checks once the pipeline has run: the sync or apply finished with the expected diff; the
health status; then **use it** — open each changed screen, call each changed endpoint, run the report — and read the
request log for exactly those requests. For data: the job ran, row counts and freshness are as expected. Put the list
in VALIDATE COMPLETE under `After merge:`.

### 7 — When clean

A blocker someone else must clear (see Blockers in `/evaluate`) keeps the task from Done just like a failing check.

Every check passed, every criterion is PASS, nothing is `[BLOCKED]` and no `[ROADBLOCK]` holds up a criterion → run `set_task_status` with `task_id=<id>`, `status="Done"` (only that row changes; it reaches `main` with this task's pull request). Anything left FAIL/PARTIAL or not run → leave the status as it is and say why.

```
VALIDATE COMPLETE
─────────────────
Checks run:       lint ✓, types ✓, tests ✓ (42 passed), build ✓   ← or "not run: <why>"
Criteria passed:  N/N
Issues fixed:     <list>
Backlog items:    <list added to knowledge/retros/>
After merge:      <infra/data/deployed changes: what to check where it runs — sync, health, use it, the logs>
Platform:         <infrastructure: every file follows the platform document ✓ — or the departures>
Blockers:         none | [BLOCKED] … | [ROADBLOCK] …   (what, why, who clears it, checked / not checked)
```

> "Validate passed. Recommended next: `/code-review` — a separate reviewer reads your changes and often finds what the checks above don't. Then review the changes yourself (`git diff`), `/commit` and `/create-pr`."

Always end with that recommendation, but don't start `/code-review` yourself — the user decides.

**Never commit, push or open a pull request.** When done, stop: the user reviews the changes (`git diff`) and runs `/commit` and then `/create-pr` — each shows what it will do and waits for their yes.
