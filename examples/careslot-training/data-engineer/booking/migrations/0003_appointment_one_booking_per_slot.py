# BOOK-004 — FR-BOOK-003, ADR-CARESLOT-E001-002: the database refuses a second booked appointment for the
# same doctor and slot start. On PostgreSQL this is a partial unique index (WHERE status = 'booked').
# Reverse: RemoveConstraint (Django derives it).

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("booking", "0002_appointment_doctor_starts_idx"),
    ]

    operations = [
        migrations.AddConstraint(
            model_name="appointment",
            constraint=models.UniqueConstraint(
                condition=models.Q(("status", "booked")),
                fields=("doctor", "starts_at"),
                name="appt_one_booking_per_slot",
            ),
        ),
    ]
