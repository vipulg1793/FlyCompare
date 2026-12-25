from django.conf import settings
from django.db import models


class FlightTrackingLog(models.Model):
    """Stores live flight tracking and PNR search history."""

    QUERY_TYPE_CHOICES = [
        ("flight_number", "Flight Number"),
        ("pnr", "PNR Lookup"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="tracking_logs",
    )
    query_type = models.CharField(
        max_length=20, choices=QUERY_TYPE_CHOICES, default="flight_number"
    )
    flight_number = models.CharField(max_length=20, blank=True, db_index=True)
    pnr_code = models.CharField(max_length=20, blank=True, db_index=True)
    airline_name = models.CharField(max_length=120, blank=True)
    origin_code = models.CharField(max_length=4, blank=True)
    origin_name = models.CharField(max_length=200, blank=True)
    destination_code = models.CharField(max_length=4, blank=True)
    destination_name = models.CharField(max_length=200, blank=True)
    status = models.CharField(max_length=60, blank=True)
    data_source = models.CharField(max_length=30, default="demo")
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    altitude_m = models.FloatField(null=True, blank=True)
    velocity_kmh = models.FloatField(null=True, blank=True)
    heading = models.FloatField(null=True, blank=True)
    searched_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-searched_at"]

    def __str__(self) -> str:
        ident = self.flight_number or self.pnr_code
        return f"{ident} ({self.status or self.data_source})"
