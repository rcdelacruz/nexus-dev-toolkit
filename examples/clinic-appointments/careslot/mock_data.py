"""Day 0 mock data — every screen works before any task is built (/scaffold: "Data = mock only").

Made up and computed from today's date, so the screens look alive; nothing reads or writes the
database and nothing is saved. Each task replaces its part with real data and deletes it from here:
free slots → BOOK-001/002, booking → BOOK-003, my appointments and cancelling → BOOK-005/006,
the schedule → SCHED-001/002, the no-show report and its CSV → SCHED-004/005.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

from django.utils import timezone

DOCTORS = [
    {"id": 1, "name": "Dr. Ana Reyes", "short": "Dr. Reyes", "initials": "AR", "clinic": "Quezon Ave"},
    {"id": 2, "name": "Dr. Ben Cruz", "short": "Dr. Cruz", "initials": "BC", "clinic": "Quezon Ave"},
    {"id": 3, "name": "Dr. Lina Ocampo", "short": "Dr. Ocampo", "initials": "LO", "clinic": "Makati"},
]
# The signed-in doctor in the demo (dr.reyes@careslot.test) — FR-SCHED-002: a doctor sees only their own day.
DEMO_DOCTOR_ID = 1
PATIENTS = [
    "R. Dizon",
    "J. Santos",
    "M. Lim",
    "C. Navarro",
    "P. Bautista",
    "E. Mendoza",
    "G. Torres",
    "L. Aquino",
    "F. Ramos",
    "N. Garcia",
    "S. Villanueva",
    "T. Domingo",
    "A. Castillo",
    "V. Soriano",
    "D. Manalo",
]
REASONS = ["check-up", "follow-up", "lab results", "vaccination", "blood pressure", "prescription"]
CANCEL_REASONS = ["Feeling better", "Can't make it", "Booked elsewhere"]
# Clinic hours (scheduling.WorkingHours is filled by BOOK-001): 8–12 and 13–17, 20-minute slots.
SLOT_TIMES = [time(h, m) for h in (8, 9, 10, 11, 13, 14, 15, 16) for m in (0, 20, 40)]


def today() -> date:
    return timezone.localdate()


def now() -> datetime:
    return timezone.localtime()


def doctor(doctor_id: int | str | None) -> dict:
    try:
        return next(d for d in DOCTORS if d["id"] == int(doctor_id))
    except (TypeError, ValueError, StopIteration):
        return DOCTORS[0]


def parse_day(value: str | None) -> date:
    try:
        return date.fromisoformat(value or "")
    except ValueError:
        return today()


def next_weekdays(start: date, n: int = 5) -> list[date]:
    days, d = [], start
    while len(days) < n:
        if d.weekday() < 5:
            days.append(d)
        d += timedelta(days=1)
    return days


def _rng(*parts) -> random.Random:
    return random.Random("|".join(str(p) for p in parts))


def _taken(doctor_id: int, day: date, at: time) -> bool:
    return _rng("taken", doctor_id, day, at).random() < 0.45


@dataclass
class Slot:
    at: time
    taken: bool

    @property
    def label(self) -> str:
        return self.at.strftime("%H:%M")


def free_slots(doctor_id: int, day: date) -> list[Slot]:
    """The doctor's slots that day — taken ones stay visible (disabled); past ones today are left out."""
    if day.weekday() >= 5:
        return []
    cutoff = now().time() if day == today() else time(0, 0)
    return [Slot(t, _taken(doctor_id, day, t)) for t in SLOT_TIMES if t > cutoff]


@dataclass
class Booking:
    patient: str
    reason: str
    status: str = "booked"  # booked / no_show
    note: str = ""  # e.g. "moved from 11:00"


@dataclass
class ScheduleRow:
    at: time
    past: bool
    cells: list[Booking | None] = field(default_factory=list)

    @property
    def label(self) -> str:
        return self.at.strftime("%H:%M")


def schedule(day: date, doctors: list[dict]) -> list[ScheduleRow]:
    rows = []
    for t in SLOT_TIMES:
        past = datetime.combine(day, t, tzinfo=now().tzinfo) < now()
        cells = []
        for d in doctors:
            if day.weekday() >= 5 or not _taken(d["id"], day, t):
                cells.append(None)
                continue
            r = _rng("who", d["id"], day, t)
            b = Booking(r.choice(PATIENTS), r.choice(REASONS))
            if past and r.random() < 0.12:
                b.status = "no_show"
            elif r.random() < 0.05:
                b.note = f"moved from {r.choice(SLOT_TIMES).strftime('%H:%M')}"
            cells.append(b)
        rows.append(ScheduleRow(t, past, cells))
    return rows


@dataclass
class MyAppointment:
    id: int
    starts_at: datetime
    doctor: dict

    @property
    def can_cancel(self) -> bool:  # BR-005: online until 2 hours before
        return self.starts_at - now() > timedelta(hours=2)


def my_appointments() -> list[MyAppointment]:
    """The demo patient's upcoming visits: one that can still be cancelled, one inside the 2-hour cut-off."""
    tz = now().tzinfo
    later = next_weekdays(today() + timedelta(days=2), 1)[0]
    soon = (now() + timedelta(minutes=80)).replace(second=0, microsecond=0)
    soon = soon.replace(minute=soon.minute - soon.minute % 20)
    return [
        MyAppointment(1, datetime.combine(later, time(9, 20), tzinfo=tz), DOCTORS[0]),
        MyAppointment(2, soon, DOCTORS[1]),
    ]


def no_show_report() -> dict:
    first = today().replace(day=1)
    month = (first - timedelta(days=1)).replace(day=1)
    rows = []
    for d in DOCTORS:
        r = _rng("report", d["id"], month)
        due = r.randint(160, 230)
        no_shows = r.randint(int(due * 0.05), int(due * 0.12))
        rows.append(
            {
                "clinic": d["clinic"],
                "doctor": d["short"],
                "due": due,
                "no_shows": no_shows,
                "rate": round(100 * no_shows / due, 1),
            }
        )
    due = sum(x["due"] for x in rows)
    no_shows = sum(x["no_shows"] for x in rows)
    r = _rng("reasons", month)
    return {
        "month": month,
        "rows": rows,
        "due": due,
        "no_shows": no_shows,
        "rate": round(100 * no_shows / due, 1),
        "reasons": [(c, r.randint(4, 35)) for c in CANCEL_REASONS],
        "target": 8.0,
    }
