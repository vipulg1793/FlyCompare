from django.contrib import admin
from .models import Airport, ApiUsageLog


@admin.register(Airport)
class AirportAdmin(admin.ModelAdmin):
    list_display = ("iata_code", "icao_code", "name", "city", "country")
    search_fields = ("iata_code", "icao_code", "name", "city", "country")
    list_filter = ("country",)


@admin.register(ApiUsageLog)
class ApiUsageLogAdmin(admin.ModelAdmin):
    list_display = (
        "created_at",
        "provider",
        "category",
        "mode",
        "is_success",
        "status_code",
        "response_time_ms",
        "query_summary",
    )
    list_filter = ("provider", "category", "mode", "is_success", "created_at")
    search_fields = ("provider", "endpoint", "query_summary", "error_message")
    readonly_fields = (
        "provider",
        "endpoint",
        "category",
        "query_summary",
        "status_code",
        "response_time_ms",
        "is_success",
        "mode",
        "error_message",
        "user",
        "created_at",
    )
