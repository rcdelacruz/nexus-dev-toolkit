# CareSlot — the team repository after Day 0

CareSlot is made up: an example clinic appointment system for the nexus v4 trainings. Nothing in it is real.

This is the repository as developers, DevOps and data people receive it. The requirements, architecture, platform
document, designs and dev tasks are approved, change request CR-001 is applied, and the tech lead's Day 0 scaffold is
built: a working app on mock data (`careslot/mock_data.py`) with a mock sign-in (`accounts/mock_auth.py`: any
password, the email picks the role). No task is built yet — every task is To Do except NOTIF-001 (done at Day 0).

| Path | What |
|---|---|
| `AGENTS.md` | the stack, the rules, the checks `/validate` runs (`## Commands`) and how to run the app |
| `docs/requirements/` | BRD v1.0 and PRD v1.1 (includes CR-001); the client's notes and the old program's sample export in `sources/` |
| `docs/arch-docs/careslot/` | the architecture and one ADR file per epic: E001 Booking, E002 Schedule, E003 Notifications, E004 Platform |
| `docs/arch-docs/ARCH-CARESLOT-PLATFORM-v1.0.md` | the platform document: CI, registry, Argo CD, secrets, environments (`load_platform`) |
| `docs/designs/careslot/` | the four screens DES-001 … DES-004 (HTML frames, tokens, `design.json`) |
| `docs/dev-tasks/careslot/` | one task file per epic: 18 tasks, each with its `ROLE` and `TRACE_IDS` |
| `docs/change-requests/CR-001.json` | the change request already applied: the SMS reminder 2 hours before, a reason to cancel |
| `careslot/`, the five apps, `templates/`, `static/src/` | the Day 0 app |
| `scheduling/fixtures/demo_clinic.json` | made-up doctors and working hours for local runs |
| `analysis/no_shows.py` | the data analyst's checks of the monthly no-show figures |
| `Dockerfile`, `docker-compose.yml`, `.github/workflows/ci.yml` | the image, the local stack, CI (every check, then `docker build`) |
| `WALKTHROUGH.md` | how each document here was made, role by role |

## Run it

```bash
uv sync                                          # Python packages from uv.lock
npm ci && npm run build:css                      # the theme → static/css/app.css (build output, not in git)
export DJANGO_DEBUG=true                         # runserver serves static/ (the CSS) only with DEBUG
export DJANGO_DB=sqlite                          # no PostgreSQL needed
uv run python manage.py migrate
uv run python manage.py loaddata demo_clinic     # the made-up doctors and their working hours
uv run python manage.py runserver                # http://127.0.0.1:8000
```

Sign in as `patient@careslot.test`, `desk@careslot.test` or `dr.reyes@careslot.test`, any password. Until a task
replaces its part, a screen shows the mock data; the free-slot tasks (BOOK-001, BOOK-002) read the demo doctors and
working hours from the database.

## Checks

`AGENTS.md` → `## Commands`: the lines `/validate` and CI run. Without PostgreSQL, `export DJANGO_DB=sqlite` first.
