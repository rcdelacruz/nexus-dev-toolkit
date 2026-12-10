from django.conf import settings
from django.contrib import admin
from django.contrib.staticfiles.urls import staticfiles_urlpatterns
from django.http import HttpResponse
from django.urls import include, path


def healthz(request):
    """Liveness for the Docker HEALTHCHECK: the process answers, no database needed. Readiness (database and
    Redis reachable) is /readyz, task PLAT-001."""
    return HttpResponse("ok", content_type="text/plain")


urlpatterns = [
    path("healthz", healthz, name="healthz"),
    path("", include("booking.urls")),
    path("accounts/", include("accounts.urls")),
    path("frontdesk/", include("frontdesk.urls")),
]
if settings.DJANGO_ADMIN:  # off on staging and production — see settings.py
    urlpatterns.append(path("admin/", admin.site.urls))
# `docker compose up` runs gunicorn, which serves no static files: with DEBUG on, Django does (an empty list
# with DEBUG off — serving them on staging and production is PLAT-001's).
urlpatterns += staticfiles_urlpatterns()
