import csv
from datetime import timedelta

from django.http import HttpResponse
from django.shortcuts import render
from django.utils.decorators import method_decorator
from django.views import View

from accounts.mock_auth import DOCTOR, RECEPTIONIST, role_required
from careslot import mock_data


@method_decorator(role_required(RECEPTIONIST, DOCTOR), name="dispatch")
class ClinicScheduleView(View):
    """DES-002 Clinic Schedule — Day 0: the day's grid and last month's no-show report from
    careslot/mock_data.py; marking a no-show answers but saves nothing. The grid is task SCHED-001, the
    doctor's read-only day SCHED-002, the report SCHED-004/005. Receptionists see every doctor; a doctor
    sees only their own column, read-only."""

    template = "frontdesk/clinic_schedule.html"

    def context(self, request, params):
        day = mock_data.parse_day(params.get("day"))
        is_doctor = request.mock_user["role"] == DOCTOR
        doctors = [mock_data.doctor(mock_data.DEMO_DOCTOR_ID)] if is_doctor else mock_data.DOCTORS
        prev_day = next(d for d in (day - timedelta(days=i) for i in range(1, 4)) if d.weekday() < 5)
        return {
            "day": day,
            "today": mock_data.today(),
            "prev_day": prev_day,
            "next_day": mock_data.next_weekdays(day + timedelta(days=1), 1)[0],
            "doctors": doctors,
            "rows": mock_data.schedule(day, doctors),
            "report": mock_data.no_show_report(),
            "read_only": is_doctor,
        }

    def get(self, request):
        return render(request, self.template, self.context(request, request.GET))

    def post(self, request):
        ctx = self.context(request, request.POST)
        if ctx["read_only"]:
            ctx["error"] = "Doctors see their day read-only — the front desk marks no-shows."
        else:
            ctx["marked"] = f"{request.POST.get('patient', 'The patient')} at {request.POST.get('time', '')}"
        return render(request, self.template, ctx)


@role_required(RECEPTIONIST, DOCTOR)
def no_show_csv(request):
    """Last month's no-show report as CSV (Day 0: mock figures; the real report is SCHED-005)."""
    report = mock_data.no_show_report()
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="no-shows-{report["month"]:%Y-%m}.csv"'
    w = csv.writer(response)
    w.writerow(["clinic", "doctor", "due", "no_shows", "rate_percent"])
    for r in report["rows"]:
        w.writerow([r["clinic"], r["doctor"], r["due"], r["no_shows"], r["rate"]])
    w.writerow([])
    w.writerow(["cancellation_reason", "count"])
    w.writerows(report["reasons"])
    return response
