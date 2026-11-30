from django.urls import path

from . import views

app_name = "frontdesk"
urlpatterns = [
    path("schedule/", views.ClinicScheduleView.as_view(), name="schedule"),
    path("no-shows.csv", views.no_show_csv, name="no_show_csv"),
]
