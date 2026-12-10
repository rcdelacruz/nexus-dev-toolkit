# /architect

**ARCHITECT** — write or update an app's architecture document and ADRs in `docs/arch-docs/<app>/`, following the team's architecture guide and covering every requirement. **This is where the product is split into epics** — one ADR file per epic, each citing the stories and requirements it delivers; designs, dev tasks (one CSV per epic) and change requests all follow those epics. For architects and solution designers. Runs EVALUATE → PLAN → stop for approval → APPLY → VALIDATE.

## Usage

`/architect <app>` — `<app>` is the folder for one application of the product (`careslot`, or `core` / `inventory` / `security` when a product has several). Reads the product's `docs/requirements/BRD.md` and `PRD.md`.

## Rules for the whole command

- Follow `docs/arch-docs/ARCHITECTURE-GUIDE.md`: its section names, ADR template, team patterns, rules and severities. If it doesn't exist, nexus's defaults apply (same 9-section template and rules); say so once.
- Every decision goes on a `- **Choice**: …` line (or a Choice column) inside the stack section. A dropped option is written as `- **Prior choice (superseded)**: …`, never as a Choice — nexus reads Choice lines as the project's stack.
- Every section cites the requirement IDs it covers. Never invent requirements; gaps are questions.
- **The platform document** — `docs/arch-docs/ARCH-<PROJECT>-PLATFORM-v<N>.md`, one per product, written with the first
  app and updated after: where and how the product is built, deployed and run, in the guide's sections and areas
  (Hosting, Region and Data Residency, Source Control and CI, Container Registry, Deployment Method, Infrastructure as
  Code, Secrets, Database and Backups, Networking and TLS, Observability, Access and Approvals), plus the Environments
  table and the Pipeline. DevOps builds exactly what it says and never re-decides it, so leave nothing to guess. What
  the client prescribes (their cloud, CI, security standard, a contract) is `Type: Prescribed` with the `Source` — the
  client's document that says it (kept in `docs/requirements/sources/`, where `/brd` and `/requirements` copy the
  client's files) or the client's standard by name; never call a choice prescribed without one. Your own choices are `Type: Decision` with an ADR or a Rationale. What you can't decide yet is
  `Choice: Open — OQ-P<n>`, with the question in Open Questions: its owner and the areas and tasks it blocks. The app
  doc's Deployment Topology cites the platform document instead of repeating it.
