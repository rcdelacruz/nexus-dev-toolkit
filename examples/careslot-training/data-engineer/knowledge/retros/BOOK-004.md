# BOOK-004 — Double-booking constraint · retro (2026-12-01)

## Backlog
- **AC-007 not yet run on PostgreSQL (third task in a row):** `test_ac_007_concurrent_booking` and
  `test_one_patients_parallel_bookings_respect_the_limit` are skipped on SQLite. Tried on SQLite without the skip:
  both threads fail with `OperationalError: database table is locked`, so they can't run there. Starting a local
  `postgres:16` container wasn't approved in this session. The first real run is CI (Postgres 16). Mark BOOK-004
  Done only after CI shows both tests passing. A port on the compose `db` service (e.g. `127.0.0.1:5433:5432`)
  would let tests on a laptop reach PostgreSQL. That needs its own small task.
- **Migration down not executed:** up runs every time the test database is built. Down was only shown with
  `sqlmigrate booking 0003 --backwards` (`DROP INDEX "appt_one_booking_per_slot"`). Run `migrate booking 0002` on
  a scratch PostgreSQL once.
- **Index overlap (from the BOOK-001 retro, still open):** `appt_one_booking_per_slot` is a partial unique index
  on (doctor_id, starts_at) WHERE status='booked'. `booked_starts` filters on exactly that, so
  `appt_doctor_starts_idx` may now be unused. Check with EXPLAIN on staging (NFR-001 load test), and drop it if so.
- **PLAT-004 import:** old-program rows with two booked appointments at the same doctor and start will fail
  this constraint. The import must put them on the problem list (FR-MIGR-001), not crash.

## Patterns used
- Catch `IntegrityError` **outside** `transaction.atomic()`: by then the transaction (or savepoint) is rolled
  back and the connection can run the follow-up query. Then confirm it was *this* constraint by re-querying the
  booked row, not by parsing driver text (SQLite and psycopg word it differently). Any other integrity error is
  re-raised.
- A race test that can't flake: wrap the check step (`free_slots`) so it waits at a `threading.Barrier(2)`
  after computing. Both requests pass the check before either inserts, so the database decides every run.
  Each thread calls `connection.close()` so the test-database flush doesn't hang on PostgreSQL.
- Mutation check done: constraint removed from the migration → 2 tests fail; `except IntegrityError` removed
  → `test_constraint_error_becomes_the_taken_message` fails.
