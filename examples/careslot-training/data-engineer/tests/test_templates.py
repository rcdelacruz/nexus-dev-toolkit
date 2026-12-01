"""Day 0 works: mock sign-in, a route guard, every screen, every form answered (/scaffold).

Since BOOK-003 the booking page reads doctors and free slots from the database and saves bookings, so
every test here gets a test database with the demo clinic (scheduling/fixtures/demo_clinic.json).
An empty hx-get requests the page itself and swaps it into itself, again and again (measured on the lab:
173 requests in 10 s) — none may exist.
"""

import re

import pytest
from django.core.management import call_command
from django.test import Client
from django.urls import reverse

from booking.models import Appointment


@pytest.fixture(autouse=True)
def demo_clinic(db):
    call_command("loaddata", "demo_clinic", verbosity=0)


PATIENT, DESK, DOCTOR = "patient@careslot.test", "desk@careslot.test", "dr.reyes@careslot.test"
SCREENS = {  # role → the screens it opens
    PATIENT: ("booking:book", "booking:my_appointments"),
    DESK: ("frontdesk:schedule", "booking:book"),
    DOCTOR: ("frontdesk:schedule",),
}
ALL = ("booking:book", "booking:my_appointments", "frontdesk:schedule")
EMPTY = re.compile(r"""\bhx-(get|post|put|patch|delete)\s*=\s*(""|'')""")


def signed_in(email: str) -> Client:
    c = Client(HTTP_HOST="localhost")
    r = c.post(reverse("accounts:sign_in"), {"email": email, "password": "any"})
    assert r.status_code == 302, r.status_code
    return c


def page(c: Client, name: str, **params) -> str:
    r = c.get(reverse(name), params)
    assert r.status_code == 200, (name, r.status_code)
    html = r.content.decode()
    assert not EMPTY.search(html), EMPTY.search(html).group(0)
    assert "{%" not in html and "{#" not in html  # no template syntax leaked into the page
    return html


@pytest.mark.parametrize("name", ALL)
def test_signed_out_every_screen_goes_to_sign_in(name):
    r = Client(HTTP_HOST="localhost").get(reverse(name))
    assert r.status_code == 302 and r["Location"].startswith(reverse("accounts:sign_in") + "?next=")


def test_sign_in_page_and_a_wrong_entry():
    c = Client(HTTP_HOST="localhost")
    html = page(c, "accounts:sign_in")
    assert DESK in html and "any password" in html
    r = c.post(reverse("accounts:sign_in"), {"email": "not-an-email", "password": ""})
    assert r.status_code == 200 and "Invalid email or password" in r.content.decode()


@pytest.mark.parametrize(
    "email,home", [(PATIENT, "booking:book"), (DESK, "frontdesk:schedule"), (DOCTOR, "frontdesk:schedule")]
)
def test_sign_in_goes_home_and_every_screen_of_the_role_works_and_links_the_others(email, home):
    r = Client(HTTP_HOST="localhost").post(reverse("accounts:sign_in"), {"email": email, "password": "x"})
    assert r["Location"] == reverse(home)
    c = signed_in(email)
    for name in SCREENS[email]:
        html = page(c, name)
        assert email in html and "Sign out" in html
        for other in SCREENS[email]:
            assert f'href="{reverse(other)}"' in html, (email, name, other)
    for name in set(ALL) - set(SCREENS[email]):  # another role's screen → back home, not an error
        assert c.get(reverse(name))["Location"] == reverse(home)


def test_sign_in_returns_to_the_page_asked_for():
    r = Client(HTTP_HOST="localhost").post(
        reverse("accounts:sign_in"), {"email": PATIENT, "password": "x", "next": "/my-appointments/"}
    )
    assert r["Location"] == "/my-appointments/"


