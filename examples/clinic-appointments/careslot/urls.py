from django.conf import settings
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("", include("booking.urls")),
    path("accounts/", include("accounts.urls")),
    path("frontdesk/", include("frontdesk.urls")),
]
if settings.DJANGO_ADMIN:  # off on staging and production — see settings.py
    urlpatterns.append(path("admin/", admin.site.urls))
