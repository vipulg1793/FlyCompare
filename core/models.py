from django.conf import settings
from django.db import models


class Airport(models.Model):
    """Reference airport table supporting code/name autocomplete and Leaflet coordinates."""

    iata_code = models.CharField(max_length=3, unique=True, db_index=True)
    icao_code = models.CharField(max_length=4, blank=True, db_index=True)
    name = models.CharField(max_length=200, db_index=True)
    city = models.CharField(max_length=120, db_index=True)
    country = models.CharField(max_length=120)
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    timezone = models.CharField(max_length=64, blank=True)

    class Meta:
        ordering = ["iata_code"]

    def __str__(self) -> str:
        return f"{self.city} - {self.name} ({self.iata_code})"


class ApiUsageLog(models.Model):
    """Tracks external API calls, latency, demo fallbacks, and errors for admin monitoring."""

    CATEGORY_CHOICES = [
        ("search", "Flight Search"),
        ("tracking", "Flight Tracking"),
        ("airport", "Airport Lookup"),
        ("pnr", "PNR Lookup"),
    ]
    MODE_CHOICES = [
        ("live", "Live API"),
        ("demo", "Demo / Fallback"),
    ]

    provider = models.CharField(max_length=60, db_index=True)
    endpoint = models.CharField(max_length=255)
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, default="search")
    query_summary = models.CharField(max_length=255, blank=True)
    status_code = models.IntegerField(null=True, blank=True)
    response_time_ms = models.PositiveIntegerField(default=0)
    is_success = models.BooleanField(default=True, db_index=True)
    mode = models.CharField(max_length=10, choices=MODE_CHOICES, default="live")
    error_message = models.TextField(blank=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="api_logs",
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        state = "OK" if self.is_success else "ERR"
        return f"[{state}] {self.provider} ({self.mode}) - {self.query_summary}"
