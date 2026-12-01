# Data engineer training — start state

The CareSlot example with BOOK-001 (free slots), BOOK-003 (booking with the 2-appointment limit) and BOOK-004 (the
database's one-booking-per-slot rule) built, which PLAT-004 — the import from the clinics' old program — needs.

`scripts/build_example.py` lays the files in `data-engineer/` over the example (plus the client pack's sources and the tasks marked
Done) to make `public/careslot-data-engineer-start.zip`. The code was written with nexus's four steps on
1 December 2026 and checked on PostgreSQL 16: 37 tests pass, the two concurrent-booking tests on every run,
and migration 0003 reverses and re-applies.
