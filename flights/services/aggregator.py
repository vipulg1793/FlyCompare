import logging
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse

from django.db import transaction
from django.utils import timezone

from core.services import log_api_usage
from flights.models import FlightItinerary, FlightSearch, ProviderBookingOffer
from .aviationstack_routes import search_aviationstack_route_flights
from .base import (
    FlightSearchQuery,
    NormalizedBookingOffer,
    NormalizedItinerary,
    ProviderComparisonResult,
    ProviderFetchResult,
)
from .booking_sites import normalize_booking_provider_name
from .currency import convert_amount
from .duffel import fetch_duffel_offer_details, search_duffel_itineraries
from .ignav import fetch_ignav_booking_offers, search_ignav_itineraries
from .ktemia import fetch_ktemia_booking_offers, search_ktemia_itineraries
from .serpapi_flights import fetch_serpapi_booking_offers, search_serpapi_itineraries

logger = logging.getLogger("flights.aggregator")


def _merge_itineraries(items: list[NormalizedItinerary]) -> list[NormalizedItinerary]:
    """Deduplicate identical flight itineraries across authorised flight data sources."""
    merged: dict[str, NormalizedItinerary] = {}
    for item in items:
        sig = item.itinerary_signature
        if sig not in merged:
            merged[sig] = item
            continue

        existing = merged[sig]
        sources = {s.strip() for s in existing.source_api.split(",") if s.strip()}
        if item.source_api:
            sources.add(item.source_api)
        existing.source_api = ", ".join(sorted(sources))

        if item.provider_token and not existing.provider_token:
            existing.provider_token = item.provider_token
        if not existing.baggage_info and item.baggage_info:
            existing.baggage_info = item.baggage_info
        if item.duration_minutes and not existing.duration_minutes:
            existing.duration_minutes = item.duration_minutes
        if item.indicative_price is not None:
            if existing.indicative_price is None or item.indicative_price < existing.indicative_price:
                existing.indicative_price = item.indicative_price
                existing.currency = item.currency

    ordered = list(merged.values())
    ordered.sort(
        key=lambda it: (
            it.indicative_price is None,
            it.indicative_price or 0,
            it.duration_minutes,
        )
    )
    return ordered


def run_flight_search(
    query: FlightSearchQuery,
    *,
    user=None,
    session_key: str = "",
) -> tuple[FlightSearch, list[FlightItinerary], list[ProviderFetchResult]]:
    """
    Step 1: Retrieve all available flights for the route from authorised data sources
    (SerpApi Google Flights, Amadeus Self-Service, Aviationstack Schedules),
    deduplicate identical flights, and store FlightItinerary records.
    """
    fetchers = [
        search_ignav_itineraries,
        search_ktemia_itineraries,
        search_duffel_itineraries,
        search_serpapi_itineraries,
        search_aviationstack_route_flights,
    ]
    api_results: list[ProviderFetchResult] = []

    with ThreadPoolExecutor(max_workers=5) as executor:
        futures = [executor.submit(fn, query, user) for fn in fetchers]
        for fut in futures:
            api_results.append(fut.result())

    raw_itineraries: list[NormalizedItinerary] = []
    for res in api_results:
        for entry in res.log_entries:
            log_api_usage(**entry)
        for it in res.itineraries:
            if it.indicative_price is not None and it.currency != query.currency:
                it.indicative_price = convert_amount(it.indicative_price, it.currency, query.currency)
                it.currency = query.currency
            raw_itineraries.append(it)

    unique_itineraries = _merge_itineraries(raw_itineraries)
    logger.info(
        "Flight search summary: route=%s->%s date=%s pax=%s class=%s raw_total=%d unique_saved=%d statuses=%s",
        query.origin_code,
        query.destination_code,
        query.departure_date,
        query.total_passengers,
        query.travel_class,
        len(raw_itineraries),
        len(unique_itineraries),
        [(r.provider_name, r.status, len(r.itineraries)) for r in api_results],
    )
    priced = [it.indicative_price for it in unique_itineraries if it.indicative_price is not None]
    cheapest_price = min(priced) if priced else None

    with transaction.atomic():
        search_record = FlightSearch.objects.create(
            user=user if getattr(user, "is_authenticated", False) else None,
            session_key=session_key,
            trip_type=query.trip_type,
            origin_code=query.origin_code,
            origin_name=query.origin_name,
            destination_code=query.destination_code,
            destination_name=query.destination_name,
            departure_date=query.departure_date,
            return_date=query.return_date or None,
            adults=query.adults,
            children=query.children,
            infants=query.infants,
            travel_class=query.travel_class,
            cheapest_price=cheapest_price,
            currency=query.currency,
            results_count=len(unique_itineraries),
        )

        itinerary_models = [
            FlightItinerary(
                search=search_record,
                itinerary_signature=it.itinerary_signature,
                airline_name=it.airline_name,
                airline_code=it.airline_code,
                flight_number=it.flight_number,
                origin_code=it.origin_code,
                destination_code=it.destination_code,
                departure_time=it.departure_time,
                arrival_time=it.arrival_time,
                duration_minutes=it.duration_minutes,
                stops=it.stops,
                stopover_airports=it.stopover_airports,
                return_flight_number=it.return_flight_number,
                return_departure_time=it.return_departure_time,
                return_arrival_time=it.return_arrival_time,
                return_duration_minutes=it.return_duration_minutes,
                return_stops=it.return_stops,
                return_stopover_airports=it.return_stopover_airports,
                segments_json=[s.to_dict() for s in it.segments],
                baggage_info=it.baggage_info,
                cabin_class=it.cabin_class,
                indicative_price=it.indicative_price,
                currency=it.currency,
                source_apis=it.source_api,
                ignav_id=it.ignav_id,
                ktemia_token=it.ktemia_token,
                ktemia_result_id=it.ktemia_result_id,
                octotrip_ref=it.octotrip_ref,
                octotrip_booking_url=it.octotrip_booking_url,
                provider_token=it.provider_token,
                is_demo=it.is_demo,
            )
            for it in unique_itineraries
        ]
        FlightItinerary.objects.bulk_create(itinerary_models)

    saved = list(search_record.itineraries.all())
    return search_record, saved, api_results


