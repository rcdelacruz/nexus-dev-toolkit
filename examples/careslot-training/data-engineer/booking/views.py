from datetime import datetime, time

from django.http import HttpResponseForbidden
from django.shortcuts import render
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views import View

from accounts.mock_auth import PATIENT, RECEPTIONIST, patient_user, role_required
from booking.services import TAKEN_MSG, BookingRefused, book
from careslot import mock_data
from scheduling.models import Doctor
from scheduling.services import free_slots


def _card(doctor: Doctor) -> dict:
    """What the doctor picker shows (DES-001)."""
    words = doctor.name.removeprefix("Dr.").split()
    return {
        "id": doctor.pk,
        "name": doctor.name,
        "clinic": doctor.clinic,
        "initials": "".join(w[0] for w in words[:2]).upper(),
    }


def _doctor(value) -> Doctor | None:
    try:
        return Doctor.objects.filter(pk=int(value)).first()
    except (TypeError, ValueError):
        return None


@method_decorator(role_required(PATIENT, RECEPTIONIST), name="dispatch")
class BookAppointmentView(View):
    """DES-001 Book Appointment — doctors from the database, free slots from scheduling.services.free_slots,
    booking through booking.services.book with the 2-appointment limit (BOOK-003). A booking posted by htmx
    gets the #slots fragment back; BOOK-002 adds the slots fragment's own GET route. Receptionists can
    open the page but not book until SCHED-001 adds the patient picker."""

    template = "booking/book_appointment.html"
    fragment = "booking/_slots.html"

    def context(self, request, params):
        doctors = list(Doctor.objects.order_by("pk"))
        doc = _doctor(params.get("doctor")) or (doctors[0] if doctors else None)
        days = mock_data.next_weekdays(mock_data.today())
        day = mock_data.parse_day(params.get("day"))
        if day not in days:
            day = days[0]
        labels = [f"{timezone.localtime(at):%H:%M}" for at in free_slots(doc, day)] if doc else []
        chosen = params.get("slot", "")
        if chosen not in labels:
            chosen = ""
        return {
            "doctors": [_card(d) for d in doctors],
            "doctor": _card(doc) if doc else None,
            "days": days,
            "day": day,
            "slots": [{"label": label, "taken": False} for label in labels],
            "chosen": chosen,
            "for_patient": request.mock_user["role"] == RECEPTIONIST,
        }

    def get(self, request):
        return render(request, self.template, self.context(request, request.GET))

    def post(self, request):
        if request.mock_user["role"] != PATIENT:
            return HttpResponseForbidden()
        doctor = _doctor(request.POST.get("doctor"))
        day = mock_data.parse_day(request.POST.get("day"))
        label = request.POST.get("slot", "")
        result = {}
        try:
            if doctor is None:
                raise BookingRefused(TAKEN_MSG)
            starts_at = datetime.combine(
                day, time.fromisoformat(label), tzinfo=timezone.get_current_timezone()
            )
            book(patient_user(request), doctor, starts_at)
            result["booked"] = f"{day:%a} {day.day} {day:%b}, {label}"
        except BookingRefused as refused:
            result["error"] = refused.message
        except ValueError:  # not a HH:MM time
            result["error"] = TAKEN_MSG
        ctx = {**self.context(request, request.POST), **result}
        if "booked" in result:
            ctx["chosen"] = ""
        template = self.fragment if request.headers.get("HX-Request") else self.template
        return render(request, template, ctx)


@method_decorator(role_required(PATIENT), name="dispatch")
class MyAppointmentsView(View):
    """DES-003 My Appointments — Day 0: the demo patient's visits from careslot/mock_data.py;
    cancelling answers but saves nothing. Listing and cancelling are task BOOK-005, the required reason
    BOOK-006 (FR-BOOK-004)."""

    template = "booking/my_appointments.html"

    def render_page(self, request, **extra):
        ctx = {"appointments": mock_data.my_appointments(), "reasons": mock_data.CANCEL_REASONS, **extra}
        return render(request, self.template, ctx)

    def get(self, request):
        return self.render_page(request)

    def post(self, request):
        appt_id, reason = request.POST.get("appointment", ""), request.POST.get("reason", "")
        if reason not in mock_data.CANCEL_REASONS:
            return self.render_page(request, error_for=appt_id)
        appt = next((a for a in mock_data.my_appointments() if str(a.id) == appt_id), None)
        when = (
            f"{appt.starts_at:%a} {appt.starts_at.day} {appt.starts_at:%b}, {appt.starts_at:%H:%M}"
            if appt
            else ""
        )
        return self.render_page(request, cancelled=when, cancelled_reason=reason)
