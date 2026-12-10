from django.conf import settings
from django.db import models


class Appointment(models.Model):
    """One booked visit. The database refuses a double booking: `appt_one_booking_per_slot` (FR-BOOK-003)."""

    class Status(models.TextChoices):
        BOOKED = "booked"
        CANCELLED = "cancelled"

    doctor = models.ForeignKey("scheduling.Doctor", on_delete=models.PROTECT, related_name="appointments")
    patient = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="appointments"
    )
    starts_at = models.DateTimeField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.BOOKED)
    visit_reason = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["starts_at"]
        # NFR-001: free slots read one doctor-day of appointments with this index (task BOOK-001).
        indexes = [models.Index(fields=["doctor", "starts_at"], name="appt_doctor_starts_idx")]
        # FR-BOOK-003, ADR-CARESLOT-E001-002: one booked appointment per doctor and slot start, so two
        # simultaneous bookings can't both succeed. Cancelled rows don't hold the slot (AC-010).
        constraints = [
            models.UniqueConstraint(
                fields=["doctor", "starts_at"],
                condition=models.Q(status="booked"),
                name="appt_one_booking_per_slot",
            )
        ]

    def __str__(self) -> str:
        return f"{self.doctor} · {self.starts_at:%Y-%m-%d %H:%M} · {self.status}"
