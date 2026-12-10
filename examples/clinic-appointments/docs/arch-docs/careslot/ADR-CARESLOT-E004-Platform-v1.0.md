<!-- Example project for nexus v4. CareSlot and everything in it is made up. -->

Epic: E004 — Platform
Covers: US-010, FR-MIGR-001, NFR-002, NFR-004, NFR-005

Staging on the company's Kubernetes platform, deployed from git; monitoring and alerts; database backups with a
restore that is tested every month (NFR-002, NFR-004, NFR-SEC-001); and moving the patients and future appointments
from the old booking program on launch eve (US-010, NFR-005). The DevOps and data engineers' epic — the work every other
epic runs on.

## ADR-CARESLOT-E004-001: Run staging on the company's Kubernetes platform, deployed from git with Argo CD
### Status
Accepted
### Type
Decision
### Context
The team constraints put staging on the company's Kubernetes platform first and production on AWS later. Nobody is on call at night, so a crashed process must restart by itself (NFR-002), and Celery beat must run as exactly one instance (ADR-CARESLOT-E003-001).
### Options Considered
1. docker compose on a staging VM. 2. Kubernetes Deployments in `deploy/k8s/`, synced by Argo CD from the main branch. 3. Wait and build staging directly on AWS.
### Decision
Option 2.
### Rationale
The platform team already runs Argo CD, monitoring and backups there; every change to staging is a reviewed pull request, and Kubernetes restarts failed pods. The same container image moves to AWS later.
### Consequences
`beat` runs with replicas 1 and the Recreate strategy; migrations run as an Argo CD PreSync Job before the new web pods; the app needs a health endpoint for readiness checks. Staging holds made-up test data only (NFR-SEC-001).
### Affected Epics
E001, E002, E003, E004
### Architecture Document Reference
§4 Staging platform, §7 Deployment Topology

## ADR-CARESLOT-E004-002: Back up PostgreSQL continuously and prove the restore every month
### Status
Accepted
### Type
Decision
### Context
NFR-004: at most 24 hours of bookings lost, booking again within 4 hours, and a restore tested every month.
### Options Considered
1. A nightly `pg_dump` to object storage. 2. CloudNativePG continuous backup (WAL archive + nightly base backup) to object storage, plus a monthly restore drill into a scratch cluster.
### Decision
Option 2.
### Rationale
WAL archiving loses minutes, not a day; a backup that has never been restored isn't proof (team constraints: "proof that a restore works").
### Consequences
The data engineer owns the drill: restore into a scratch cluster, compare row counts of `appointment` and `no_show_month` with the live database, record the time taken against the 4-hour RTO, then delete the scratch cluster.
### Affected Epics
E004
### Architecture Document Reference
§4 Backups, §8 NFR-004

## ADR-CARESLOT-E004-003: Move the old program's data with a re-runnable import, rehearsed on staging
### Status
Accepted
### Type
Decision
### Context
BR-007: every patient and future appointment in the old booking program must be in CareSlot on launch day, none lost or doubled. Clinic IT can stop the old program for at most 2 hours on launch eve (NFR-005) and export its tables to CSV. The old program allowed two bookings in one slot and holds some patients twice. Real patient data never goes to staging (NFR-SEC-001).
### Options Considered
1. The front desk retypes the future bookings in the first week. 2. Run both systems side by side and sync them. 3. A one-time Django management command that reads the CSV export, keyed by the old numbers so it can run again, with a dry run, a problem list and a per-day reconciliation; rehearsed on staging with the made-up sample export.
### Decision
Option 3.
### Rationale
Retyping thousands of bookings loses some and blocks the front desk; two schedules side by side are the double bookings again (BR-003). A command keyed by the old numbers can be stopped and run again without duplicates, and the double-booking guard (FR-BOOK-003) refuses an old clash instead of importing it.
### Consequences
`doctor.old_code`, `old_system_patient` and the unique `appointment.old_system_id` (§5). Only status B rows from the cut-over time on are imported; cancelled and past ones stay in the old program. The data engineer owns the rehearsal and the launch-eve run (§7): dry run, import, reconciliation, the problem list to the front desk. Before online booking opens, undoing it is deleting the rows that have an old number; after that, fixes go forward. The old program stays read-only afterwards.
### Affected Epics
E001, E002, E004
### Architecture Document Reference
§4 Data migration, §5 Data Model, §7 Deployment Topology
