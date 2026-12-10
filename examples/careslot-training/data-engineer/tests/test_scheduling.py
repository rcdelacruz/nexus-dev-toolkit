"""BOOK-001 — free-slot calculation (US-002, FR-BOOK-001, NFR-001, AC-003)."""

from datetime import date, datetime, time, timedelta

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone

from booking.models import Appointment
from scheduling.models import Doctor, WorkingHours
from scheduling.services import free_slots

pytestmark = pytest.mark.django_db

MONDAY = date(2026, 12, 7)


def clinic_time(day: date, hh: int, mm: int = 0) -> datetime:
    return datetime.combine(day, time(hh, mm), tzinfo=timezone.get_current_timezone())


NOW = clinic_time(date(2026, 12, 1), 8)  # a Tuesday morning, six days before MONDAY


def labels(slots: list[datetime]) -> list[str]:
    return [timezone.localtime(s).strftime("%H:%M") for s in slots]


@pytest.fixture
def doctor():
    return Doctor.objects.create(name="Dr. Santos", clinic="Makati")


@pytest.fixture
def patient():
    return get_user_model().objects.create_user(username="patient1", password="x")


def hours(doctor, weekday: int, start: str, end: str) -> None:
    WorkingHours.objects.create(
        doctor=doctor, weekday=weekday, start=time.fromisoformat(start), end=time.fromisoformat(end)
    )


def test_ac_003_only_free_slots_in_20_minute_steps(doctor, patient):
    hours(doctor, MONDAY.weekday(), "08:00", "12:00")
    Appointment.objects.create(doctor=doctor, patient=patient, starts_at=clinic_time(MONDAY, 9, 0))
    Appointment.objects.create(
        doctor=doctor,
        patient=patient,
        starts_at=clinic_time(MONDAY, 9, 20),
        status=Appointment.Status.CANCELLED,
    )

    slots = free_slots(doctor, MONDAY, now=NOW)

    expected = [clinic_time(MONDAY, 8) + timedelta(minutes=20 * i) for i in range(12)]
    expected.remove(clinic_time(MONDAY, 9, 0))  # booked
    assert slots == expected  # 09:20 stays: the cancelled visit frees it
    assert all(b - a >= timedelta(minutes=20) for a, b in zip(slots, slots[1:], strict=False))


def test_ac_003_slots_stay_within_working_hours(doctor):
    hours(doctor, MONDAY.weekday(), "13:00", "14:00")
    hours(doctor, MONDAY.weekday(), "08:00", "09:10")

    assert labels(free_slots(doctor, MONDAY, now=NOW)) == [
        "08:00",
        "08:20",
        "08:40",  # 09:00 would end at 09:20, after 09:10
        "13:00",
        "13:20",
        "13:40",
    ]


def test_ac_003_other_doctors_bookings_do_not_block(doctor, patient):
    other = Doctor.objects.create(name="Dr. Reyes", clinic="Makati")
    hours(doctor, MONDAY.weekday(), "08:00", "09:00")
    Appointment.objects.create(doctor=other, patient=patient, starts_at=clinic_time(MONDAY, 8, 20))

    assert labels(free_slots(doctor, MONDAY, now=NOW)) == ["08:00", "08:20", "08:40"]


def test_ac_003_no_slots_on_day_without_hours_past_day_or_beyond_30_days(doctor):
    for weekday in range(7):
        hours(doctor, weekday, "08:00", "09:00")
    WorkingHours.objects.filter(doctor=doctor, weekday=MONDAY.weekday()).delete()

    assert free_slots(doctor, MONDAY, now=NOW) == []  # no working hours that weekday
    assert free_slots(doctor, NOW.date() - timedelta(days=1), now=NOW) == []  # yesterday
    assert free_slots(doctor, NOW.date() + timedelta(days=29), now=NOW) != []  # last day in range
    assert free_slots(doctor, NOW.date() + timedelta(days=30), now=NOW) == []  # beyond 30 days


def test_ac_003_today_drops_slots_already_started(doctor):
    today = NOW.date()
    hours(doctor, today.weekday(), "07:00", "09:00")

    # NOW is 08:00 — the 08:00 slot has started, so only later ones are free
    assert labels(free_slots(doctor, today, now=NOW)) == ["08:20", "08:40"]


def test_ac_003_one_appointment_query_per_doctor_day(doctor, patient, django_assert_num_queries):
    hours(doctor, MONDAY.weekday(), "08:00", "12:00")
    hours(doctor, MONDAY.weekday(), "13:00", "17:00")
    for hh in (8, 10, 14):
        Appointment.objects.create(doctor=doctor, patient=patient, starts_at=clinic_time(MONDAY, hh))

    with django_assert_num_queries(2) as ctx:  # working hours + one appointment query
        free_slots(doctor, MONDAY, now=NOW)

    appointment_queries = [q["sql"] for q in ctx.captured_queries if "booking_appointment" in q["sql"]]
    assert len(appointment_queries) == 1


def test_ac_003_appointment_doctor_starts_at_index_exists():
    indexed = [tuple(ix.fields) for ix in Appointment._meta.indexes]
    assert ("doctor", "starts_at") in indexed
