# CareSlot — client pack (made up)

What the client hands your team on day one. CareSlot runs three outpatient clinics and wants online booking.
Everyone and everything in it is invented.

| File | Who uses it first | With |
|---|---|---|
| `kickoff-notes.md` | Product owner / BA | `/brd` |
| `no-show-report.md` | Product owner / BA | `/brd` |
| `front-desk-interview.md` | Product owner / BA | `/brd`, `/prd` |
| `team-constraints.md` | Architect (DevOps and data engineers review it) | `/architect` |
| `old-system/` | Data engineer (the product owner reads the notes) | `/evaluate` — the old booking program's export and IT's notes on it |
| `design-system/` | Designer | `/design careslot --system …`, or your own tool (Claude Design, Figma Make) |

Unzip `careslot-client-pack.zip` in the root of the project repository: the notes land in `docs/requirements/sources/`,
the design system in `docs/designs/design-system/`. Commit them — the client's material lives with the requirements it produced.

**Facilitator:** `later/cr-001-client-email.md` is the client's change request. It is not in the zip — send it to
the product owner after the developers have started building (the training's step "Send the client's change request").

Training guide: https://v4-preview.nexus-coderstudio.pages.dev/training
