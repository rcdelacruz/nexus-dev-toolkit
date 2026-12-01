"""Booking business rules. Other apps read appointments through these functions, not raw queries."""

from datetime import datetime

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.utils import timezone

from booking.models import Appointment

MAX_UPCOMING = 2  # BR-002 / FR-BOOK-002
# Message texts from the DES-001 frame (PRD AC-006, AC-007).
LIMIT_MSG = "You already have 2 upcoming appointments."
TAKEN_MSG = "This slot was just taken — pick another one."


class BookingRefused(Exception):
    """A booking that must not be saved; `message` is shown to the patient as is."""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


def booked_starts(doctor, day_start: datetime, day_end: datetime) -> set[datetime]:
    """Start times of the doctor's booked appointments in [day_start, day_end).

    One query on the (doctor, starts_at) index (NFR-001). Cancelled appointments don't hold a slot.
    """
    return set(
        Appointment.objects.filter(
            doctor=doctor,
            status=Appointment.Status.BOOKED,
            starts_at__gte=day_start,
            starts_at__lt=day_end,
        ).values_list("starts_at", flat=True)
    )


def upcoming_count(patient, *, now: datetime | None = None) -> int:
    """The patient's booked appointments that haven't started yet (cancelled and past ones don't count)."""
    now = now or timezone.now()
    return Appointment.objects.filter(
        patient=patient, status=Appointment.Status.BOOKED, starts_at__gt=now
    ).count()


def book(patient, doctor, starts_at: datetime, *, now: datetime | None = None) -> Appointment:
    """Book `starts_at` with `doctor` for `patient` (US-003), or raise BookingRefused.

    Refuses a third future appointment (FR-BOOK-002, AC-006) and any time that isn't one of the doctor's
    free slots right now. The free-slot check validates the input; that two patients can never hold the
    same slot is the database constraint's job (FR-BOOK-003, ADR-CARESLOT-E001-002): when a parallel
    booking wins the race, the insert fails on `appt_one_booking_per_slot` and the loser gets TAKEN_MSG
    (AC-007).
    """
    # scheduling.services imports this module, so this import can't sit at the top.
    from scheduling.services import free_slots

    now = timezone.localtime(now) if now else timezone.localtime()
    try:
        with transaction.atomic():
            # One patient's parallel requests queue here, so both can't pass the count (PostgreSQL row lock).
            get_user_model().objects.select_for_update().filter(pk=patient.pk).first()
            if upcoming_count(patient, now=now) >= MAX_UPCOMING:
                raise BookingRefused(LIMIT_MSG)
            day = timezone.localtime(starts_at).date()
            if starts_at not in free_slots(doctor, day, now=now):
                raise BookingRefused(TAKEN_MSG)
            return Appointment.objects.create(patient=patient, doctor=doctor, starts_at=starts_at)
    except IntegrityError:
        # Caught outside atomic(): the transaction (or savepoint) is rolled back and the connection usable.
        # Only the slot constraint means "taken"; any other integrity error is a bug and goes up as is.
        if Appointment.objects.filter(
            doctor=doctor, starts_at=starts_at, status=Appointment.Status.BOOKED
        ).exists():
            raise BookingRefused(TAKEN_MSG) from None
        raise
