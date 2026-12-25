from django.contrib import admin
from .models import (
    BookingClick,
    FlightItinerary,
    FlightOffer,
    FlightSearch,
    ProviderBookingOffer,
    RecentlyViewedFlight,
    SavedComparison,
)


class ProviderBookingOfferInline(admin.TabularInline):
    model = ProviderBookingOffer
    extra = 0
    fields = (
        "source_api",
        "provider_name",
        "total_price",
        "currency",
        "price_status",
        "is_cheapest",
        "checked_at",
    )
    readonly_fields = fields


@admin.register(FlightSearch)
class FlightSearchAdmin(admin.ModelAdmin):
    list_display = (
        "created_at",
        "user",
        "origin_code",
        "destination_code",
        "trip_type",
        "departure_date",
        "return_date",
        "travel_class",
        "total_passengers",
        "cheapest_price",
        "results_count",
    )
    list_filter = ("trip_type", "travel_class", "origin_code", "destination_code", "created_at")
    search_fields = ("origin_code", "destination_code", "user__username")


@admin.register(FlightItinerary)
class FlightItineraryAdmin(admin.ModelAdmin):
    list_display = (
        "airline_name",
        "flight_number",
        "origin_code",
        "destination_code",
        "departure_time",
        "stops",
        "indicative_price",
        "currency",
        "source_apis",
        "last_price_check_at",
    )
    list_filter = ("airline_name", "stops", "cabin_class", "origin_code", "destination_code")
    search_fields = ("flight_number", "airline_name", "origin_code", "destination_code", "itinerary_signature")
    inlines = [ProviderBookingOfferInline]


@admin.register(ProviderBookingOffer)
class ProviderBookingOfferAdmin(admin.ModelAdmin):
    list_display = (
        "provider_name",
        "source_api",
        "itinerary",
        "total_price",
        "currency",
        "price_status",
        "is_cheapest",
        "checked_at",
    )
    list_filter = ("source_api", "provider_name", "price_status", "is_cheapest")
    search_fields = ("provider_name", "itinerary__flight_number", "fare_name")


@admin.register(BookingClick)
class BookingClickAdmin(admin.ModelAdmin):
    list_display = (
        "clicked_at",
        "user",
        "provider_name",
        "source_api",
        "airline_name",
        "flight_number",
        "origin_code",
        "destination_code",
        "price",
        "currency",
    )
    list_filter = ("provider_name", "source_api", "airline_name", "clicked_at")
    search_fields = ("flight_number", "airline_name", "provider_name", "user__username")


@admin.register(FlightOffer)
class FlightOfferAdmin(admin.ModelAdmin):
    list_display = ("provider_name", "airline_name", "flight_number", "price", "currency", "is_cheapest")


@admin.register(RecentlyViewedFlight)
class RecentlyViewedFlightAdmin(admin.ModelAdmin):
    list_display = ("user", "itinerary", "viewed_at")


@admin.register(SavedComparison)
class SavedComparisonAdmin(admin.ModelAdmin):
    list_display = ("user", "itinerary", "saved_at")
