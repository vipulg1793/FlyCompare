from django.urls import path
from . import views

app_name = "core"

urlpatterns = [
    path("", views.home_view, name="home"),
    path("api/airports/", views.airport_autocomplete_api, name="airport_autocomplete"),
    path("admin-monitor/", views.admin_monitor_view, name="admin_monitor"),
    path("admin-monitor/export/<str:dataset>.csv", views.powerbi_export_csv, name="powerbi_export_csv"),
    path("api/powerbi/<str:dataset>/", views.powerbi_live_feed, name="powerbi_live_feed"),
]
