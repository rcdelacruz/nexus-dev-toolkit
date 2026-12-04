# CareSlot — architect training start

CareSlot is made up: an example clinic appointment system for the nexus v4 trainings. Nothing in it is real.

This is the project as the architect receives it: the client's material and the product owner's approved
requirements. There is no architecture, design, code or task yet — the architecture is your step.

| Path | What |
|---|---|
| `docs/requirements/sources/` | the client's notes (kickoff, no-show report, front-desk interview, team constraints) and the old booking program's sample export (`old-system/`) |
| `docs/requirements/BRD.md` | business requirements v1.0: BR-001 … BR-007, success metrics MET-001 … MET-004 |
| `docs/requirements/PRD.md` | product requirements v1.0: US-001 … US-010 with their acceptance criteria, FR-, NFR- |
| `docs/requirements/REQUIREMENTS-GUIDE.md`, `docs/requirements/templates/` | the guide and templates the requirements follow |
| `docs/designs/design-system/` | the designer's design system (tokens, components) |

Next: `nexus4 init . --role architect`, then `/architect careslot`. It writes the architecture and one ADR file per
epic in `docs/arch-docs/careslot/`, and the platform document (where CareSlot is built, deployed and run) in
`docs/arch-docs/`. The steps: https://v4-preview.nexus-coderstudio.pages.dev/architect-guide#training
