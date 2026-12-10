"""Day 0 mock sign-in (/scaffold: "Auth = mock only"). Task SCHED-003 replaces it with Django auth.

Signing in accepts any password and sets two cookies — the role and the email — for 8 hours; no
credentials are checked and nothing is stored. The role comes from the email: desk…@ → receptionist,
dr.…@ or doctor…@ → doctor, anything else → patient. MockAuthMiddleware sends every request without the
cookie to the sign-in page; role_required() keeps each screen to the roles that use it.
"""

from __future__ import annotations

from functools import wraps

from django.contrib.auth import get_user_model
from django.shortcuts import redirect
from django.urls import reverse

ROLE_COOKIE = "mock-role"
EMAIL_COOKIE = "mock-email"
MAX_AGE = 8 * 60 * 60
PATIENT, RECEPTIONIST, DOCTOR = "patient", "receptionist", "doctor"
ROLE_LABELS = {PATIENT: "Patient", RECEPTIONIST: "Front desk", DOCTOR: "Doctor"}
HOME = {PATIENT: "booking:book", RECEPTIONIST: "frontdesk:schedule", DOCTOR: "frontdesk:schedule"}
# Reachable without signing in: the sign-in page, static files, the health checks (/healthz at Day 0,
# /readyz from task PLAT-001), and Django admin (its own login) where it is switched on (DJANGO_ADMIN);
# where it is off, /admin/ is a 404.
OPEN = ("/accounts/sign-in/", "/static/", "/healthz", "/readyz", "/admin/", "/favicon.ico")


def role_for(email: str) -> str:
    local = email.strip().lower().split("@")[0]
    if local.startswith("desk"):
        return RECEPTIONIST
    if local.startswith(("dr.", "dr-", "doctor")):
        return DOCTOR
    return PATIENT


def current_user(request) -> dict | None:
    role, email = request.COOKIES.get(ROLE_COOKIE), request.COOKIES.get(EMAIL_COOKIE)
    if role in ROLE_LABELS and email:
        return {"email": email, "role": role, "role_label": ROLE_LABELS[role]}
    return None


def sign_in(response, request, email: str) -> None:
    for name, value in ((ROLE_COOKIE, role_for(email)), (EMAIL_COOKIE, email.strip())):
        response.set_cookie(
            name, value, max_age=MAX_AGE, httponly=True, samesite="Lax", secure=request.is_secure()
        )


def patient_user(request):
    """The signed-in mock patient as a real accounts.User, created on first use, so bookings have a patient
    row (BOOK-003). SCHED-003 replaces this with request.user."""
    User = get_user_model()
    email = request.mock_user["email"]
    user, _ = User.objects.get_or_create(username=email, defaults={"email": email, "role": User.Role.PATIENT})
    return user


def sign_out(response) -> None:
    response.delete_cookie(ROLE_COOKIE)
    response.delete_cookie(EMAIL_COOKIE)


class MockAuthMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.mock_user = current_user(request)
        if request.mock_user is None and not request.path.startswith(OPEN):
            return redirect(f"{reverse('accounts:sign_in')}?next={request.path}")
        return self.get_response(request)


def role_required(*roles: str):
    """A screen for other roles sends the user to their own home screen instead of an error page."""

    def decorator(view):
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            user = request.mock_user
            if user is None or user["role"] not in roles:
                return redirect(HOME[user["role"]] if user else "accounts:sign_in")
            return view(request, *args, **kwargs)

        return wrapped

    return decorator
