# Architecture Document — CareSlot

<!-- Example project for nexus v4. CareSlot and everything in it is made up. -->

## 1. Document Metadata

| Field | Value |
|---|---|
| Version | 1.0 (updated for CR-001 on 2026-11-30) |
| Status | Accepted |
| Owner | Solution architect, CareSlot |
| Sources | BRD.md v1.0, PRD.md v1.1 |
| Epics (one ADR file each) | E001 Booking — ADR-CARESLOT-E001-Booking-v1.0.md · E002 Schedule — ADR-CARESLOT-E002-Schedule-v1.0.md · E003 Notifications — ADR-CARESLOT-E003-Notifications-v1.0.md · E004 Platform — ADR-CARESLOT-E004-Platform-v1.0.md |

## 2. System Overview

One server-rendered web application for patients, receptionists and doctors, backed by a single
PostgreSQL database and a background worker for reminders. Patients use it on their phones
(US-002 – US-006); staff use it on desktops (US-007, US-008). Two developers maintain it, so the
design favours one deployable unit over services (BRD §9). The clinic manager sees last month's no-show figures
(US-009), signed in with a front-desk (receptionist) account. Staging runs first on the company's Kubernetes
platform, production on AWS later (§7). On launch eve a
one-time import moves the patients and future appointments from the old booking program (US-010, §7).

```mermaid
flowchart LR
  P[Patient · phone] --> W
  S[Receptionist / doctor · desktop] --> W
  W[Django + htmx web app] --> DB[(PostgreSQL)]
  W --> Q[(Redis · task queue)]
  Q --> C[Celery worker + beat] --> SMS[SMS provider]
  C --> DB
```

## 3. Component Breakdown

| Component | Responsibility | Covers |
|---|---|---|
| `accounts` | Sign-in, lockout, sessions, roles (patient / receptionist / doctor; the clinic manager signs in as a receptionist — PRD §2) | US-001, FR-AUTH-001, NFR-SEC-002 |
| `scheduling` | Doctors' weekly hours, free-slot calculation | US-002, FR-BOOK-001, NFR-001 |
| `booking` | Book, cancel (with reason), the 2-appointment limit, double-booking protection | US-003, US-004, US-005, FR-BOOK-002, FR-BOOK-003, FR-BOOK-004 |
| `frontdesk` | Daily schedule for receptionists (incl. marking no-shows), doctor's day view, the monthly no-show report | US-007, US-008, US-009, FR-SCHED-001, FR-SCHED-002, FR-REPORT-001 |
| `notifications` | Reminder scheduling and SMS sending; the log of every read of patient data (`access_log`) | US-006, FR-NOTIF-001, NFR-003, NFR-SEC-001 |
| `booking` → `import_old_system` | One-time management command: the old program's export → patients and appointments, a problem list, the per-day reconciliation | US-010, FR-MIGR-001, NFR-005 |
| `deploy/` | Staging manifests for Kubernetes, the database cluster and its backups, alerts | NFR-002, NFR-004 |

## 4. Technology Choices

### Web framework
- **Choice**: Django 5 (Python 3.12), server-rendered templates
- **Rationale**: one deployable unit for a two-developer team (BRD §9); built-in auth, admin and migrations cover FR-AUTH-001 and the staff tooling.
- **ADR**: ADR-CARESLOT-E001-001

### Interactivity
- **Choice**: htmx for partial page updates (slot picker, schedule grid)
- **Rationale**: the designs need live updates in a few places (US-002, US-007), not a single-page app.
- **Note**: the designer's export includes a React version of the screens; it is a behaviour reference only. Screens are built from the HTML frames and tokens.

### Styling
- **Choice**: Tailwind CSS, with the design tokens as CSS variables

### Database
- **Choice**: PostgreSQL 16
- **Rationale**: a unique constraint on (doctor, slot start) makes double bookings impossible (BR-003, FR-BOOK-003).
- **ADR**: ADR-CARESLOT-E001-002

### Background jobs
- **Choice**: Celery with Redis as the broker, Celery beat for scheduled reminders
- **Rationale**: reminders must go out within 5 minutes of their time (NFR-003) independent of web traffic.
- **ADR**: ADR-CARESLOT-E003-001
- **Prior choice (superseded)**: cron + a management command — dropped because it can't retry a failed SMS.

### Hosting
- **Choice**: Docker containers on AWS in the clinic's region (NFR-SEC-001, BR-006)
- **Note**: production on AWS comes after staging; it is planned when staging is live.

### Staging platform
- **Choice**: Kubernetes — the company's platform, deployed from git with Argo CD
- **Choice**: CloudNativePG for PostgreSQL on staging
- **Rationale**: the platform team already runs it; one git change is the only way to deploy (team constraints). Staging holds made-up test data only (NFR-SEC-001).
- **ADR**: ADR-CARESLOT-E004-001

