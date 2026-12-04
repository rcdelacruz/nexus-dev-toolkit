# CareSlot — designer training start

CareSlot is made up: an example clinic appointment system for the nexus v4 trainings. Nothing in it is real.

This is the project as the designer receives it: the client's material, the approved requirements and the approved
architecture. There are no screens, code or tasks yet — the screens are your step.

| Path | What |
|---|---|
| `docs/requirements/sources/` | the client's notes and the old booking program's sample export (`old-system/`) |
| `docs/requirements/BRD.md`, `PRD.md` | business requirements v1.0 and product requirements v1.0 (US-001 … US-010) |
| `docs/arch-docs/careslot/` | the architecture and one ADR file per epic: E001 Booking, E002 Schedule, E003 Notifications, E004 Platform — the screens follow these epics |
| `docs/arch-docs/ARCH-CARESLOT-PLATFORM-v1.0.md` | the platform document (hosting, CI, deployment) — nothing for the screens |
| `docs/designs/design-system/` | your design system: tokens, components and rules |

Next: `nexus4 init . --role designer`, then `/design careslot --system docs/designs/design-system`. It writes the
frames, `tokens.css` and `design.json` in `docs/designs/careslot/`.
The steps: https://v4-preview.nexus-coderstudio.pages.dev/designer-guide#training
