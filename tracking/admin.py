from django.contrib import admin
from .models import FlightTrackingLog


@admin.register(FlightTrackingLog)
class FlightTrackingLogAdmin(admin.ModelAdmin):
    list_display = (
        "searched_at",
        "user",
        "query_type",
        "flight_number",
        "pnr_code",
        "airline_name",
        "origin_code",
        "destination_code",
        "status",
        "data_source",
    )
    list_filter = ("query_type", "data_source", "status", "searched_at")
    search_fields = ("flight_number", "pnr_code", "airline_name", "origin_code", "destination_code")
