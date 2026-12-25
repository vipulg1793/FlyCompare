import logging
from decimal import Decimal, InvalidOperation
from urllib.parse import urlparse

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponseRedirect
from django.shortcuts import get_object_or_404, redirect, render

from .forms import FlightSearchForm
from .models import (
    BookingClick,
    FlightItinerary,
    FlightOffer,
    FlightSearch,
    ProviderBookingOffer,
    RecentlyViewedFlight,
    SavedComparison,
)
from .services.aggregator import compare_itinerary_prices, run_flight_search
from .services.base import FlightSearchQuery

logger = logging.getLogger("flights.views")


def _client_ip(request) -> str | None:
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


def flight_search_view(request):
    """Step 1: Flight Search page accepting route, dates, passengers, and cabin class."""
    if request.method == "GET" and request.GET.get("edit") == "1":
        form = FlightSearchForm(
            initial={
                "origin": request.GET.get("origin", ""),
                "destination": request.GET.get("destination", ""),
                "trip_type": request.GET.get("trip_type", "one_way"),
                "departure_date": request.GET.get("departure_date"),
                "return_date": request.GET.get("return_date"),
                "travel_class": request.GET.get("travel_class", "economy"),
            }
        )
    elif request.method == "POST" or (request.method == "GET" and "origin" in request.GET):
        data = request.POST if request.method == "POST" else request.GET
        form = FlightSearchForm(data)
        if form.is_valid():
            cd = form.cleaned_data
            currency = "INR"
            if request.user.is_authenticated and hasattr(request.user, "customer_profile"):
                currency = request.user.customer_profile.preferred_currency or "INR"

            if not request.session.session_key:
                request.session.create()

            query = FlightSearchQuery(
                trip_type=cd["trip_type"],
                origin_code=cd["origin_code"],
                origin_name=cd["origin_name"],
                destination_code=cd["destination_code"],
                destination_name=cd["destination_name"],
                departure_date=cd["departure_date"].isoformat(),
                return_date=cd["return_date"].isoformat() if cd.get("return_date") else None,
                adults=cd["adults"],
                children=cd["children"],
                infants=cd["infants"],
                travel_class=cd["travel_class"],
                currency=currency,
            )
            search_record, _, api_results = run_flight_search(
                query,
                user=request.user,
                session_key=request.session.session_key or "",
            )
            request.session[f"search_has_error_{search_record.id}"] = any(
                r.status in ("error", "timeout", "auth_error", "unconfigured")
                for r in api_results
            ) and search_record.results_count == 0
            request.session[f"search_provider_errors_{search_record.id}"] = [
                {"provider": r.provider_name, "message": r.message}
                for r in api_results
                if r.status in ("error", "timeout", "auth_error") and r.message
            ]
            return redirect("flights:results_detail", search_id=search_record.id)
    else:
        form = FlightSearchForm()

    recent_searches = []
    if request.user.is_authenticated:
        recent_searches = FlightSearch.objects.filter(user=request.user)[:6]

    return render(
        request,
        "flights/search.html",
        {
            "form": form,
            "recent_searches": recent_searches,
        },
    )


def _departure_hour(departure_time: str) -> int | None:
    """Extract 24-hour integer hour from ISO/space-separated time strings."""
    text = (departure_time or "").strip()
    for sep in ("T", " "):
        if sep in text:
            time_part = text.split(sep, 1)[1]
            try:
                return int(time_part[:2])
            except (ValueError, IndexError):
                return None
    if len(text) >= 2 and text[:2].isdigit():
        return int(text[:2])
    return None


