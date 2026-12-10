# The old booking program — export notes (Ben, clinic IT) — made up

Sample export taken on **20/11/2026 at 14:05**, all three clinics. The real one will be taken the evening before
launch, after the program is stopped. Every name, number and appointment in these files is invented.

| File | What it is |
|---|---|
| `doctors.csv` | DOC_CODE, DOC_NAME, CLINIC, ACTIVE (Y/N) |
| `patients.csv` | PAT_NO, LAST_NAME, FIRST_NAME, BIRTHDATE, MOBILE, CLINIC_REG (where they registered), CREATED |
| `appointments.csv` | APPT_NO, PAT_NO, DOC_CODE, APPT_DATE, APPT_TIME, REASON, STATUS, BOOKED_ON — from the export day on |

What I know about the data:

- Dates are DD/MM/YYYY, times like `9:20 AM`, clinic time (Manila). No time zone in the file.
- STATUS: `B` booked, `C` cancelled, `A` arrived (the desk marks it when the patient is at the counter). There is no
  "didn't come" status.
- APPT_NO and PAT_NO only go up: a higher number was entered later.
- MOBILE is typed by the front desk, any way they like. Some patients only gave a landline, some nothing.
- Patients register again when they go to another clinic, so some people are in `patients.csv` twice.
- The program doesn't stop two bookings in the same slot — that's the double bookings.
- Doctors' hours aren't in the program. Lina: every doctor works 8:00–12:00 and 13:00–17:00, Monday to Friday,
  20-minute slots.

The program runs on our server in the clinic; the files are exported there. Real exports stay in the clinic's
region (Mark's rule) — this sample is made up, so it's fine to use anywhere.