def test_booking_shows_slots_and_answers_a_booking():
    c = signed_in(PATIENT)
    html = page(c, "booking:book")
    assert "Dr. Ana Reyes" in html and 'class="day"' in html
    m = re.search(r'name="day" value="([\d-]+)"', html)
    slot = re.search(r'<a class="slot" href="[^"]*slot=(\d\d:\d\d)"', page(c, "booking:book", day=m.group(1)))
    if slot:  # late in the day there may be none left today
        r = c.post(reverse("booking:book"), {"doctor": 1, "day": m.group(1), "slot": slot.group(1)})
        assert r.status_code == 200 and "Booked:" in r.content.decode()
        assert Appointment.objects.count() == 1  # saved (BOOK-003)
    r = c.post(reverse("booking:book"), {"doctor": 1, "day": m.group(1), "slot": "07:00"})
    assert r.status_code == 200 and "This slot was just taken" in r.content.decode()


def test_cancelling_needs_a_reason():
    c = signed_in(PATIENT)
    html = page(c, "booking:my_appointments")
    assert "Reminder by SMS 2 hours before" in html and "Call the front desk to cancel" in html
    r = c.post(reverse("booking:my_appointments"), {"appointment": "1", "reason": ""})
    assert r.status_code == 200 and "Reason is required" in r.content.decode()
    r = c.post(reverse("booking:my_appointments"), {"appointment": "1", "reason": "Feeling better"})
    assert r.status_code == 200 and "Cancelled:" in r.content.decode()


def test_front_desk_sees_every_doctor_and_marks_a_no_show_a_doctor_only_reads_their_own_day():
    desk = page(signed_in(DESK), "frontdesk:schedule", day="2026-12-02")
    assert all(d in desk for d in ("Dr. Reyes", "Dr. Cruz", "Dr. Ocampo")) and "Book for a patient" in desk
    form = {"day": "2026-12-02", "patient": "R. Dizon", "time": "08:40"}
    r = signed_in(DESK).post(reverse("frontdesk:schedule"), form)
    assert r.status_code == 200 and "Marked as no-show" in r.content.decode()
    doc = page(signed_in(DOCTOR), "frontdesk:schedule", day="2026-12-02")
    assert "<th>Dr. Reyes</th>" in doc and "<th>Dr. Cruz</th>" not in doc  # their own column only
    assert "Mark no-show" not in doc and "My day" in doc
    weekend = page(signed_in(DESK), "frontdesk:schedule", day="2026-12-05")
    assert "No appointments for this day" in weekend


def test_no_show_csv_and_sign_out():
    c = signed_in(DESK)
    r = c.get(reverse("frontdesk:no_show_csv"))
    assert r.status_code == 200 and r["Content-Type"] == "text/csv" and b"clinic,doctor,due" in r.content
    r = c.post(reverse("accounts:sign_out"))
    assert r.status_code == 302 and c.get(reverse("frontdesk:schedule")).status_code == 302


def test_staging_is_marked_on_every_screen_and_production_is_not(settings):
    """APP_ENVIRONMENT=staging: a badge, [Staging] in the title, noindex. Empty (production): none of them."""
    for env, marked in (("staging", True), ("", False)):
        settings.APP_ENVIRONMENT = env
        c = signed_in(DESK)
        for name in (*SCREENS[DESK], "accounts:sign_in"):
            html = c.get(reverse(name)).content.decode()
            assert ('class="env-badge"' in html) is marked, (env, name)
            assert ("<title>[Staging]" in html) is marked, (env, name)
            assert ('name="robots" content="noindex' in html) is marked, (env, name)


@pytest.mark.parametrize("on", [True, False])
def test_django_admin_only_where_switched_on(settings, on):
    """DJANGO_ADMIN (default: DEBUG) — on a developer's machine /admin/ is Django's admin login; on
    staging and production (DEBUG off) it is a 404, signed in or not."""
    import importlib

    from django.urls import clear_url_caches

    import careslot.urls

    before = settings.DJANGO_ADMIN
    settings.DJANGO_ADMIN = on
    importlib.reload(careslot.urls)
    clear_url_caches()
    try:
        r = Client(HTTP_HOST="localhost").get("/admin/")
        assert r.status_code == (302 if on else 404)
        if on:
            assert r["Location"].startswith("/admin/login/")
        assert signed_in("desk@careslot.test").get("/admin/").status_code == (302 if on else 404)
    finally:
        settings.DJANGO_ADMIN = before
        importlib.reload(careslot.urls)
        clear_url_caches()
