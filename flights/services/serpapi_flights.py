import logging
import time
from decimal import Decimal, InvalidOperation

import requests
from django.conf import settings

from .base import (
    FlightSearchQuery,
    NormalizedBookingOffer,
    NormalizedItinerary,
    ProviderComparisonResult,
    ProviderFetchResult,
    SegmentInfo,
    compute_itinerary_signature,
)
from .demo_data import generate_demo_booking_offers, generate_demo_itineraries

logger = logging.getLogger("flights.serpapi")
SERPAPI_ENDPOINT = "https://serpapi.com/search.json"
CABIN_MAP = {
    "economy": 1,
    "premium_economy": 2,
    "business": 3,
    "first": 4,
}


def _parse_serpapi_flights(payload: dict, query: FlightSearchQuery) -> list[NormalizedItinerary]:
    raw_groups = (payload.get("best_flights") or []) + (payload.get("other_flights") or [])
    results: list[NormalizedItinerary] = []

    for item in raw_groups:
        raw_flights = item.get("flights") or []
        if not raw_flights:
            continue

        segments: list[SegmentInfo] = []
        for seg in raw_flights:
            fnum = str(seg.get("flight_number") or "").strip().replace(" ", "")
            code = fnum[:2].upper() if len(fnum) >= 2 else ""
            dep_ap = seg.get("departure_airport") or {}
            arr_ap = seg.get("arrival_airport") or {}
            segments.append(
                SegmentInfo(
                    leg_index=0,
                    carrier_code=code,
                    carrier_name=str(seg.get("airline") or code or "Airline"),
                    flight_number=fnum,
                    origin=str(dep_ap.get("id") or query.origin_code).upper(),
                    destination=str(arr_ap.get("id") or query.destination_code).upper(),
                    departure_time=str(dep_ap.get("time") or ""),
                    arrival_time=str(arr_ap.get("time") or ""),
                    duration_minutes=int(seg.get("duration") or 0),
                    aircraft=str(seg.get("airplane") or ""),
                )
            )

        sig = compute_itinerary_signature(segments, query.travel_class)
        indicative_price: Decimal | None = None
        if item.get("price") is not None:
            try:
                val = Decimal(str(item["price"]))
                if val > 0:
                    indicative_price = val
            except (InvalidOperation, TypeError):
                indicative_price = None

        first_seg = segments[0]
        last_seg = segments[-1]
        layovers = item.get("layovers") or []
        stopovers = ", ".join(str(lv.get("id") or lv.get("name") or "") for lv in layovers if lv.get("id") or lv.get("name"))

        results.append(
            NormalizedItinerary(
                itinerary_signature=sig,
                airline_name=first_seg.carrier_name,
                airline_code=first_seg.carrier_code,
                flight_number=" / ".join(s.flight_number for s in segments),
                origin_code=first_seg.origin,
                destination_code=last_seg.destination,
                departure_time=first_seg.departure_time,
                arrival_time=last_seg.arrival_time,
                duration_minutes=int(item.get("total_duration") or sum(s.duration_minutes for s in segments)),
                stops=max(0, len(segments) - 1),
                stopover_airports=stopovers,
                segments=segments,
                baggage_info="",
                cabin_class=query.travel_class,
                indicative_price=indicative_price,
                currency=query.currency,
                source_api="SerpApi",
                provider_token=str(item.get("booking_token") or item.get("departure_token") or ""),
                is_demo=False,
            )
        )

    return results


