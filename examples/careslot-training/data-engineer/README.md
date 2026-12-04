# CareSlot — data engineer training start (booking built)

CareSlot is made up: an example clinic appointment system for the nexus v4 trainings. Nothing in it is real.

The team repository later in the project: the Day 0 app and every approved document (see `AGENTS.md` and `docs/`),
plus BOOK-001 (free slots), BOOK-003 (booking with the 2-appointment limit) and BOOK-004 (the database's
one-booking-per-slot rule) built and marked Done — PLAT-004, the import from the clinics' old program, needs them.
Their retros are in `knowledge/retros/`. The old program's sample export (made up) is in
`docs/requirements/sources/old-system/`.

| Path | What |
|---|---|
| `AGENTS.md` | the stack, the rules, the checks `/validate` runs (`## Commands`) and how to run the app |
| `docs/dev-tasks/careslot/` | one task file per epic; PLAT-004 and PLAT-003 (`platform-tasks.csv`) and SCHED-004 are the data tasks |
| `docs/arch-docs/careslot/ARCH-CARESLOT-v1.0.md` | §4 Data migration and Backups, §5 Data Model, §7 Deployment |
| `docs/arch-docs/ARCH-CARESLOT-PLATFORM-v1.0.md` | the platform document: staging database (CloudNativePG), backups, environments |
| `booking/services.py`, `scheduling/services.py`, `booking/migrations/0002_…`, `0003_…` | the booking rules built so far |
| `scheduling/fixtures/demo_clinic.json` | made-up doctors and working hours for local runs |

## Run it on PostgreSQL 16

```bash
cp .env.example .env                             # docker compose reads it
docker compose up -d --wait db                   # PostgreSQL 16 on localhost:5432; returns once it accepts connections
uv sync
uv run python manage.py migrate
uv run python manage.py loaddata demo_clinic     # the made-up doctors and their working hours
uv run pytest -q
```

In a browser: `npm ci && npm run build:css`, `export DJANGO_DEBUG=true`, `uv run python manage.py runserver`, then
sign in as `patient@careslot.test` (any password). Stop the database with `docker compose down` (`-v` also deletes
its data).
