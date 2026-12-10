"""Scheduling business rules: free slots from doctors' weekly working hours (FR-BOOK-001)."""

from datetime import date, datetime, time, timedelta

from django.utils import timezone

from booking.services import booked_starts
from scheduling.models import WorkingHours

SLOT_MINUTES = 20
DAYS_AHEAD = 30  # today and the next 29 days


def free_slots(doctor, day: date, *, now: datetime | None = None) -> list[datetime]:
    """The doctor's free slot start times on `day`, in the clinic's time zone, sorted (AC-003).

    Slots run in 20-minute steps inside each working-hours block and must end by the block's end.
    Booked slots and slots that have already started are left out. Outside today … today + 29 days
    there are none. Two queries: working hours, and one indexed appointment query (NFR-001).
    """
    tz = timezone.get_current_timezone()
    now = timezone.localtime(now) if now else timezone.localtime()
    today = now.date()
    if day < today or day >= today + timedelta(days=DAYS_AHEAD):
        return []

    step = timedelta(minutes=SLOT_MINUTES)
    candidates = []
    for block in WorkingHours.objects.filter(doctor=doctor, weekday=day.weekday()).order_by("start"):
        at = datetime.combine(day, block.start, tzinfo=tz)
        end = datetime.combine(day, block.end, tzinfo=tz)
        while at + step <= end:
            candidates.append(at)
            at += step
    if not candidates:
        return []

    day_start = datetime.combine(day, time.min, tzinfo=tz)
    taken = booked_starts(doctor, day_start, day_start + timedelta(days=1))
    return sorted(at for at in candidates if at > now and at not in taken)
