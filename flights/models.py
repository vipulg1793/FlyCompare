from django.conf import settings
from django.db import models


class FlightSearch(models.Model):
    """Persists every flight search query and summary metrics for history & Power BI."""

    TRIP_CHOICES = [
        ("one_way", "One Way"),
        ("round_trip", "Round Trip"),
    ]
    CABIN_CHOICES = [
        ("economy", "Economy"),
        ("premium_economy", "Premium Economy"),
        ("business", "Business"),
        ("first", "First Class"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="flight_searches",
    )
    session_key = models.CharField(max_length=64, blank=True, db_index=True)
    trip_type = models.CharField(max_length=15, choices=TRIP_CHOICES, default="one_way")
    origin_code = models.CharField(max_length=3, db_index=True)
    origin_name = models.CharField(max_length=200, blank=True)
    destination_code = models.CharField(max_length=3, db_index=True)
    destination_name = models.CharField(max_length=200, blank=True)
    departure_date = models.DateField(db_index=True)
    return_date = models.DateField(null=True, blank=True)
    adults = models.PositiveSmallIntegerField(default=1)
    children = models.PositiveSmallIntegerField(default=0)
    infants = models.PositiveSmallIntegerField(default=0)
    travel_class = models.CharField(max_length=20, choices=CABIN_CHOICES, default="economy")
    cheapest_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    currency = models.CharField(max_length=3, default="INR")
    results_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name_plural = "Flight Searches"

    @property
    def total_passengers(self) -> int:
        return self.adults + self.children + self.infants

    def __str__(self) -> str:
        return f"{self.origin_code} -> {self.destination_code} ({self.departure_date})"


class FlightItinerary(models.Model):
    """
    Represents a unique flight option returned during Step 1 search (deduplicated across APIs).
    Clicking 'Compare Price' on this itinerary fetches provider-level booking offers.
    """

    search = models.ForeignKey(
        FlightSearch,
        on_delete=models.CASCADE,
        related_name="itineraries",
    )
    itinerary_signature = models.CharField(max_length=255, db_index=True)
    airline_name = models.CharField(max_length=120, db_index=True)
    airline_code = models.CharField(max_length=10, blank=True)
    flight_number = models.CharField(max_length=40)
    origin_code = models.CharField(max_length=3)
    destination_code = models.CharField(max_length=3)
    departure_time = models.CharField(max_length=40)
    arrival_time = models.CharField(max_length=40)
    duration_minutes = models.PositiveIntegerField(default=0)
    stops = models.PositiveSmallIntegerField(default=0)
    stopover_airports = models.CharField(max_length=120, blank=True)
    return_flight_number = models.CharField(max_length=40, blank=True)
    return_departure_time = models.CharField(max_length=40, blank=True)
    return_arrival_time = models.CharField(max_length=40, blank=True)
    return_duration_minutes = models.PositiveIntegerField(default=0)
    return_stops = models.PositiveSmallIntegerField(default=0)
    return_stopover_airports = models.CharField(max_length=120, blank=True)
    segments_json = models.JSONField(default=list, blank=True)
    baggage_info = models.CharField(max_length=200, blank=True)
    cabin_class = models.CharField(
        max_length=20,
        choices=FlightSearch.CABIN_CHOICES,
        default="economy",
    )
    indicative_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    currency = models.CharField(max_length=3, default="INR")
    source_apis = models.CharField(max_length=120, blank=True)
    ignav_id = models.CharField(max_length=255, blank=True)
    ktemia_token = models.CharField(max_length=255, blank=True)
    ktemia_result_id = models.CharField(max_length=255, blank=True)
    octotrip_ref = models.CharField(max_length=255, blank=True)
    octotrip_booking_url = models.URLField(max_length=1000, blank=True)
    provider_token = models.TextField(blank=True)
    last_price_check_at = models.DateTimeField(null=True, blank=True)
    is_demo = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["indicative_price", "duration_minutes", "id"]
        verbose_name_plural = "Flight Itineraries"

    @property
    def formatted_duration(self) -> str:
        hours, minutes = divmod(self.duration_minutes, 60)
        return f"{hours}h {minutes:02d}m"

    @property
    def formatted_return_duration(self) -> str:
        if not self.return_duration_minutes:
            return ""
        hours, minutes = divmod(self.return_duration_minutes, 60)
        return f"{hours}h {minutes:02d}m"

    @property
    def stops_label(self) -> str:
        if self.stops == 0:
            return "Non-stop"
        suffix = f" (Via {self.stopover_airports})" if self.stopover_airports else ""
        return f"{self.stops} stop{'s' if self.stops > 1 else ''}{suffix}"

    @property
    def return_stops_label(self) -> str:
        if self.return_stops == 0:
            return "Non-stop"
        suffix = f" (Via {self.return_stopover_airports})" if self.return_stopover_airports else ""
        return f"{self.return_stops} stop{'s' if self.return_stops > 1 else ''}{suffix}"

    @property
    def airline_logo_url(self) -> str:
        code = (self.airline_code or "").strip().upper()
        if len(code) == 2 and code.isalnum():
            return f"https://images.kiwi.com/airlines/64/{code}.png"
        return ""

    def __str__(self) -> str:
        return f"{self.airline_name} {self.flight_number} ({self.origin_code}->{self.destination_code})"


class ProviderBookingOffer(models.Model):
    """
    Stores booking-provider prices for ONE specific FlightItinerary after 'Compare Price' is clicked.
    """

    itinerary = models.ForeignKey(
        FlightItinerary,
        on_delete=models.CASCADE,
        related_name="provider_offers",
    )
    source_api = models.CharField(max_length=40, db_index=True)
    provider_name = models.CharField(max_length=120, db_index=True)
    provider_type = models.CharField(max_length=30, blank=True)  # airline | third_party
    fare_name = models.CharField(max_length=120, blank=True)
    taxes_and_fees = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    total_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True, db_index=True)
    currency = models.CharField(max_length=3, default="INR")
    price_status = models.CharField(max_length=30, default="verified")  # verified | unverified | unavailable
    baggage_info = models.CharField(max_length=200, blank=True)
    booking_url = models.URLField(max_length=1200, blank=True)
    specificity = models.CharField(max_length=30, blank=True)  # exact_flight | search_results
    is_cheapest = models.BooleanField(default=False, db_index=True)
    is_cached = models.BooleanField(default=False)
    is_demo = models.BooleanField(default=False)
    checked_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["total_price", "provider_name"]

    @property
    def logo_url(self) -> str:
        from flights.services.booking_sites import get_provider_logo_url
        return get_provider_logo_url(self.provider_name)

    def __str__(self) -> str:
        price_str = f"{self.currency} {self.total_price}" if self.total_price is not None else "Price unavailable"
        return f"{self.provider_name} ({self.source_api}): {price_str}"


