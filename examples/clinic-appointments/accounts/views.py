from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views import View

from . import mock_auth

DEMO_ACCOUNTS = [
    ("patient@careslot.test", "Patient"),
    ("desk@careslot.test", "Front desk"),
    ("dr.reyes@careslot.test", "Doctor"),
]


class SignInView(View):
    """DES-004 Sign In — Day 0 mock sign-in (accounts/mock_auth.py): any password; the email picks the role.
    Task SCHED-003 replaces it with Django auth and the lockout (FR-AUTH-001)."""

    template = "accounts/sign_in.html"

    def get(self, request):
        return render(
            request, self.template, {"next": request.GET.get("next", ""), "demo_accounts": DEMO_ACCOUNTS}
        )

    def post(self, request):
        email, password = request.POST.get("email", "").strip(), request.POST.get("password", "")
        nxt = request.POST.get("next", "")
        if "@" not in email or not password:
            return render(
                request,
                self.template,
                {
                    "email": email,
                    "next": nxt,
                    "demo_accounts": DEMO_ACCOUNTS,
                    "error": "Invalid email or password",
                },
            )
        home = reverse(mock_auth.HOME[mock_auth.role_for(email)])
        ok = url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()}) and nxt.startswith("/")
        response = redirect(nxt if ok else home)
        mock_auth.sign_in(response, request, email)
        return response


class SignOutView(View):
    def post(self, request):
        response = redirect("accounts:sign_in")
        mock_auth.sign_out(response)
        return response