def flight_results_view(request, search_id: int | None = None):
    """
    Page 1: Display all available deduplicated flight options on the route.
    Each card shows flight details, actual price, and a 'View Prices' button.
    """
    if search_id is not None:
        search_record = get_object_or_404(FlightSearch, pk=search_id)
        if search_record.user is not None and not request.user.is_staff and search_record.user != request.user:
            from django.http import Http404
            raise Http404("Flight search not found.")
    else:
        if request.user.is_authenticated:
            search_record = FlightSearch.objects.filter(user=request.user).first()
        else:
            search_record = FlightSearch.objects.filter(
                session_key=request.session.session_key or ""
            ).first()
        if not search_record:
            messages.info(request, "Search for a route to view available flight options.")
            return redirect("flights:search")

    qs = search_record.itineraries.all()
    stops_filter = request.GET.get("stops", "all")
    airline_filter = request.GET.get("airline", "all")
    dep_window = request.GET.get("dep_window", "all")
    max_price_raw = request.GET.get("max_price", "").strip()
    sort_by = request.GET.get("sort", "price_asc")

    if stops_filter == "0":
        qs = qs.filter(stops=0)
    elif stops_filter == "1":
        qs = qs.filter(stops=1)
    elif stops_filter == "2+":
        qs = qs.filter(stops__gte=2)

    if airline_filter != "all":
        qs = qs.filter(airline_name__iexact=airline_filter)

    if max_price_raw:
        try:
            max_price_dec = Decimal(max_price_raw)
            if max_price_dec > 0:
                qs = qs.filter(indicative_price__lte=max_price_dec)
        except InvalidOperation:
            max_price_raw = ""

    itineraries = list(qs)

    if dep_window != "all":
        filtered = []
        for it in itineraries:
            hr = _departure_hour(it.departure_time)
            if hr is None:
                continue
            if dep_window == "morning" and 5 <= hr <= 11:
                filtered.append(it)
            elif dep_window == "afternoon" and 12 <= hr <= 16:
                filtered.append(it)
            elif dep_window == "evening" and 17 <= hr <= 20:
                filtered.append(it)
            elif dep_window == "night" and (hr >= 21 or hr <= 4):
                filtered.append(it)
        itineraries = filtered

    if sort_by == "duration_asc":
        itineraries.sort(key=lambda it: (it.duration_minutes, it.indicative_price is None, it.indicative_price or 0))
    elif sort_by == "departure_asc":
        itineraries.sort(key=lambda it: (it.departure_time, it.duration_minutes))
    elif sort_by == "departure_desc":
        itineraries.sort(key=lambda it: it.departure_time, reverse=True)
    else:
        itineraries.sort(key=lambda it: (it.indicative_price is None, it.indicative_price or 0, it.duration_minutes))

    all_itineraries = search_record.itineraries.all()
    unfiltered_count = all_itineraries.count()
    priced_vals = [it.indicative_price for it in all_itineraries if it.indicative_price is not None]
    cheapest_indicative_price = min(priced_vals) if priced_vals else None
    available_airlines = sorted(set(all_itineraries.values_list("airline_name", flat=True)))
    has_provider_error = bool(request.session.get(f"search_has_error_{search_record.id}", False))
    provider_errors = request.session.get(f"search_provider_errors_{search_record.id}", [])

    if unfiltered_count > 0 and len(itineraries) == 0:
        logger.info(
            "Search %s (%s->%s): %d offers stored but 0 after filters (stops=%s, airline=%s, dep_window=%s, max_price=%s)",
            search_record.id,
            search_record.origin_code,
            search_record.destination_code,
            unfiltered_count,
            stops_filter,
            airline_filter,
            dep_window,
            max_price_raw,
        )
    else:
        logger.info(
            "Search %s (%s->%s): sending %d of %d offers to frontend",
            search_record.id,
            search_record.origin_code,
            search_record.destination_code,
            len(itineraries),
            unfiltered_count,
        )

    return render(
        request,
        "flights/results.html",
        {
            "search": search_record,
            "itineraries": itineraries,
            "cheapest_indicative_price": cheapest_indicative_price,
            "unfiltered_count": unfiltered_count,
            "has_provider_error": has_provider_error,
            "provider_errors": provider_errors,
            "available_airlines": available_airlines,
            "stops_filter": stops_filter,
            "airline_filter": airline_filter,
            "dep_window": dep_window,
            "max_price": max_price_raw,
            "sort_by": sort_by,
        },
    )


def compare_index_view(request):
    """Compare Prices landing page: shows recent compared flights or redirects to latest."""
    recent_viewed = []
    saved_list = []
    if request.user.is_authenticated:
        recent_viewed = list(
            RecentlyViewedFlight.objects.filter(user=request.user)
            .select_related("itinerary", "itinerary__search")[:8]
        )
        saved_list = list(
            SavedComparison.objects.filter(user=request.user)
            .select_related("itinerary", "itinerary__search")[:8]
        )
    elif request.session.session_key:
        recent_viewed = list(
            RecentlyViewedFlight.objects.filter(session_key=request.session.session_key)
            .select_related("itinerary", "itinerary__search")[:8]
        )

    return render(
        request,
        "flights/compare_hub.html",
        {
            "recent_viewed": recent_viewed,
            "saved_list": saved_list,
        },
    )


