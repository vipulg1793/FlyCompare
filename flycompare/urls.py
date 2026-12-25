"""Root URL configuration for FlyCompare."""

from django.contrib import admin
from django.urls import include, path

admin.site.site_header = "FlyCompare Administration"
admin.site.site_title = "FlyCompare Admin Portal"
admin.site.index_title = "Operations, Customers & API Monitoring"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("core.urls")),
    path("accounts/", include("accounts.urls")),
    path("flights/", include("flights.urls")),
    path("tracking/", include("tracking.urls")),
]
