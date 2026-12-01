"""BOOK-003 — book a slot with the 2-appointment limit (US-003, FR-BOOK-002, AC-005, AC-006).
BOOK-004 — the database refuses a double booking (US-003, FR-BOOK-003, ADR-CARESLOT-E001-002, AC-007)."""

import threading
import time as clock
from datetime import date, datetime, time, timedelta

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import IntegrityError, connection, transaction
from django.test import Client
from django.urls import reverse
from django.utils import timezone

import booking.services
import scheduling.services
from booking.models import Appointment
from booking.services import LIMIT_MSG, TAKEN_MSG, BookingRefused, book
from careslot import mock_data
from scheduling.models import Doctor, WorkingHours
from scheduling.services import free_slots

pytestmark = pytest.mark.django_db

# Parallel requests need real row locks and concurrent writers: SQLite has neither (select_for_update is a
# no-op there; tried 2026-12-01: both threads fail with "database table is locked"). CI runs these on PG 16.
needs_postgres = pytest.mark.skipif(
    connection.vendor != "postgresql", reason="parallel bookings need PostgreSQL (CI runs them)"
)

MONDAY = date(2026, 12, 7)
PRD_AC_006 = "You already have 2 upcoming appointments"  # PRD wording; the frame adds a final "."


def clinic_time(day: date, hh: int, mm: int = 0) -> datetime:
    return datetime.combine(day, time(hh, mm), tzinfo=timezone.get_current_timezone())


NOW = clinic_time(date(2026, 12, 1), 8)  # a Tuesday morning, six days before MONDAY


@pytest.fixture
def doctor():
    d = Doctor.objects.create(name="Dr. Santos", clinic="Makati")
    WorkingHours.objects.create(doctor=d, weekday=MONDAY.weekday(), start=time(8), end=time(12))
    return d


def make_patient(name: str):
    return get_user_model().objects.create_user(username=name, password="x")


def signed_in(email: str) -> Client:
    c = Client(HTTP_HOST="localhost")
    assert c.post(reverse("accounts:sign_in"), {"email": email, "password": "x"}).status_code == 302
    return c


def test_ac_005_booked_slot_disappears_for_everyone_else(doctor):
    a, b = make_patient("a"), make_patient("b")
    at = clinic_time(MONDAY, 9, 20)
    assert at in free_slots(doctor, MONDAY, now=NOW)

    book(a, doctor, at, now=NOW)

    assert at not in free_slots(doctor, MONDAY, now=NOW)  # gone for patient b, and everyone
    with pytest.raises(BookingRefused) as refused:
        book(b, doctor, at, now=NOW)
    assert refused.value.message == TAKEN_MSG


def test_ac_005_through_the_page_the_htmx_answer_and_the_next_patient_no_longer_see_it():
    call_command("loaddata", "demo_clinic", verbosity=0)
    day = mock_data.next_weekdays(mock_data.today())[1]  # a weekday after today: every slot is ahead
    form = {"doctor": 1, "day": day.isoformat(), "slot": "09:20"}
    page = {"doctor": 1, "day": day.isoformat()}

    r = signed_in("a@careslot.test").post(reverse("booking:book"), form, HTTP_HX_REQUEST="true")

    html = r.content.decode()
    assert r.status_code == 200 and html.lstrip().startswith('<div id="slots">')
    assert "Booked:" in html and ">09:20<" not in html  # the swapped-in slots no longer offer it
    assert Appointment.objects.filter(doctor_id=1, status=Appointment.Status.BOOKED).count() == 1
    other = signed_in("b@careslot.test").get(reverse("booking:book"), page).content.decode()
    assert "slot=09:20" not in other and "slot=09:40" in other


def test_ac_006_third_future_booking_refused_with_the_exact_message(doctor):
    a = make_patient("a")
    book(a, doctor, clinic_time(MONDAY, 8), now=NOW)
    book(a, doctor, clinic_time(MONDAY, 8, 20), now=NOW)

    with pytest.raises(BookingRefused) as refused:
        book(a, doctor, clinic_time(MONDAY, 8, 40), now=NOW)

    assert refused.value.message == LIMIT_MSG and PRD_AC_006 in refused.value.message
    assert Appointment.objects.filter(patient=a).count() == 2  # nothing saved


def test_ac_006_through_the_page():
    call_command("loaddata", "demo_clinic", verbosity=0)
    day = mock_data.next_weekdays(mock_data.today())[1]
    c = signed_in("a@careslot.test")
    for slot in ("08:00", "08:20", "08:40"):
        r = c.post(reverse("booking:book"), {"doctor": 2, "day": day.isoformat(), "slot": slot})
    assert PRD_AC_006 in r.content.decode()
    assert Appointment.objects.count() == 2


def test_limit_counts_only_future_booked_appointments(doctor):
    a = make_patient("a")
    Appointment.objects.create(doctor=doctor, patient=a, starts_at=NOW - timedelta(days=1))  # past
    Appointment.objects.create(
        doctor=doctor,
        patient=a,
        starts_at=clinic_time(MONDAY, 10),
        status=Appointment.Status.CANCELLED,
    )
    book(a, doctor, clinic_time(MONDAY, 8), now=NOW)

    assert book(a, doctor, clinic_time(MONDAY, 8, 20), now=NOW).pk  # the second upcoming one


