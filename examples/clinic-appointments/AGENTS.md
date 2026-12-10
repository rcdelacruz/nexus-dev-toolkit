# AGENTS.md — CareSlot

Clinic appointment booking (example project for nexus v4 — made up).

## Stack (from the architecture's Choice lines)
Stack: Django, Python, htmx, Tailwind CSS, PostgreSQL, Celery, Redis, Docker, AWS, Kubernetes, Argo CD

## Where things are
- `docs/` — requirements (BRD/PRD), architecture + ADRs, designs (`design.json`), dev tasks, change requests
- `docs/arch-docs/ARCH-CARESLOT-PLATFORM-v1.0.md` — the platform document: where CareSlot is built, deployed and run
  (CI, registry, Argo CD, secrets, environments); `load_platform` reads it
- `careslot/` settings, Celery app · apps: `accounts`, `scheduling`, `booking`, `frontdesk`, `notifications`
  (one per component in architecture §3)
- `templates/` — one template per screen, named after its DES id in the first line
- `static/src/app.css` — the theme; colours come only from the design tokens. `static/css/app.css` is built from it
  (`npm run build:css`) and is not in git
- `scheduling/fixtures/demo_clinic.json` — made-up doctors and working hours for local runs (never loaded by a migration)

## Commands
/validate runs every line. Without a PostgreSQL server (a laptop), run `export DJANGO_DB=sqlite` first; CI uses PostgreSQL 16.
- Lint: `uv run ruff check .`
- Format check: `uv run ruff format --check .`
- Django checks: `uv run python manage.py check`
- Migrations match the models: `uv run python manage.py makemigrations --check --dry-run`
- Tests: `uv run pytest`

CI (`.github/workflows/ci.yml`) runs every line above on PostgreSQL 16, then `docker build`.

## Run it locally
Not checks — the steps to see the app in a browser:
```bash
uv sync                                          # Python packages from uv.lock
npm ci && npm run build:css                      # the theme → static/css/app.css
export DJANGO_DEBUG=true                         # runserver serves static/ (the CSS) only with DEBUG
export DJANGO_DB=sqlite                          # no PostgreSQL; or: cp .env.example .env && docker compose up -d --wait db
uv run python manage.py migrate
uv run python manage.py loaddata demo_clinic     # the made-up doctors and their working hours
uv run python manage.py runserver                # http://127.0.0.1:8000 — sign in as patient@careslot.test, any password
```
The whole stack in containers: `cp .env.example .env && docker compose up --build`.

## Rules
- Build every screen from its HTML frame in `docs/designs/careslot/` and the tokens. The React export there
  is a reference only (ADR-CARESLOT-E001-001).
- No hard-coded colours in templates — use the theme classes (`bg-primary`, `text-muted-foreground`, …).
- Double bookings are prevented by the database, not by a check in Python (ADR-CARESLOT-E001-002).
- Secrets only from the environment (`.env`, see `.env.example`); never committed.
- Every change passes every line of `## Commands`.
- One task at a time, from `docs/dev-tasks/careslot/`, through /evaluate → /plan → /apply → /validate.