def search_serpapi_itineraries(query: FlightSearchQuery, user=None) -> ProviderFetchResult:
    """Step 1: Search route flights via SerpApi Google Flights engine."""
    summary = f"{query.origin_code}->{query.destination_code} ({query.departure_date})"
    logs: list[dict] = []

    if settings.FLIGHT_API_MODE == "demo":
        itins = generate_demo_itineraries("SerpApi", query)
        return ProviderFetchResult(
            provider_name="SerpApi",
            itineraries=itins,
            mode="demo",
            status="ok",
            message="SerpApi offline preview flights loaded.",
            log_entries=logs,
        )

    if not settings.SERPAPI_API_KEY:
        return ProviderFetchResult(
            provider_name="SerpApi",
            itineraries=[],
            mode="live",
            status="unconfigured",
            message="SerpApi key (SERPAPI_API_KEY) is not configured in .env.",
            log_entries=logs,
        )

    params = {
        "engine": "google_flights",
        "departure_id": query.origin_code,
        "arrival_id": query.destination_code,
        "outbound_date": query.departure_date,
        "type": 1 if (query.trip_type == "round_trip" and query.return_date) else 2,
        "adults": query.adults,
        "children": query.children,
        "infants_in_seat": query.infants,
        "travel_class": CABIN_MAP.get(query.travel_class, 1),
        "currency": query.currency,
        "api_key": settings.SERPAPI_API_KEY,
    }
    if query.trip_type == "round_trip" and query.return_date:
        params["return_date"] = query.return_date

    start = time.monotonic()
    try:
        resp = requests.get(
            SERPAPI_ENDPOINT,
            params=params,
            timeout=settings.EXTERNAL_API_TIMEOUT,
        )
        elapsed_ms = int((time.monotonic() - start) * 1000)
        if not resp.ok:
            raise requests.HTTPError(f"HTTP {resp.status_code}: {resp.text[:240]}", response=resp)

        payload = resp.json()
        req_id = str((payload.get("search_metadata") or {}).get("id") or "")
        raw_count = len(payload.get("best_flights") or []) + len(payload.get("other_flights") or [])
        itineraries = _parse_serpapi_flights(payload, query)
        logger.info(
            "SerpApi search completed: request_id=%s route=%s->%s date=%s pax=%s class=%s status=%s raw_offers=%d processed=%d",
            req_id or "-",
            query.origin_code,
            query.destination_code,
            query.departure_date,
            query.total_passengers,
            query.travel_class,
            resp.status_code,
            raw_count,
            len(itineraries),
        )
        logs.append(
            {
                "provider": "SerpApi",
                "endpoint": SERPAPI_ENDPOINT,
                "category": "search",
                "query_summary": f"{summary} [req:{req_id or '-'}]",
                "status_code": resp.status_code,
                "response_time_ms": elapsed_ms,
                "is_success": True,
                "mode": "live",
                "user": user,
            }
        )
        return ProviderFetchResult(
            provider_name="SerpApi",
            itineraries=itineraries,
            mode="live",
            status="ok" if itineraries else "empty",
            message=f"SerpApi returned {len(itineraries)} flight option(s).",
            log_entries=logs,
        )
    except requests.Timeout as exc:
        elapsed_ms = int((time.monotonic() - start) * 1000)
        logger.error("SerpApi timeout: route=%s->%s date=%s error=%s", query.origin_code, query.destination_code, query.departure_date, exc)
        logs.append(
            {
                "provider": "SerpApi",
                "endpoint": SERPAPI_ENDPOINT,
                "category": "search",
                "query_summary": summary,
                "status_code": 504,
                "response_time_ms": elapsed_ms,
                "is_success": False,
                "mode": "live",
                "error_message": f"Timeout: {exc}",
                "user": user,
            }
        )
        return ProviderFetchResult(
            provider_name="SerpApi",
            itineraries=[],
            mode="live",
            status="timeout",
            message=f"SerpApi request timed out: {exc}",
            log_entries=logs,
        )
    except Exception as exc:
        elapsed_ms = int((time.monotonic() - start) * 1000)
        status_code = getattr(getattr(exc, "response", None), "status_code", None)
        logger.error("SerpApi failure: route=%s->%s date=%s status=%s error=%s", query.origin_code, query.destination_code, query.departure_date, status_code, exc)
        logs.append(
            {
                "provider": "SerpApi",
                "endpoint": SERPAPI_ENDPOINT,
                "category": "search",
                "query_summary": summary,
                "status_code": status_code,
                "response_time_ms": elapsed_ms,
                "is_success": False,
                "mode": "live",
                "error_message": str(exc),
                "user": user,
            }
        )
        return ProviderFetchResult(
            provider_name="SerpApi",
            itineraries=[],
            mode="live",
            status="auth_error" if status_code in (401, 403) else "error",
            message=f"SerpApi search failed: {exc}",
            log_entries=logs,
        )


