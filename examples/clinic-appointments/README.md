# CareSlot — a complete nexus v4 example

A clinic appointment system, taken through every v4 step: business requirements → product
requirements → architecture → designs → dev tasks → a change request. **CareSlot and everything in
it is made up**; it exists to show what each step produces and how the pieces trace to each other.

Read it in order with [WALKTHROUGH.md](WALKTHROUGH.md), or jump to a file:

| Step | Who | Command | Files |
|---|---|---|---|
| 1. Business requirements | Product owner / BA | `/brd` | [docs/requirements/BRD.md](docs/requirements/BRD.md) — BR-001 … BR-007 |
| 2. Product requirements | Product owner / BA | `/prd` | [docs/requirements/PRD.md](docs/requirements/PRD.md) — US-001 … US-010, FR-, NFR-, AC- |
| 3. Architecture and epics | Architect | `/architect careslot` | [docs/arch-docs/careslot/](docs/arch-docs/careslot/) — 9-section doc + one ADR file per epic (E001 Booking, E002 Schedule, E003 Notifications, E004 Platform); the platform document [docs/arch-docs/ARCH-CARESLOT-PLATFORM-v1.0.md](docs/arch-docs/ARCH-CARESLOT-PLATFORM-v1.0.md) — CI, registry, deployment, secrets, environments (read with `load_platform`) |
| 4. Design (optional command) | Designer | `/design careslot --system docs/designs/design-system`, or copy a Claude Design / Figma Make export | [docs/designs/careslot/](docs/designs/careslot/) — 4 frames, tokens, a React export, `design.json`; the design system in [docs/designs/design-system/](docs/designs/design-system/) |
| 5. Project scaffold (Day 0) | Tech lead | `/scaffold` | the codebase skeleton at the repo root — `careslot/`, the five apps, templates per screen, theme, demo data, Docker, CI, `AGENTS.md` |
| 6. Dev tasks | Tech lead | `/dev-tasks-planner careslot` | [docs/dev-tasks/careslot/](docs/dev-tasks/careslot/) — one task file per epic, with `TRACE_IDS` |
| 7. Build each task | Developers, DevOps and data engineers | `/evaluate`, `/plan`, `/apply`, `/validate` | the code — and, for E004, `deploy/` |
| 8. Change request | Product owner, then everyone | `/change-request CR-001 "…"` | [docs/change-requests/CR-001.json](docs/change-requests/CR-001.json) |

## What this example shows

- **Requirements are product-wide; epics come from the architecture.** One BRD and one PRD; the architect
  splits the product into four epics, and designs and dev tasks follow them. E004 Platform is the DevOps and data
  engineers' epic: staging on Kubernetes, alerts, backups with a monthly restore drill, and moving the patients and
  bookings from the clinics' old booking program.

- **One chain of IDs from business to code.** `BR-004` (remind every patient) → `US-006` → `FR-NOTIF-001`
  → architecture §4 Background jobs (Celery) → screen `DES-003` → task `NOTIF-002`.
- **The stack decides, not the design tool.** The designer exported React components, but the
  architecture chose Django + htmx (ADR-CARESLOT-E001-001), so screens are built from the
  HTML frames and tokens; the React export is only a behaviour reference.
- **A change request touches only what it should.** CR-001 changed `FR-NOTIF-001`, `FR-REPORT-001`, `US-005` and
  `US-009` and added `FR-BOOK-004`, `AC-016` and `AC-017`; of the tasks, four were re-planned (`BOOK-005`, `NOTIF-002`,
  and the data engineer's `SCHED-004`, `SCHED-005`), one was added (`BOOK-006`), and the other thirteen weren't touched.
- **nexus's own checks pass** on every file here — the repository's tests run them on each change.

## Try it

To **build** CareSlot yourselves as a team — product owner, architect, designer, tech lead, developers, DevOps and
data engineers, each
with their own role — follow the team training (https://v4-preview.nexus-coderstudio.pages.dev/training) with the client pack in
[`../careslot-client-pack/`](../careslot-client-pack/). This folder is what a finished run looks like.

To explore this finished copy instead:

```bash
alias nexus4="uvx --refresh --from 'git+https://github.com/rcdelacruz/nexus-dev-toolkit@v4-preview' nexus"   # the nexus 4 preview; your nexus 3 stays as it is
cp -r examples/clinic-appointments ~/careslot && cd ~/careslot && git init -q && git add -A && git commit -qm "start"
nexus4 init . --role product                       # or architect / designer / developer (also DevOps and data engineers)
export TYPESAFE_API_KEY=<your key>                 # optional: TypeSafe judgments; without it, nexus's built-in rules
```

Then open Claude Code in `~/careslot` and follow the exercise at the end of the walkthrough.

To run the app (Day 0: every screen on mock data, a mock sign-in): the commands are in
[AGENTS.md](AGENTS.md) → "Run it locally" — `uv sync`, `npm ci && npm run build:css` (the CSS is build output, not in
git), `export DJANGO_DEBUG=true DJANGO_DB=sqlite`, `migrate`, `loaddata demo_clinic`, `runserver`.

## Generated vs written by hand

Written by hand (as a product owner, architect, designer and tech lead would): the BRD, PRD, architecture doc and
ADRs, design frames, tokens and export, the Day 0 scaffold, and the task rows. The scaffold's migrations and
lock files come from Django, uv and npm. Generated by nexus's own tools — never edit
them by hand; run `python3 scripts/build_example.py` from the nexus repository:
`design.json`, the `TRACE_IDS` column, `CR-001.json`, and the guides/templates in `docs/`.