def compare_price_view(request, itinerary_id: int):
    """
    Step 3: Triggered when clicking COMPARE PRICE on a specific flight card.
    Retrieves & compares booking-provider prices for that EXACT itinerary,
    sorted lowest-to-highest with the cheapest provider highlighted.
    """
    itinerary = get_object_or_404(
        FlightItinerary.objects.select_related("search"),
        pk=itinerary_id,
    )
    if (
        itinerary.search.user is not None
        and not request.user.is_staff
        and itinerary.search.user != request.user
    ):
        from django.http import Http404
        raise Http404("Flight itinerary not found.")

    if not request.session.session_key:
        request.session.create()

    if request.user.is_authenticated:
        RecentlyViewedFlight.objects.update_or_create(
            user=request.user,
            itinerary=itinerary,
            defaults={"session_key": request.session.session_key or ""},
        )
    else:
        RecentlyViewedFlight.objects.update_or_create(
            session_key=request.session.session_key or "",
            user=None,
            itinerary=itinerary,
        )

    force_refresh = (
        request.GET.get("refresh") == "1"
        or itinerary.last_price_check_at is None
    )
    offers, _, is_cached_view = compare_itinerary_prices(
        itinerary,
        force_refresh=force_refresh,
        user=request.user,
    )

    cheapest_offer = next((o for o in offers if o.is_cheapest and o.total_price is not None), None)
    is_saved = False
    if request.user.is_authenticated:
        is_saved = SavedComparison.objects.filter(user=request.user, itinerary=itinerary).exists()

    return render(
        request,
        "flights/compare.html",
        {
            "itinerary": itinerary,
            "search": itinerary.search,
            "offers": offers,
            "cheapest_offer": cheapest_offer,
            "is_cached_view": is_cached_view,
            "is_saved": is_saved,
        },
    )


@login_required
def toggle_saved_comparison_view(request, itinerary_id: int):
    """Save or remove a flight comparison from the customer's dashboard."""
    itinerary = get_object_or_404(FlightItinerary, pk=itinerary_id)
    if request.method == "POST":
        existing = SavedComparison.objects.filter(user=request.user, itinerary=itinerary).first()
        if existing:
            existing.delete()
            messages.info(request, "Removed flight from your saved comparisons.")
        else:
            SavedComparison.objects.create(user=request.user, itinerary=itinerary)
            messages.success(request, "Flight comparison saved to My Searches.")
    return redirect("flights:compare_price", itinerary_id=itinerary.id)


@login_required
def my_searches_view(request):
    """Customer Searches & Saved Comparisons hub."""
    searches = FlightSearch.objects.filter(user=request.user)[:20]
    recently_viewed = RecentlyViewedFlight.objects.filter(user=request.user).select_related(
        "itinerary", "itinerary__search"
    )[:12]
    saved_comparisons = SavedComparison.objects.filter(user=request.user).select_related(
        "itinerary", "itinerary__search"
    )[:12]
    booking_clicks = BookingClick.objects.filter(user=request.user)[:12]

    return render(
        request,
        "flights/my_searches.html",
        {
            "total_searches": FlightSearch.objects.filter(user=request.user).count(),
            "searches": searches,
            "recently_viewed": recently_viewed,
            "saved_comparisons": saved_comparisons,
            "booking_clicks": booking_clicks,
        },
    )


@login_required
def book_provider_offer_view(request, offer_id: int):
    """
    Validate booking URL returned by the API, record click in PostgreSQL/SQLite,
    and redirect directly to the selected booking provider's website.
    """
    offer = get_object_or_404(
        ProviderBookingOffer.objects.select_related("itinerary", "itinerary__search"),
        pk=offer_id,
    )
    itinerary = offer.itinerary
    parsed = urlparse(offer.booking_url or "")

    if not offer.booking_url or parsed.scheme not in ("http", "https"):
        messages.error(
            request,
            f"Booking URL is currently unavailable for {offer.provider_name}. Please choose another provider or refresh live prices.",
        )
        return redirect("flights:compare_price", itinerary_id=itinerary.id)

    BookingClick.objects.create(
        user=request.user if request.user.is_authenticated else None,
        search=itinerary.search,
        itinerary=itinerary,
        provider_offer=offer,
        airline_name=itinerary.airline_name,
        flight_number=itinerary.flight_number,
        provider_name=offer.provider_name,
        source_api=offer.source_api,
        origin_code=itinerary.origin_code,
        destination_code=itinerary.destination_code,
        price=offer.total_price,
        currency=offer.currency,
        booking_url=offer.booking_url,
        ip_address=_client_ip(request),
        user_agent=(request.META.get("HTTP_USER_AGENT") or "")[:300],
    )
    return HttpResponseRedirect(offer.booking_url)


@login_required
def book_offer_view(request, offer_id: int):
    """Legacy redirect handler for FlightOffer records."""
    offer = get_object_or_404(FlightOffer, pk=offer_id)
    parsed = urlparse(offer.booking_url or "")
    if not offer.booking_url or parsed.scheme not in ("http", "https"):
        messages.error(request, "Booking URL is unavailable for this offer.")
        return redirect("flights:results_detail", search_id=offer.search_id)

    BookingClick.objects.create(
        user=request.user if request.user.is_authenticated else None,
        search=offer.search,
        offer=offer,
        airline_name=offer.airline_name,
        flight_number=offer.flight_number,
        provider_name=offer.provider_name,
        origin_code=offer.origin_code,
        destination_code=offer.destination_code,
        price=offer.price,
        currency=offer.currency,
        booking_url=offer.booking_url,
        ip_address=_client_ip(request),
        user_agent=(request.META.get("HTTP_USER_AGENT") or "")[:300],
    )
    return HttpResponseRedirect(offer.booking_url)