### Data migration
- **Choice**: a Django management command that reads the old program's CSV export, re-runnable (keyed by the old numbers), with `--dry-run`, rehearsed on staging with the made-up sample export
- **Rationale**: BR-007 allows no lost or doubled booking, and the old program can be stopped for only 2 hours (NFR-005) — so the import must be proven before the evening it runs, and safe to run again if it stops halfway.
- **ADR**: ADR-CARESLOT-E004-003

### Backups
- **Choice**: continuous PostgreSQL backup (WAL archive + nightly base backup) to object storage, restored on a schedule to prove it works
- **Rationale**: NFR-004 asks for ≤ 24 h of lost bookings and a tested restore, not only backups that run.
- **ADR**: ADR-CARESLOT-E004-002

## 5. Data Model

| Table | Key columns | Notes |
|---|---|---|
| `doctor` | id, old_code, name, clinic | old_code: the old program's DOC_CODE (FR-MIGR-001) |
| `user` | id, role (patient / receptionist / doctor), email, last_name, first_name, phone (+63…), birth_date | FR-AUTH-001; a patient imported from the old program has no email and no usable password until they sign up (FR-MIGR-001) — matching the sign-up to them is PRD open question 3 |
| `old_system_patient` | pat_no, user_id | FR-MIGR-001: every old PAT_NO → one patient, so merged duplicates and re-runs find the same patient |
| `working_hours` | doctor_id, weekday, start, end | FR-BOOK-001 |
| `appointment` | id, old_system_id (the old APPT_NO, unique; empty for new bookings), doctor_id, patient_id, starts_at, visit_reason, status (booked / cancelled / no_show), cancel_reason | **unique (doctor_id, starts_at) where status = booked** — FR-BOOK-003; cancel_reason required when status = cancelled — FR-BOOK-004 |
| `no_show_month` | month, clinic, doctor_id, due, no_shows, cancellations by reason | FR-REPORT-001: written once on the 1st for the month before, so later edits don't change it (AC-015) |
| `reminder` | appointment_id, send_at, sent_at, attempts | FR-NOTIF-001, NFR-003 |
| `access_log` | user_id, patient_id, action, at | NFR-SEC-001 |

## 6. Integration and API Design

- Server-rendered pages; htmx endpoints return HTML fragments (`/slots?doctor=…&day=…`, `/schedule/<day>`).
- SMS provider over HTTPS with retries (3 attempts, exponential backoff); provider chosen per BRD §8 dependency.
- No public API in release 1.

## 7. Deployment Topology

Where and how CareSlot is built, deployed and run — hosting, CI, registry, deployment, secrets, environments and the pipeline — is decided in the platform document, `../ARCH-CARESLOT-PLATFORM-v1.0.md`; this section only adds what is specific to this app.

- `web` (Django + gunicorn) ×2, `worker` (Celery) ×1, `beat` ×1, managed PostgreSQL and Redis — all in the clinic's region.
- One pipeline: tests → image build → deploy; migrations run before the new web containers start.
- **Staging** (company Kubernetes, ADR-CARESLOT-E004-001): the same containers as Deployments (`web` ×2, `worker` ×1,
  `beat` ×1 with the Recreate strategy so two never run at once); migrations as an Argo CD PreSync Job; PostgreSQL as a
  CloudNativePG cluster (2 instances) with WAL archiving to object storage (ADR-CARESLOT-E004-002); Redis in the
  cluster; manifests in `deploy/k8s/`, synced by Argo CD from the main branch. Made-up test data only.
- **Launch eve** (ADR-CARESLOT-E004-003): stop the old program → final export → `import_old_system --dry-run` → import →
  reconciliation and problem list to the front desk → open online booking. The real export stays in the clinic's region;
  staging only ever sees the made-up sample.

## 8. NFR Fulfillment

| NFR | How it is met |
|---|---|
| NFR-001 | Free slots computed with one indexed query per doctor-day; fragments cached for 30 s. |
| NFR-002 | Two web containers behind a load balancer; health checks restart a failed container; an alert fires when availability drops below the 99.5 % monthly target (E004). |
| NFR-003 | Celery beat schedules reminders every minute; a failed send retries 3 times. |
| NFR-004 | WAL archive + nightly base backup (RPO well under 24 h); a monthly restore into a scratch cluster checks the row counts and is timed against the 4-hour RTO (ADR-CARESLOT-E004-002). |
| NFR-005 | The import is rehearsed on staging with a sample of the same size and timed; the launch-eve runbook stops if the dry run takes longer than 30 minutes (ADR-CARESLOT-E004-003). |
| NFR-SEC-001 | Single-region hosting; every read of patient data writes to `access_log`. |
| NFR-SEC-002 | Django session expiry set to 30 minutes of inactivity. |

## 9. Open Questions and Deferred Decisions

| # | Question | Owner |
|---|---|---|
| 1 | Holiday blocking for doctors (PRD open question 1) — model as `time_off` table if needed. | Solution architect |
| 2 | Production backups on AWS: managed PostgreSQL snapshots or the same WAL archive as staging — decide when production is planned. | Solution architect, DevOps |
