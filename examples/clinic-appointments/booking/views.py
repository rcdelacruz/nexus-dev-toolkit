from django.shortcuts import render
from django.utils.decorators import method_decorator
from django.views import View

from accounts.mock_auth import PATIENT, RECEPTIONIST, role_required
from careslot import mock_data


@method_decorator(role_required(PATIENT, RECEPTIONIST), name="dispatch")
class BookAppointmentView(View):
    """DES-001 Book Appointment — Day 0: doctors, days and slots from careslot/mock_data.py; booking
    answers but saves nothing. Free slots are task BOOK-001/002, booking with the 2-appointment limit
    BOOK-003."""

    template = "booking/book_appointment.html"

    def context(self, request, params):
        doc = mock_data.doctor(params.get("doctor"))
        days = mock_data.next_weekdays(mock_data.today())
        day = mock_data.parse_day(params.get("day"))
        if day not in days:
            day = days[0]
        slots = mock_data.free_slots(doc["id"], day)
        chosen = params.get("slot", "")
        if not any(s.label == chosen and not s.taken for s in slots):
            chosen = ""
        return {
            "doctors": mock_data.DOCTORS,
            "doctor": doc,
            "days": days,
            "day": day,
            "slots": slots,
            "chosen": chosen,
            "for_patient": request.mock_user["role"] == RECEPTIONIST,
        }

    def get(self, request):
        return render(request, self.template, self.context(request, request.GET))

    def post(self, request):
        ctx = self.context(request, request.POST)
        label = request.POST.get("slot", "")
        slot = next((s for s in ctx["slots"] if s.label == label), None)
        if slot is None or slot.taken:
            ctx["error"] = "This slot was just taken — pick another one."
        else:
            ctx["booked"] = f"{ctx['day']:%a} {ctx['day'].day} {ctx['day']:%b}, {label}"
            ctx["chosen"] = ""
        return render(request, self.template, ctx)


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
