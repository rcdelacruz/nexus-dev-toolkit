# Platform Document — CareSlot

<!-- Example project for nexus v4. CareSlot and everything in it is made up. -->

Where and how CareSlot is built, deployed and run. Written by the architect; DevOps builds exactly what it says. A
choice that isn't here is an Open Question for the architect — not something to pick while building.

## 1. Document Metadata

| Field | Value |
|---|---|
| Version | 1.0 |
| Status | Accepted |
| Owner | Solution architect, CareSlot |
| Sources | `docs/requirements/sources/team-constraints.md`, `docs/requirements/sources/kickoff-notes.md`, BRD.md v1.0, PRD.md v1.0 |
| Apps | careslot (`docs/arch-docs/careslot/`) |

## 2. Constraints

- Patient data stays in the clinic's region; real patient data never goes to staging (NFR-SEC-001; kickoff notes,
  data protection officer).
- Staging runs first on the company's own Kubernetes platform, deployed from git with Argo CD, PostgreSQL by
  CloudNativePG with backups to object storage, made-up test data only (team constraints, "Hosting").
- Production runs later in the clinic group's AWS account, in the clinic's region, on managed PostgreSQL and Redis
  (team constraints, "Hosting").
- Nobody is on call at night: a crashed process restarts by itself (NFR-002; team constraints, "Operations").
- At most one day of bookings lost, booking again within 4 hours, and a restore proven (NFR-004; team constraints,
  "Data").

## 3. Platform Choices

### Hosting
- **Choice**: Staging: the company's Kubernetes platform, namespace `careslot-staging`
- **Choice**: Production: Docker containers on AWS in the clinic's region — Open — OQ-P1 (which AWS service)
- **Type**: Prescribed
- **Source**: team-constraints.md, "Hosting"

### Region and Data Residency
- **Choice**: Everything with patient data in the clinic's region; staging holds made-up data only
- **Type**: Prescribed
- **Source**: kickoff-notes.md (data protection officer); team-constraints.md, "Hosting"

### Source Control and CI
- **Choice**: GitHub, with GitHub Actions for CI
- **Type**: Decision
- **Rationale**: the team's repositories are on GitHub; Actions needs no CI server of our own, and its service
  containers run the PostgreSQL tests (AGENTS.md → `## Commands`).

### Container Registry
- **Choice**: GitHub Container Registry, `ghcr.io/careslot-clinic/careslot`, images tagged with the commit SHA
- **Type**: Decision
- **Rationale**: CI pushes with its own `GITHUB_TOKEN` — no new secret to keep; the platform pulls with one read-only
  pull secret from the secret store.

### Deployment Method
- **Choice**: GitOps with Argo CD: an Application syncs `deploy/k8s/` (kustomize) from `main` into staging
- **Choice**: New images: the platform's Argo CD Image Updater writes the newest SHA tag into `deploy/k8s/kustomization.yaml` on `main` (git write-back)
- **Type**: Prescribed
- **Source**: team-constraints.md, "Hosting" (Argo CD, deployed from git)
- **ADR**: ADR-CARESLOT-E004-001
- **Rationale** (Image Updater — our decision): every release stays a commit in git, so a `git revert` rolls it back, and
  nobody bumps a tag by hand.

### Infrastructure as Code
- **Choice**: Staging: none in this repository — the platform team owns the cluster; the app's manifests are kustomize in `deploy/k8s/`
- **Choice**: Production: Open — OQ-P1
- **Type**: Decision
- **Rationale**: the cluster, Argo CD, monitoring and backups storage already exist on the platform.

### Secrets
- **Choice**: The platform's secret store, synced into `careslot-staging` by External Secrets Operator; never in git
- **Type**: Decision
- **Rationale**: team pattern "secrets come from the deployment environment"; the platform team already runs it.

### Database and Backups
- **Choice**: Staging: CloudNativePG cluster `careslot-db` (PostgreSQL 16, 2 instances), WAL archive and a nightly base backup to object storage, a monthly restore drill
- **Choice**: Production: managed PostgreSQL 16 on AWS — Open — OQ-P1 (backup and restore set-up)
- **Type**: Prescribed
- **Source**: team-constraints.md, "Hosting" and "Data"
- **ADR**: ADR-CARESLOT-E004-002

### Networking and TLS
- **Choice**: The platform's ingress controller and cert-manager; staging at `careslot.staging.<company domain>`, HTTPS only
- **Type**: Decision
- **Rationale**: the platform team runs both; nothing of our own to operate.

### Observability
- **Choice**: The platform's Prometheus, Alertmanager and Grafana; alert rules and dashboards in `deploy/k8s/`; alerts to the team's email
- **Type**: Decision
- **Rationale**: NFR-002 and NFR-003 need alerts, and nobody is on call at night — email to the team is the channel.

### Access and Approvals
- **Choice**: Nobody changes staging by hand: a reviewed pull request to `main` (CODEOWNERS — DevOps for `deploy/`) is the only way in; the one exception is the Image Updater's tag commit to `deploy/k8s/kustomization.yaml`; people get read-only `kubectl` on `careslot-staging`
- **Type**: Prescribed
- **Source**: team-constraints.md, "Hosting" ("deployed from git")

## 4. Environments

| Environment | Runs on | Deployed by | Promotion | Approval | Data |
|---|---|---|---|---|---|
| Local | docker compose on the developer's machine | the developer | — | — | mock data (Day 0) |
| CI | GitHub Actions, PostgreSQL service container | every push and pull request | — | — | throw-away test data |
| Staging | company Kubernetes, `careslot-staging` | Argo CD, auto-sync from `main` | merge to `main` | pull request review (CODEOWNERS) | made-up only |
| Production | AWS, clinic's region — OQ-P1 | OQ-P1 | OQ-P1 | OQ-P1 | real patient data |

## 5. Pipeline

1. **Pull request** — GitHub Actions runs every `AGENTS.md` → `## Commands` check (ruff lint and format, Django checks,
   migrations match the models, tests on PostgreSQL) and `docker build`. Gate: all green and a CODEOWNERS review.
2. **Merge to `main`** — GitHub Actions builds the image once, tags it with the commit SHA and pushes it to the
   registry; Argo CD Image Updater commits the new tag to `deploy/k8s/kustomization.yaml` — no manual step.
3. **Staging** — Argo CD syncs: the migrate Job runs first (PreSync), then the new pods roll out behind their readiness
   checks. Gate: the Application is Healthy and Synced; the alerts stay quiet.
4. **Production** — OQ-P1.

## 6. Open Questions

- **OQ-P1** — Production on AWS: the compute service (ECS or EKS), the infrastructure-as-code tool, the managed
  PostgreSQL backup and restore set-up, and how a release is promoted from staging. Owner: architect, with the
  clinic's IT; Blocks: Hosting (production), Infrastructure as Code (production), Database and Backups (production),
  Environments (production). Planned when staging is live.
