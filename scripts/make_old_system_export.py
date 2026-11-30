#!/usr/bin/env python3
"""
Writes the made-up export of CareSlot's old booking system into the client pack:
examples/careslot-client-pack/old-system/{doctors,patients,appointments}.csv

Everything is invented and comes from a fixed seed, so a rerun writes the same bytes. The export looks like what an old
Windows program gives a data engineer — and has the problems a real one has, some named in the clinic IT's notes
(old-system/README.md), some not:

  named by IT       mobile numbers in any format, patients registered twice at another clinic, two bookings in one slot,
                    dates as DD/MM/YYYY and times as "9:20 AM", status codes B / C / A
  not named by IT   Windows-1252 encoding (ñ in names), line breaks inside the REASON column, a retired doctor who still
                    has future bookings, times off the 20-minute grid or outside working hours, the same name and birth
                    date with a different mobile number, patients with more than 2 future bookings (BR-002)

Run it from the nexus repository root: python3 scripts/make_old_system_export.py   (stdlib only)
"""

from __future__ import annotations

import csv
import random
from datetime import date, datetime, time, timedelta
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "examples" / "careslot-client-pack" / "old-system"
EXPORT_DAY = date(2026, 11, 20)            # the sample export; the real one is taken on launch eve
EXPORT_AT = datetime(2026, 11, 20, 14, 5)  # mid-day: this morning's visits are already marked A (arrived)
DAYS_AHEAD = 30
CLINICS = ["Quezon Ave", "Makati", "Pasig"]
ENCODING = "cp1252"                        # what the old program writes; IT's notes don't say so

FIRST = ["Ana", "Ben", "Carla", "Dante", "Elena", "Felix", "Grace", "Hector", "Isabel", "Jose", "Karen", "Luis", "Maria",
         "Noel", "Olivia", "Paolo", "Rosa", "Santi", "Teresa", "Victor", "Wilma", "Xavier", "Yolanda", "Zandro", "Liza",
         "Marco", "Nina", "Oscar", "Pia", "Ramon", "Sofia", "Tomas", "Ugo", "Vina", "Andres", "Bea", "Carlo", "Diana",
         "Emil", "Fe", "Gino", "Hazel", "Ivan", "Joy", "Kiko", "Lourdes", "Miguel", "Nora", "Pedro", "Rina"]
LAST = ["Reyes", "Cruz", "Santos", "Garcia", "Mendoza", "Torres", "Flores", "Gonzales", "Bautista", "Villanueva",
        "Ramos", "Aquino", "Navarro", "Salazar", "Mercado", "Castillo", "Domingo", "Gutierrez", "Rivera", "Ocampo",
        "Pascual", "Soriano", "Valdez", "Lim", "Tan", "Dela Cruz", "De Leon", "Marquez", "Rosales", "Fernandez",
        "Aguilar", "Morales", "Javier", "Manalo", "Sison", "Tolentino", "Padilla", "Velasco", "Cabrera", "Medina"]
LAST_ENYE = ["Muñoz", "Peñaflor", "Nuñez", "Ibañez", "Saldaña", "Dueñas"]      # need the right encoding to read
REASONS = ["Check-up", "Follow-up", "Blood pressure", "Lab results", "Vaccination", "Cough and fever", "Back pain",
           "Diabetes review", "Prescription renewal", "Skin rash", "Medical certificate", "Prenatal visit"]

SLOTS = [time(h, m) for h in (8, 9, 10, 11, 13, 14, 15, 16) for m in (0, 20, 40)]   # 8–12 and 13–17, 20 minutes


def _mobile(rng: random.Random) -> tuple[str, str]:
    """(digits after +63, as typed). One subscriber number, typed six ways."""
    digits = f"9{rng.choice(['17', '18', '19', '20', '27', '28', '45', '55', '66', '77', '95', '98'])}{rng.randrange(10**7):07d}"
    r = rng.random()
    if r < 0.45:
        typed = f"0{digits[:3]} {digits[3:6]} {digits[6:]}"
    elif r < 0.70:
        typed = f"0{digits}"
    elif r < 0.85:
        typed = f"+63 {digits[:3]} {digits[3:6]} {digits[6:]}"
    elif r < 0.90:
        typed = digits
    elif r < 0.95:
        return "", f"(02) 8{rng.randrange(10**3):03d} {rng.randrange(10**4):04d}"   # a landline: no SMS
    else:
        return "", ""
    return digits, typed


def _retype(rng: random.Random, digits: str, typed: str) -> str:
    """The same mobile number typed again at another clinic, often in another format."""
    if not digits:
        return typed
    return rng.choice([f"0{digits}", f"+63{digits}", f"0{digits[:3]}-{digits[3:6]}-{digits[6:]}", typed])


def _clock(t: time) -> str:
    return datetime.combine(EXPORT_DAY, t).strftime("%I:%M %p").lstrip("0")   # 9:20 AM