def fetch_serpapi_booking_offers(itinerary, user=None) -> ProviderComparisonResult:
    """Step 2: Retrieve per-website booking options for ONE selected flight via SerpApi booking_token."""
    summary = f"Compare {itinerary.airline_code} {itinerary.flight_number}"
    logs: list[dict] = []

    if settings.FLIGHT_API_MODE == "demo":
        offers = generate_demo_booking_offers("SerpApi", itinerary)
        return ProviderComparisonResult(
            source_api="SerpApi",
            offers=offers,
            mode="demo",
            status="ok",
            message="Offline preview booking websites loaded.",
            log_entries=logs,
        )

    if not settings.SERPAPI_API_KEY:
        return ProviderComparisonResult(
            source_api="SerpApi",
            offers=[],
            mode="live",
            status="unconfigured",
            message="SERPAPI_API_KEY not configured in .env.",
            log_entries=logs,
        )

    if not itinerary.provider_token:
        return ProviderComparisonResult(
            source_api="SerpApi",
            offers=[],
            mode="live",
            status="unavailable",
            message="No booking token available for this flight itinerary.",
            log_entries=logs,
        )

    search = itinerary.search
    params = {
        "engine": "google_flights",
        "departure_id": itinerary.origin_code,
        "arrival_id": itinerary.destination_code,
        "outbound_date": search.departure_date.isoformat(),
        "booking_token": itinerary.provider_token,
        "currency": itinerary.currency,
        "api_key": settings.SERPAPI_API_KEY,
    }
    if search.trip_type == "round_trip" and search.return_date:
        params["return_date"] = search.return_date.isoformat()

    start = time.monotonic()
    try:
        resp = requests.get(
            SERPAPI_ENDPOINT,
            params=params,
            timeout=settings.EXTERNAL_API_TIMEOUT,
        )
        elapsed_ms = int((time.monotonic() - start) * 1000)
        if not resp.ok:
            raise requests.HTTPError(f"HTTP {resp.status_code}: {resp.text[:240]}", response=resp)

        data = resp.json()
        offers: list[NormalizedBookingOffer] = []
        for opt in data.get("booking_options") or []:
            for side_key in ("together", "departing", "returning"):
                side = opt.get(side_key)
                if not isinstance(side, dict):
                    continue
                book_with = str(side.get("book_with") or "").strip()
                if not book_with:
                    continue
                total_price: Decimal | None = None
                if side.get("price") is not None:
                    try:
                        val = Decimal(str(side["price"]))
                        if val > 0:
                            total_price = val
                    except (InvalidOperation, TypeError):
                        total_price = None

                req = side.get("booking_request") or {}
                booking_url = str(req.get("url") or side.get("booking_url") or "")
                baggage_list = side.get("baggage_prices") or []
                baggage_str = ", ".join(str(b) for b in baggage_list if b)

                offers.append(
                    NormalizedBookingOffer(
                        source_api="SerpApi",
                        provider_name=book_with,
                        provider_type="airline" if side.get("airline") else "third_party",
                        fare_name=", ".join(side.get("extensions") or [])[:120],
                        total_price=total_price,
                        currency=itinerary.currency,
                        price_status="verified" if total_price is not None else "unavailable",
                        baggage_info=baggage_str or itinerary.baggage_info,
                        booking_url=booking_url,
                        specificity="exact_flight",
                        is_demo=False,
                    )
                )

        logs.append(
            {
                "provider": "SerpApi",
                "endpoint": SERPAPI_ENDPOINT,
                "category": "search",
                "query_summary": summary,
                "status_code": resp.status_code,
                "response_time_ms": elapsed_ms,
                "is_success": True,
                "mode": "live",
                "user": user,
            }
        )
        return ProviderComparisonResult(
            source_api="SerpApi",
            offers=offers,
            mode="live",
            status="ok" if offers else "unavailable",
            message=(
                f"Found {len(offers)} booking website offer(s)."
                if offers
                else "No booking options returned for this itinerary."
            ),
            log_entries=logs,
        )
    except Exception as exc:
        elapsed_ms = int((time.monotonic() - start) * 1000)
        status_code = getattr(getattr(exc, "response", None), "status_code", None)
        logs.append(
            {
                "provider": "SerpApi",
                "endpoint": SERPAPI_ENDPOINT,
                "category": "search",
                "query_summary": summary,
                "status_code": status_code,
                "response_time_ms": elapsed_ms,
                "is_success": False,
                "mode": "live",
                "error_message": str(exc),
                "user": user,
            }
        )
        return ProviderComparisonResult(
            source_api="SerpApi",
            offers=[],
            mode="live",
            status="error",
            message=f"SerpApi booking comparison failed: {exc}",
            log_entries=logs,
        )