def _deduplicate_booking_offers(offers: list[NormalizedBookingOffer]) -> list[NormalizedBookingOffer]:
    """Remove duplicate booking website offers for the same platform, fare, price, and host."""
    seen: dict[tuple, NormalizedBookingOffer] = {}
    for offer in offers:
        host = urlparse(offer.booking_url).netloc.lower() if offer.booking_url else ""
        key = (
            offer.provider_name.strip().lower(),
            offer.fare_name.strip().lower(),
            str(offer.total_price) if offer.total_price is not None else "unavailable",
            host,
        )
        if key not in seen:
            seen[key] = offer
        elif offer.booking_url and not seen[key].booking_url:
            seen[key] = offer

    deduped = list(seen.values())
    deduped.sort(
        key=lambda o: (
            o.total_price is None,
            o.total_price if o.total_price is not None else 0,
            o.provider_name.lower(),
        )
    )
    return deduped


def compare_itinerary_prices(
    itinerary: FlightItinerary,
    *,
    force_refresh: bool = True,
    user=None,
) -> tuple[list[ProviderBookingOffer], list[ProviderComparisonResult], bool]:
    """
    Step 2: Retrieve and compare booking-website prices for ONE selected FlightItinerary.
    Sorts genuine booking websites ascending by price (cheapest at top, 'Price unavailable' below).
    """
    existing = list(itinerary.provider_offers.all())
    if not force_refresh and existing:
        return existing, [], True

    api_statuses: list[ProviderComparisonResult] = [
        fetch_ignav_booking_offers(itinerary, user=user),
        fetch_ktemia_booking_offers(itinerary, user=user),
        fetch_duffel_offer_details(itinerary, user=user),
        fetch_serpapi_booking_offers(itinerary, user=user),
    ]

    raw_offers: list[NormalizedBookingOffer] = []
    for res in api_statuses:
        for entry in res.log_entries:
            log_api_usage(**entry)
        for offer in res.offers:
            offer.provider_name = normalize_booking_provider_name(offer.provider_name)
            if offer.total_price is not None and offer.currency != itinerary.currency:
                offer.total_price = convert_amount(offer.total_price, offer.currency, itinerary.currency)
                offer.currency = itinerary.currency
            raw_offers.append(offer)

    deduped = _deduplicate_booking_offers(raw_offers)
    deduped.sort(
        key=lambda o: (
            o.total_price is None,
            o.total_price if o.total_price is not None else 0,
            o.provider_name.lower(),
        )
    )

    priced_vals = [o.total_price for o in deduped if o.total_price is not None]
    cheapest_price = min(priced_vals) if priced_vals else None
    now = timezone.now()

    with transaction.atomic():
        itinerary.provider_offers.all().delete()
        models_to_save = [
            ProviderBookingOffer(
                itinerary=itinerary,
                source_api=o.source_api,
                provider_name=o.provider_name,
                provider_type=o.provider_type,
                fare_name=o.fare_name,
                total_price=o.total_price,
                currency=o.currency,
                price_status=o.price_status,
                baggage_info=o.baggage_info,
                booking_url=o.booking_url,
                specificity=o.specificity,
                is_cheapest=(cheapest_price is not None and o.total_price == cheapest_price),
                is_cached=False,
                is_demo=o.is_demo,
            )
            for o in deduped
        ]
        ProviderBookingOffer.objects.bulk_create(models_to_save)
        itinerary.last_price_check_at = now
        if cheapest_price is not None:
            itinerary.indicative_price = cheapest_price
        itinerary.save(update_fields=["last_price_check_at", "indicative_price"])

    saved_offers = list(itinerary.provider_offers.all())
    saved_offers.sort(key=lambda o: (o.total_price is None, o.total_price or 0, o.provider_name.lower()))
    return saved_offers, api_statuses, False