- **Epics:** each epic is one ADR file `ADR-<PROJECT>-E<NNN>-<Epic-Name>-v<N>.md` starting with an `Epic: E<NNN> — <name>` line and a `Covers:` line listing its user stories and functional requirements. Every user story and functional requirement belongs to exactly one epic (shared rules such as NFRs may be cited by several). Epic IDs are never renumbered.
- Write only under `docs/arch-docs/`. Never touch code, `docs/requirements/` or `docs/designs/`.
- **Never commit, push or open a pull request.** Write the files, check them, then stop: the user reviews the changes (`git diff`) and runs `/commit` (it makes a branch when they're on `main`) and then `/create-pr`.
- **Start from the team's latest docs.** First `git fetch -q origin` (skip it when `git remote` prints nothing). If `git rev-list --count HEAD..origin/main` is above 0, say how many commits behind they are and that they should pull `main` first (`git switch main && git pull`) — then wait for them.

## EVALUATE

1. Read the guide. Read `docs/requirements/` (BRD, PRD, any imported requirements) and list every requirement ID with its kind.
2. Run `ingest_architecture_doc` with `module=<app>`, `save_summary=false`: current sections found/missing, the stack and `stack_source`, ADR IDs, the current `epics`, skipped (misplaced) files.
   Run `load_platform`: the platform document's areas and their state, open questions, problems — or `not_found`
   (none yet: you write it). `ambiguous` (two platform documents, its `files` lists them) → keep one; name the other in
   the plan for removal — never write a third.
   Read what the client prescribes for hosting, CI, security and operations: the files in `docs/requirements/sources/`
   and any the user names. No such folder and none named → ask for the client's constraints; never assume there are none.
3. If designs already exist in `docs/designs/<app>/` (with or without `design.json`), note their screens and the export's framework — the design must be buildable on the chosen stack (the stack decides; the export's framework doesn't).

```
ARCHITECT — EVALUATE
────────────────────
App:                <app>
Guide:              <project guide | nexus defaults>
Requirements:       <count by kind>
Current doc:        <file, sections missing>  |  none yet
Stack:              <from Choice lines> | "mentions only — no recorded decisions"
ADRs / epics:       <count> / <E001 name, E002 name …>
Uncovered IDs:      <requirement IDs no section or ADR covers>
Platform doc:       <file, areas decided / partly / open>  |  none yet
Client prescribes:  <each prescription → its source>
Pattern conflicts:  <team patterns the current design breaks>
Blockers:           none
                    | [BLOCKED]   <what> — <why the document can't be written> — clears it: <who> — <checked: … | not checked>
                    | [ROADBLOCK] <what> — <what it stops later (DevOps, a task)> — clears it: <who> — ask now
```

**Blockers** — every output of this command ends with them, `none` when there are none. A blocker is what only someone
else can clear: a decision only the client or product owner can make (an unanswered client constraint, a requirement
that contradicts another), a missing source the document must cite. A gap you can fill yourself is an issue, not a
blocker. `[BLOCKED]` — this step can't go on until it's cleared. `[ROADBLOCK]` — the document can be written, but a later
step will stop on it (each platform `OQ-P<n>` is one: DevOps is stopped by it). Each names what, why, who clears it and
`checked` (what you read) or `not checked`.

## PLAN

Show, then **stop**:

```
ARCHITECT — PLAN
────────────────
Write:        docs/arch-docs/<app>/ARCH-<PROJECT>-v<N>.md  (new | new version | edit)
Sections:     <each required section → what goes in it, with the IDs it covers>
Choices:      <each decision: area — choice — rationale (IDs) — ADR id>
Epics:        <E001 — name — Covers: US-…, FR-…>   (one ADR file per epic)
New ADRs:     <ADR-…-E001-NNN: decision> (in its epic's file, guide's template)
Coverage:     <every requirement ID → section or ADR; every story / FR → its epic>   — nothing left uncovered
Per client:   <web / mobile / API → stack>
Platform:     docs/arch-docs/ARCH-<PROJECT>-PLATFORM-v<N>.md (new | new version | edit) — each area → choice →
              Prescribed (source) / Decision (ADR or rationale) / Open (OQ-P<n>: owner, blocks); environments; pipeline
Questions:    <anything only the user can decide>
Blockers:     none | <[BLOCKED] / [ROADBLOCK] lines, as in EVALUATE>
```

> Plan ready. Reply **go** to write these files, or give feedback.

Do not write anything before the user approves. A correction, a narrower scope or a question is not approval: change the plan, show it again and wait for a
clear go — measured on /design: "only the Booking epic's screens this time" was taken as the go-ahead and frames were written.

## APPLY

1. Stay on the current branch — don't create one (`/commit` does, when the user commits).
2. Write the document with exactly the guide's section names; diagrams in Mermaid.
3. Write or update the platform document in the guide's platform sections, one `### <area>` per area.
4. Write one ADR file per epic: the `Epic:` and `Covers:` lines first, then the guide's template, one `## ADR-…-E<NNN>-NNN` heading per decision; cite each ADR on its Choice line. An epic with no decision of its own still gets its file (Covers line, and a short note on which ADRs it follows).
5. On a substantial revision, write a new version file and keep the old one until the change request is closed.

## VALIDATE

1. Run `ingest_architecture_doc` again (`module=<app>`, `save_summary=false`): `status` must be `ok` — every entry in
   `documents[]` that has a `required_sections_missing` list (the architecture documents; ADR files have none) has it
   empty — `stack_source` must be `choices`, and `epics` lists every epic.
2. Run `load_platform`: `status` `ok` (`sections_missing` and `areas_missing` empty), and every entry in `problems` fixed
   — each names the guide rule it breaks (P1–P5: sections, areas, Type and Source, Environments, Open Questions). P6
   is about the app documents, which `load_platform` doesn't read: check it by hand in step 3. Its `blockers` are what DevOps will be stopped by — each must be an Open Question with an owner and the areas
   or tasks it blocks, never a silent gap.
3. Check every guide rule and report BLOCKER / FIX NOW / BACKLOG — at least: every functional requirement covered (list any ID not cited), every required section present, decisions on Choice lines, an ADR per major decision, pattern breaks justified by an ADR, each client's stack stated and consistent with the design, every NFR ID in NFR Fulfillment, every user story and functional requirement in exactly one epic (A9), and the platform rules P1–P6 (P1–P5 from `load_platform` → `problems`; P6 by hand: each app's Deployment Topology
   cites the platform document and doesn't contradict it).
   Versions on Choice lines must work together, not only exist: when one package uses another through an extra or a
   plugin (Celery's Redis transport is `celery[redis]`, which pulls kombu's own redis range), name the extra and check
   the pair against the newer package's declared requirements — `resolve_package_versions` resolves each package on its
   own. Measured: Choice lines pinning Celery 5.7.0 with redis-py 5.3.1 passed this check, but kombu 5.7.0 needs
   redis>=6.4.0, and that same pair crash-looped CareSlot's worker on staging. An incompatible pair is a BLOCKER.
4. Fix every BLOCKER and FIX NOW, then:
   - Stop — don't commit. Suggested commit message: `docs(<app>): architecture …`.
   - For the pull request (`/create-pr`): title `Architecture: <app>`, listing the Choices, the epics and new ADRs.

```
ARCHITECT — VALIDATE COMPLETE
─────────────────────────────
Sections:      <9/9 or the guide's count>
Stack:         <Choice lines>
Coverage:      <n/n requirement IDs>
Epics:         <E001 … E0nn, each with its story count>
ADRs:          <new / total>
Platform:      <areas decided / partly / open — each open one with its OQ-P and owner>
Checks:        <rule → PASS / FIXED / BACKLOG>
Blockers:      none | <[BLOCKED] / [ROADBLOCK] lines — every open OQ-P with its owner is a [ROADBLOCK]>
Next:           review the changes (`git status` lists the new files — open them; `git diff` shows edits to existing ones), then `/commit` and `/create-pr`
```

Next: designs — `/design <app> --system <design system>`, or a Claude Design / Figma Make export copied into `docs/designs/<app>/` (no command needed). Then the tech lead runs `/scaffold` (Day 0, once) and `/dev-tasks-planner <app>` against that code — one task CSV per epic.
