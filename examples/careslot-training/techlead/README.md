# CareSlot — tech lead training start

CareSlot is made up: an example clinic appointment system for the nexus v4 trainings. Nothing in it is real.

This is the project as the tech lead receives it: the approved requirements, architecture, platform document and
designs. There is no code and no task yet — the Day 0 scaffold and the task plan are your step.

| Path | What |
|---|---|
| `docs/requirements/` | BRD v1.0 and PRD v1.0; the client's notes and the old program's sample export in `sources/` |
| `docs/arch-docs/careslot/` | the architecture (stack on its Choice lines) and one ADR file per epic: E001 Booking, E002 Schedule, E003 Notifications, E004 Platform |
| `docs/arch-docs/ARCH-CARESLOT-PLATFORM-v1.0.md` | the platform document: CI system, registry, deployment, secrets (`load_platform`) |
| `docs/designs/careslot/` | four screens DES-001 … DES-004 as HTML frames, `tokens.css`, `design.json`, and a React export (a behaviour reference only) |
| `docs/designs/design-system/` | the design system the screens use |

Next: `nexus4 init . --role developer`, then `/scaffold` (Day 0: a working app on mock data with a mock sign-in) and
`/dev-tasks-planner careslot` (one task file per epic in `docs/dev-tasks/careslot/`).
The steps: https://v4-preview.nexus-coderstudio.pages.dev/techlead-guide