def build(seed: int = 20261120) -> dict[str, list[list[str]]]:
    rng = random.Random(seed)

    # doctors: 10 per clinic, plus one retired doctor whose future bookings were never moved
    doctors, used = [], set()
    for i in range(30):
        while True:
            first, last = rng.choice(FIRST), rng.choice(LAST)
            code = f"{last.replace(' ', '')[:3].upper()}-{first[0]}"
            if code not in used:
                break
        if i == 0:
            first, last, code = "Ana", "Reyes", "REY-A"
        if i == 1:
            first, last, code = "Ben", "Cruz", "CRU-B"
        if i == 2:
            first, last, code = "Lina", "Ocampo", "OCA-L"
        used.add(code)
        doctors.append([code, f"Dr. {first} {last}", CLINICS[i % 3], "Y"])
    doctors.append(["LIM-R", "Dr. Ramon Lim", "Makati", "N"])
    active = [d for d in doctors if d[3] == "Y"]

    # patients: registered at one clinic; some again at another (same person, mobile typed again)
    patients, people = [], []
    pat_no = 100000
    for _ in range(14600):
        pat_no += rng.randrange(1, 4)
        last = rng.choice(LAST_ENYE) if rng.random() < 0.02 else rng.choice(LAST)
        first = rng.choice(FIRST)
        born = date(1940, 1, 1) + timedelta(days=rng.randrange(365 * 66))
        digits, typed = _mobile(rng)
        created = date(2014, 3, 1) + timedelta(days=rng.randrange(4600))
        clinic = rng.choice(CLINICS)
        patients.append([str(pat_no), last.upper() if rng.random() < 0.1 else last, first, born.strftime("%d/%m/%Y"),
                         typed, clinic, created.strftime("%d/%m/%Y")])
        people.append((pat_no, last, first, born, digits, typed, clinic))
    for p in rng.sample(people, 290):                                   # ~2 %: the same person registered again
        pat_no += rng.randrange(1, 4)
        no, last, first, born, digits, typed, clinic = p
        other = rng.choice([c for c in CLINICS if c != clinic])
        patients.append([str(pat_no), last, first, born.strftime("%d/%m/%Y"), _retype(rng, digits, typed), other,
                         (EXPORT_DAY - timedelta(days=rng.randrange(1, 900))).strftime("%d/%m/%Y")])
    for p in rng.sample(people, 40):                                    # same name and birth date, another mobile
        pat_no += rng.randrange(1, 4)
        no, last, first, born, digits, typed, clinic = p
        _, typed2 = _mobile(rng)
        patients.append([str(pat_no), last, first, born.strftime("%d/%m/%Y"), typed2 or "0917 000 0000", clinic,
                         (EXPORT_DAY - timedelta(days=rng.randrange(1, 900))).strftime("%d/%m/%Y")])
    rng.shuffle(patients)
    pat_ids = [p[0] for p in patients]

    # appointments from the export day for 30 days: fuller near today, Monday to Friday
    appts, appt_no = [], 500000

    def add(pat, doc, day, at, status, reason=None, booked_on=None):
        nonlocal appt_no
        appt_no += rng.randrange(1, 3)                                  # numbers only go up: a higher one was booked later
        booked_on = booked_on or day - timedelta(days=rng.randrange(0, max(1, (day - EXPORT_DAY).days + 40)))
        appts.append([str(appt_no), pat, doc, day.strftime("%d/%m/%Y"), at, reason or rng.choice(REASONS), status,
                      min(booked_on, EXPORT_DAY).strftime("%d/%m/%Y")])

    for offset in range(DAYS_AHEAD):
        day = EXPORT_DAY + timedelta(days=offset)
        if day.weekday() >= 5:
            continue
        fill = max(0.12, 0.85 - offset * 0.028)
        for d in active:
            for slot in SLOTS:
                if rng.random() >= fill:
                    continue
                if offset == 0 and slot < time(14, 0):
                    status = "A" if rng.random() < 0.8 else "B"       # this morning: arrived, or never marked
                else:
                    status = "C" if rng.random() < 0.06 else "B"
                add(rng.choice(pat_ids), d[0], day, _clock(slot), status)
    days = [EXPORT_DAY + timedelta(days=o) for o in range(1, DAYS_AHEAD) if (EXPORT_DAY + timedelta(days=o)).weekday() < 5]
    taken = [a for a in appts if a[6] == "B"]
    for a in rng.sample(taken, 9):                                      # two bookings in one slot (~2 a week)
        add(rng.choice(pat_ids), a[2], datetime.strptime(a[3], "%d/%m/%Y").date(), a[4], "B", booked_on=EXPORT_DAY)
    for _ in range(3):                                                  # the retired doctor's bookings
        add(rng.choice(pat_ids), "LIM-R", rng.choice(days), _clock(rng.choice(SLOTS)), "B")
    for at in ["10:10 AM", "12:00 PM", "12:20 PM", "5:00 PM", "5:20 PM", "7:30 AM", "11:50 AM", "3:10 PM"] * 6:
        add(rng.choice(pat_ids), rng.choice(active)[0], rng.choice(days), at, "B")   # squeezed in, off the grid
    for reason in ["Follow-up\nbring last month's lab results", "Check-up, BP\nwife will call if late",
                   "Vaccination\r\n2nd dose"]:
        add(rng.choice(pat_ids), rng.choice(active)[0], rng.choice(days), _clock(rng.choice(SLOTS)), "B", reason)
    appts.sort(key=lambda a: int(a[0]))

    return {
        "doctors.csv": [["DOC_CODE", "DOC_NAME", "CLINIC", "ACTIVE"]] + doctors,
        "patients.csv": [["PAT_NO", "LAST_NAME", "FIRST_NAME", "BIRTHDATE", "MOBILE", "CLINIC_REG", "CREATED"]] + patients,
        "appointments.csv": [["APPT_NO", "PAT_NO", "DOC_CODE", "APPT_DATE", "APPT_TIME", "REASON", "STATUS",
                              "BOOKED_ON"]] + appts,
    }


def write(out: Path = OUT) -> dict[str, int]:
    out.mkdir(parents=True, exist_ok=True)
    counts = {}
    for name, rows in build().items():
        with open(out / name, "w", encoding=ENCODING, newline="") as f:
            csv.writer(f, lineterminator="\r\n").writerows(rows)
        counts[name] = len(rows) - 1
    return counts


def main() -> int:
    for name, n in write().items():
        print(f"{name}: {n} rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