class FlightOffer(models.Model):
    """Legacy comparison offer model retained for backwards compatibility and historical records."""

    search = models.ForeignKey(
        FlightSearch,
        on_delete=models.CASCADE,
        related_name="offers",
    )
    provider_name = models.CharField(max_length=50, db_index=True)
    airline_name = models.CharField(max_length=120, db_index=True)
    airline_code = models.CharField(max_length=10, blank=True)
    flight_number = models.CharField(max_length=20)
    origin_code = models.CharField(max_length=3)
    destination_code = models.CharField(max_length=3)
    departure_time = models.CharField(max_length=32)
    arrival_time = models.CharField(max_length=32)
    duration_minutes = models.PositiveIntegerField(default=0)
    stops = models.PositiveSmallIntegerField(default=0)
    stopover_airports = models.CharField(max_length=120, blank=True)
    return_flight_number = models.CharField(max_length=20, blank=True)
    return_departure_time = models.CharField(max_length=32, blank=True)
    return_arrival_time = models.CharField(max_length=32, blank=True)
    return_duration_minutes = models.PositiveIntegerField(default=0)
    return_stops = models.PositiveSmallIntegerField(default=0)
    baggage_info = models.CharField(max_length=180, blank=True)
    cabin_class = models.CharField(
        max_length=20,
        choices=FlightSearch.CABIN_CHOICES,
        default="economy",
    )
    price = models.DecimalField(max_digits=12, decimal_places=2, db_index=True)
    currency = models.CharField(max_length=3, default="INR")
    booking_url = models.URLField(max_length=1000)
    is_cheapest = models.BooleanField(default=False, db_index=True)
    is_demo = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["price", "duration_minutes"]

    def __str__(self) -> str:
        return f"{self.airline_name} {self.flight_number} - {self.provider_name} ({self.currency} {self.price})"


class BookingClick(models.Model):
    """Records customer 'Book Now' redirections to booking providers."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="booking_clicks",
    )
    search = models.ForeignKey(
        FlightSearch,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="booking_clicks",
    )
    itinerary = models.ForeignKey(
        FlightItinerary,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="booking_clicks",
    )
    provider_offer = models.ForeignKey(
        ProviderBookingOffer,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="booking_clicks",
    )
    offer = models.ForeignKey(
        FlightOffer,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="booking_clicks",
    )
    airline_name = models.CharField(max_length=120)
    flight_number = models.CharField(max_length=40)
    provider_name = models.CharField(max_length=120, db_index=True)
    source_api = models.CharField(max_length=40, blank=True)
    origin_code = models.CharField(max_length=3)
    destination_code = models.CharField(max_length=3)
    price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    currency = models.CharField(max_length=3, default="INR")
    booking_url = models.URLField(max_length=1200)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=300, blank=True)
    clicked_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-clicked_at"]

    def __str__(self) -> str:
        return f"{self.provider_name}: {self.airline_name} {self.flight_number}"


class RecentlyViewedFlight(models.Model):
    """Tracks flights a customer clicked 'Compare Price' on for their dashboard."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="recently_viewed_flights",
    )
    session_key = models.CharField(max_length=64, blank=True, db_index=True)
    itinerary = models.ForeignKey(
        FlightItinerary,
        on_delete=models.CASCADE,
        related_name="views",
    )
    viewed_at = models.DateTimeField(auto_now=True, db_index=True)

    class Meta:
        ordering = ["-viewed_at"]


class SavedComparison(models.Model):
    """Stores customer-bookmarked flight comparisons."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="saved_comparisons",
    )
    itinerary = models.ForeignKey(
        FlightItinerary,
        on_delete=models.CASCADE,
        related_name="saved_by",
    )
    notes = models.CharField(max_length=255, blank=True)
    saved_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-saved_at"]
        unique_together = ("user", "itinerary")
