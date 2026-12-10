# BOOK-003 — Book a slot with the 2-appointment limit · retro (2026-12-01)

## Backlog
- **Postgres not exercised locally (again):** tests ran on SQLite (`DJANGO_DB=sqlite` in this shell). The
  `select_for_update()` on the patient row — what stops one patient's two parallel requests from both passing the
  limit — does nothing on SQLite. Add a `transaction=True` test of two parallel `book()` calls for the same patient
  alongside BOOK-004's `test_ac_007_concurrent_booking`; CI (Postgres 16) is the first real run.
- **Staging has no doctors:** the booking page now reads `scheduling.Doctor`. Staging shows "No free slots" until
  doctors and working hours exist there (PLAT-004 import, or `loaddata demo_clinic` on staging only).
- **Receptionist booking is a 403** until SCHED-001 adds the patient picker; the "Book for a patient" page still
  opens and shows slots.
- **BOOK-002 shrank:** real doctors/slots and `templates/booking/_slots.html` landed here. BOOK-002 is left with the
  GET fragment route (`hx-get` + `hx-trigger=load`) reusing `_slots.html` — its task row still describes the full job.

## Patterns used
- An htmx POST and a plain POST share one view: `HX-Request` header → render the `_slots.html` fragment, otherwise the
  full page that includes it. The page works without JavaScript.
- `booking.services` ↔ `scheduling.services` import each other (free slots need booked times; booking checks free
  slots): the import inside `book()` breaks the cycle — keep it there.
- Message texts live as constants in `services.py` (`LIMIT_MSG`, `TAKEN_MSG`) and come from the design frame; tests
  check the PRD wording as a substring because the frame adds a final ".".
- Mutation check done: limit raised to 3 → both AC-006 tests fail; free-slot check removed → 6 tests fail.