@pytest.mark.parametrize(
    "starts_at,now",
    [
        (clinic_time(MONDAY, 7), NOW),  # before working hours
        (clinic_time(MONDAY, 9, 10), NOW),  # not on the 20-minute grid
        (clinic_time(MONDAY, 9), clinic_time(MONDAY, 10)),  # already started
        (clinic_time(MONDAY + timedelta(days=28), 9), NOW),  # beyond 30 days ahead
    ],
)
def test_a_time_that_is_not_a_free_slot_is_refused(doctor, starts_at, now):
    with pytest.raises(BookingRefused) as refused:
        book(make_patient("a"), doctor, starts_at, now=now)
    assert refused.value.message == TAKEN_MSG
    assert not Appointment.objects.exists()


def test_receptionist_cannot_book_until_the_patient_picker_exists():
    call_command("loaddata", "demo_clinic", verbosity=0)
    day = mock_data.next_weekdays(mock_data.today())[1]
    r = signed_in("desk@careslot.test").post(
        reverse("booking:book"), {"doctor": 1, "day": day.isoformat(), "slot": "09:20"}
    )
    assert r.status_code == 403 and not Appointment.objects.exists()


# ── BOOK-004 ─────────────────────────────────────────────────────────────────────────────────────


def book_in_parallel(calls) -> list[str]:
    """Run each (patient, doctor, starts_at) through book() in its own thread, all started together.

    Returns one outcome per call: "booked" or the BookingRefused message. Each thread has its own database
    connection and closes it, so the test database can be flushed afterwards.
    """
    start = threading.Barrier(len(calls), timeout=10)
    outcomes: list[str] = [""] * len(calls)

    def run(i, patient, doctor, starts_at):
        try:
            start.wait()
            book(patient, doctor, starts_at, now=NOW)
            outcomes[i] = "booked"
        except BookingRefused as refused:
            outcomes[i] = refused.message
        finally:
            connection.close()

    threads = [threading.Thread(target=run, args=(i, *call)) for i, call in enumerate(calls)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    return outcomes


@needs_postgres
@pytest.mark.django_db(transaction=True)
def test_ac_007_concurrent_booking(doctor, monkeypatch):
    a, b = make_patient("a"), make_patient("b")
    at = clinic_time(MONDAY, 9, 20)
    # Both requests see the slot free before either saves, so the race is decided by the database
    # constraint every run, not by timing.
    real_free_slots = scheduling.services.free_slots
    both_checked = threading.Barrier(2, timeout=10)

    def free_slots_then_wait(*args, **kwargs):
        slots = real_free_slots(*args, **kwargs)
        both_checked.wait()
        return slots

    monkeypatch.setattr(scheduling.services, "free_slots", free_slots_then_wait)

    outcomes = book_in_parallel([(a, doctor, at), (b, doctor, at)])

    assert sorted(outcomes) == sorted(["booked", TAKEN_MSG])  # exactly one succeeds
    assert "This slot was just taken" in TAKEN_MSG  # PRD AC-007 wording
    assert Appointment.objects.filter(doctor=doctor, starts_at=at).count() == 1


def test_db_refuses_a_second_booked_row_for_the_same_slot(doctor):
    at = clinic_time(MONDAY, 9)
    a, b, c = make_patient("a"), make_patient("b"), make_patient("c")
    Appointment.objects.create(doctor=doctor, patient=a, starts_at=at, status=Appointment.Status.CANCELLED)
    Appointment.objects.create(doctor=doctor, patient=b, starts_at=at)  # a cancelled row doesn't hold it

    with pytest.raises(IntegrityError), transaction.atomic():
        Appointment.objects.create(doctor=doctor, patient=c, starts_at=at)

    assert Appointment.objects.filter(starts_at=at, status=Appointment.Status.BOOKED).count() == 1


def test_constraint_error_becomes_the_taken_message(doctor, monkeypatch):
    at = clinic_time(MONDAY, 10)
    # The free-slot check always says yes, so only the constraint can refuse the second booking.
    monkeypatch.setattr(scheduling.services, "free_slots", lambda *args, **kwargs: {at})
    book(make_patient("a"), doctor, at, now=NOW)

    with pytest.raises(BookingRefused) as refused:
        book(make_patient("b"), doctor, at, now=NOW)

    assert refused.value.message == TAKEN_MSG
    assert Appointment.objects.filter(doctor=doctor, starts_at=at).count() == 1


@needs_postgres
@pytest.mark.django_db(transaction=True)
def test_one_patients_parallel_bookings_respect_the_limit(doctor, monkeypatch):
    """BOOK-003 retro: one patient's two parallel requests can't both pass the 2-appointment limit."""
    a = make_patient("a")
    book(a, doctor, clinic_time(MONDAY, 8), now=NOW)  # one upcoming already
    # Hold each request between counting and saving, so without the patient row lock both would count 1.
    real_count = booking.services.upcoming_count

    def count_then_pause(*args, **kwargs):
        n = real_count(*args, **kwargs)
        clock.sleep(0.3)
        return n

    monkeypatch.setattr(booking.services, "upcoming_count", count_then_pause)

    outcomes = book_in_parallel(
        [(a, doctor, clinic_time(MONDAY, 8, 20)), (a, doctor, clinic_time(MONDAY, 8, 40))]
    )

    assert sorted(outcomes) == sorted(["booked", LIMIT_MSG])
    assert Appointment.objects.filter(patient=a, status=Appointment.Status.BOOKED).count() == 2
