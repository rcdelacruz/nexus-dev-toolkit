# BOOK-001 — Free-slot calculation · retro (2026-12-01)

## Backlog
- **BOOK-004 overlap:** the partial unique constraint (doctor, starts_at) WHERE status='booked' also indexes
  booked rows. Once it lands, check with EXPLAIN on staging whether `appt_doctor_starts_idx` is still used by
  `booking.services.booked_starts`; drop it if not.
- **Postgres not exercised locally:** this machine's settings resolved to SQLite, so the tests and the
  migration up/down ran on SQLite only. CI (Postgres 16) is the first Postgres run. The index-used-by-planner
  check (EXPLAIN) belongs with the NFR-001 load test on staging.

## Patterns used
- Cross-app read: `scheduling.services.free_slots` gets booked times from `booking.services.booked_starts`,
  not from `Appointment.objects` (coding-standards: cross-app access through the owning app's functions).
- Time-dependent services take `now=` (default `timezone.localtime()`), so tests fix the clock without a
  freezegun dependency.
