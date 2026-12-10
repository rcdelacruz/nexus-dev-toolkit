# Team and constraints — for the architect (made up)

- **People:** 2 developers (both strong in Python and Django; one has used htmx; neither has run a React SPA
  in production), 1 designer. A tech lead is one of the two developers. From the company's platform team:
  1 DevOps engineer (runs the company's Kubernetes platform) and 1 data engineer, both part time.
- **Deadline:** live before 1 October (flu season). About 10 weeks of development.
- **Hosting:** the clinic group has an AWS account; everything must run in the clinic's region (data protection).
  Managed PostgreSQL and Redis are available there. **Staging** runs on the company's own Kubernetes platform
  first (deployed from git with Argo CD; PostgreSQL by CloudNativePG, with backups to object storage), with made-up
  test data only — no real patient data leaves the clinic's region. Production on AWS comes later.
- **SMS:** the clinic already has an account with a regional SMS provider (HTTPS API, no SDK needed).
- **Operations:** nobody on call at night; the system must recover on its own from a crashed process, and
  reminders must not be lost if the SMS provider is briefly down.
- **Data:** the clinic can lose at most one day of bookings if the database is lost, and must be booking again
  within 4 hours. Lina wants proof that a restore works, not just that backups run.
- **Users:** about 200 patients online at the busiest time; receptionists and doctors on desktops.
- **The designer** may also export a React version of the screens from the design tool. Decide whether the team
  builds on it or not — and write down why.
