import time

import requests
from django.conf import settings

from .base import (
    FlightSearchQuery,
    NormalizedItinerary,
    ProviderFetchResult,
    SegmentInfo,
    compute_itinerary_signature,
)


def search_aviationstack_route_flights(query: FlightSearchQuery, user=None) -> ProviderFetchResult:
    """
    Retrieve real operating flights on a route via Aviationstack /v1/flights.
    Note: Aviationstack provides flight schedules & status (no ticket pricing).
    """
    endpoint = f"{settings.AVIATIONSTACK_BASE_URL}/flights"
    summary = f"{query.origin_code}->{query.destination_code} ({query.departure_date})"
    logs: list[dict] = []

    if settings.FLIGHT_API_MODE == "demo":
        return ProviderFetchResult(
            provider_name="Aviationstack",
            itineraries=[],
            mode="demo",
            status="ok",
            message="Demo mode active.",
            log_entries=logs,
        )

    if not settings.AVIATIONSTACK_API_KEY:
        return ProviderFetchResult(
            provider_name="Aviationstack",
            itineraries=[],
            mode="live",
            status="unconfigured",
            message="Aviationstack key (AVIATIONSTACK_API_KEY) is not configured in .env.",
            log_entries=logs,
        )

    start = time.monotonic()
    try:
        resp = requests.get(
            endpoint,
            params={
                "access_key": settings.AVIATIONSTACK_API_KEY,
                "dep_iata": query.origin_code,
                "arr_iata": query.destination_code,
                "limit": 20,
            },
            timeout=settings.EXTERNAL_API_TIMEOUT,
        )
        elapsed_ms = int((time.monotonic() - start) * 1000)
        if not resp.ok:
            raise requests.HTTPError(f"HTTP {resp.status_code}: {resp.text[:240]}", response=resp)

        payload = resp.json()
        if "error" in payload:
            raise ValueError(payload["error"].get("message") or str(payload["error"]))

        itineraries: list[NormalizedItinerary] = []
        for item in payload.get("data") or []:
            airline = item.get("airline") or {}
            flight = item.get("flight") or {}
            dep = item.get("departure") or {}
            arr = item.get("arrival") or {}

            fnum = str(flight.get("iata") or flight.get("number") or "").strip().upper()
            code = str(airline.get("iata") or fnum[:2]).upper()
            if not fnum:
                continue

            dep_time = str(dep.get("scheduled") or "")[:16]
            arr_time = str(arr.get("scheduled") or "")[:16]
            seg = SegmentInfo(
                leg_index=0,
                carrier_code=code,
                carrier_name=str(airline.get("name") or code or "Airline"),
                flight_number=fnum,
                origin=query.origin_code,
                destination=query.destination_code,
                departure_time=dep_time,
                arrival_time=arr_time,
                duration_minutes=0,
            )
            sig = compute_itinerary_signature([seg], query.travel_class)
            itineraries.append(
                NormalizedItinerary(
                    itinerary_signature=sig,
                    airline_name=seg.carrier_name,
                    airline_code=seg.carrier_code,
                    flight_number=fnum,
                    origin_code=query.origin_code,
                    destination_code=query.destination_code,
                    departure_time=dep_time,
                    arrival_time=arr_time,
                    duration_minutes=0,
                    stops=0,
                    stopover_airports="",
                    segments=[seg],
                    baggage_info="",
                    cabin_class=query.travel_class,
                    indicative_price=None,  # Aviationstack is a schedule API, not a fare API
                    currency=query.currency,
                    source_api="Aviationstack",
                    is_demo=False,
                )
            )

        logs.append(
            {
                "provider": "Aviationstack",
                "endpoint": endpoint,
                "category": "search",
                "query_summary": summary,
                "status_code": resp.status_code,
                "response_time_ms": elapsed_ms,
                "is_success": True,
                "mode": "live",
                "user": user,
            }
        )
        return ProviderFetchResult(
            provider_name="Aviationstack",
            itineraries=itineraries,
            mode="live",
            status="ok",
            message=f"Aviationstack returned {len(itineraries)} scheduled flight(s).",
            log_entries=logs,
        )
    except Exception as exc:
        elapsed_ms = int((time.monotonic() - start) * 1000)
        status_code = getattr(getattr(exc, "response", None), "status_code", None)
        logs.append(
            {
                "provider": "Aviationstack",
                "endpoint": endpoint,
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
            provider_name="Aviationstack",
            itineraries=[],
            mode="live",
            status="error",
            message=f"Aviationstack schedule lookup failed: {exc}",
            log_entries=logs,
        )
