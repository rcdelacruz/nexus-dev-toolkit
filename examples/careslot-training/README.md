# CareSlot trainings — start states

What `scripts/build_example.py` lays over the CareSlot example (`../clinic-appointments/`) to make each role's start
zip in `public/`. Only git-tracked files ship; `python3 scripts/build_example.py --check` fails on an untracked file here.

| Folder | Zip | What it adds |
|---|---|---|
| `architect/` | `careslot-architect-start.zip` | the README; the zip holds the client pack and the requirements as they were before CR-001 |
| `designer/` | `careslot-designer-start.zip` | the README; + the architecture and platform document, before CR-001 |
| `techlead/` | `careslot-techlead-start.zip` | the README; + the designs, before CR-001 |
| `developer/` | `careslot-developer-start.zip` | the README; the zip is the whole example (Day 0 built, tasks planned, CR-001 applied) — also the DevOps and data analyst start |
| `data-engineer/` | `careslot-data-engineer-start.zip` | the README and BOOK-001, BOOK-003 and BOOK-004 built (marked Done) |

The data engineer's code was written with nexus's four steps on 1 December 2026 and checked on PostgreSQL 16: 37 tests
pass, the two concurrent-booking tests on every run, and migration 0003 reverses and re-applies.
