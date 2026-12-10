"""Day 0 smoke tests: settings load, every screen route resolves to its template, the health check answers."""

from django.test import Client
from django.urls import resolve, reverse


def test_every_screen_has_a_route():
    for name in ("booking:book", "booking:my_appointments", "frontdesk:schedule", "accounts:sign_in"):
        assert resolve(reverse(name))
    # The Docker HEALTHCHECK's URL: open without signing in, and no database (this test has no db access).
    response = Client().get(reverse("healthz"))
    assert response.status_code == 200 and response.content == b"ok"
