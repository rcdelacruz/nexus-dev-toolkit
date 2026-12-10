# /change-request

**CHANGE REQUEST** — apply a client change to the requirements, architecture and designs first, record exactly which IDs changed, and hand developers the precise list of dev tasks to re-plan. For whoever owns the change (product, architect or designer). Runs EVALUATE → PLAN → stop for approval → APPLY → VALIDATE.

## Usage

`/change-request <CR-id> "<one-line title>"` — e.g. `/change-request CR-004 "Sessions expire after 10 minutes; add sign-out"`.
A later part of a change request that is already recorded: `/change-request <CR-id>` — no title; the record keeps its own.

## Rules for the whole command

- Change requests flow upstream → downstream: requirements, then architecture, then designs, then dev tasks. This command edits only `docs/requirements/`, `docs/arch-docs/`, `docs/designs/` and `docs/change-requests/` — never code, never task files (that's `/dev-tasks-planner`'s job, using this command's record).
- A changed requirement keeps its ID. New requirements get new IDs. Removed ones are deleted from the docs, not renumbered.
- Follow each folder's guide (requirements / architecture / design) for whatever you edit.
- **Never commit, push or open a pull request.** Write the files, check them, then stop: the user reviews the changes (`git diff`) and runs `/commit` (it makes a branch when they're on `main`) and then `/create-pr`.
- **The platform document is part of the architecture.** A change to where or how the product is built, deployed or run (`docs/arch-docs/ARCH-<PROJECT>-PLATFORM-v<N>.md`: a Choice, an environment, the pipeline, an answered `OQ-P<n>`) is a change request like any other. Platform areas have no IDs: the record lists the areas that changed (`platform_areas`), and the DevOps rows built on them are re-planned.
- **Blockers** — every output of this command ends with them, `none` when there are none. A blocker is what only someone
  else can clear: a decision only the client or product owner can make (what the change really asks for, a change that
  contradicts another requirement), a missing source the change must cite. A gap you can fill yourself is an issue, not a
  blocker. `[BLOCKED]` — this step can't go on until it's cleared. `[ROADBLOCK]` — the docs can be changed, but a later
  step (the designer's screens, a re-planned task, DevOps) will stop on it. Each names what, why, who clears it and
  `checked` (what you read) or `not checked`.
- **Start from the team's latest docs.** First `git fetch -q origin` (skip it when `git remote` prints nothing). If `git rev-list --count HEAD..origin/main` is above 0, say how many commits behind they are and that they should pull `main` first (`git switch main && git pull`) — then wait for them.

## EVALUATE

1. Read the request. Find every requirement it touches (by ID) in `docs/requirements/`, every architecture section/ADR citing those IDs, the platform document's areas it touches (`load_platform` → `areas`), and every design screen whose `trace_ids` include them (`docs/designs/*/design.json`, or the frames that cite them when designs were copied in without `/design`). Note the epic each touched story belongs to (`ingest_architecture_doc` → `epics`) — a new story needs an epic.
2. Check the branch: `git status` — start from a clean `docs/` (commit or stash unrelated edits first).

```
CHANGE REQUEST — EVALUATE
─────────────────────────
CR:            <CR-id> — <title>
Requirements:  <IDs to change / add / remove>
Architecture:  <sections / ADRs that cite them>
Platform:      <platform areas it touches (Hosting, Source Control and CI, Environments …)> | none
Designs:       <screens (DES-ids) that cover them>
Blockers:      none | [BLOCKED] / [ROADBLOCK] <what> — <why> — clears it: <who> — <checked | not checked>
```

## PLAN

Show, then **stop**:

```
CHANGE REQUEST — PLAN
─────────────────────
Requirements:  <ID: old → new wording>; <new IDs>; <removed IDs>
Architecture:  <section/ADR edits; new ADR if a decision changes>
Platform:      <area: old choice → new choice; environments / pipeline edits> | none
Designs:       <screens the designer must update (re-export or /design after)>
Record:        docs/change-requests/<CR-id>.json
Blockers:      none | <[BLOCKED] / [ROADBLOCK] lines, as in EVALUATE>
```

> Plan ready. Reply **go** to edit the docs, or give feedback.

## APPLY

1. Stay on the current branch — don't create one (`/commit` does, when the user commits).
2. Edit the requirement files, then the architecture doc/ADRs (new version file for substantial changes). For design changes, list them for the designer — they update the screens (in Claude Design / Figma Make, or with `/design`) and commit the new files.
3. Run `record_change_request` with `cr_id`, `title`, `reason`, `base` = `main` (it reads your uncommitted edits too), **write=false**: it reads the git diff of `docs/` and returns the changed / added / removed IDs, the platform areas that changed, and the dev-task rows that trace to them (each with the `ids` that pulled it in). Show it. In the record:
   - `changed_ids` also holds a screen, ADR or epic that changed **on its own** (it serves none of the requirements this change touches) — its rows are re-planned too;
   - `related_ids` are the screens, ADRs and epics edited **for** a requirement the change touches — listed, and re-planned through that requirement; when that requirement is new and no task traces it yet, the rows that build the screen are re-planned instead;
   - `platform_areas` are the platform document's areas that changed — the DevOps rows that name them (or, when none does, every DevOps row) are re-planned;
   - `untraced_changes` are edited lines that cite no ID (an ARCH doc's prose, a Choice line): nothing traces them to a task. Put the ID they affect on the line, or name the tasks yourself. As the `status`, it means nothing else changed and no record is written.
4. If it matches the plan, run it again with **write=true** to write `docs/change-requests/<CR-id>.json`.

## VALIDATE

1. The record's IDs and platform areas match the plan — nothing missing, nothing extra (the plan's screens are in `changed_ids` or `related_ids`). `no_changes` means the edits didn't touch any ID or platform area: stop and check. `untraced_changes`: see APPLY step 3.
2. The edited docs still pass their guides (`ingest_architecture_doc` for architecture; `load_platform` → `problems` for the platform document; requirement IDs unique; designs re-checked when re-imported).
3. Stop — don't commit. Suggested commit message: `docs: <CR-id> <title>`; for the pull request (`/create-pr`), the record and the affected task list.

```
CHANGE REQUEST — VALIDATE COMPLETE
──────────────────────────────────
Changed:   <IDs>    Added: <IDs>    Removed: <IDs>    Related: <screens / ADRs / epics>
Platform:  <areas> | none
Affected dev tasks: <file — task ids>   (only these get re-planned)
Blockers:  none | <[BLOCKED] / [ROADBLOCK] lines>
Next:      review the changes (`git status` lists the new files — open them; `git diff` shows edits to existing ones), then `/commit` and `/create-pr`
```

**A later part of the same change request** — typically the designer's screens, in their own branch after the requirements were merged: the designer runs `/change-request <CR-id>` again, with no title. Run `record_change_request` with `cr_id`, `base` = `main` and no `title` (the record keeps its own): it sees the record exists and adds the new IDs to it as an `updates` entry (`new_ids`, `new_related_ids`, `new_platform_areas`, `newly_affected_tasks`) instead of writing a second record. Show what this part adds; `no_new_changes` means the record already holds every ID changed since `main`.

Next, for the tech lead, once the change request's pull request is merged and they've pulled `main`: `/dev-tasks-planner cr <CR-id>` re-plans only the affected rows; developers then build them with `/evaluate`, `/plan`, `/apply`, `/validate`. (The Day 0 scaffold isn't re-run for a change request.)
