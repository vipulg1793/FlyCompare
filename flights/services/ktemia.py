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

logger = logging.getLogger("flights.ktemia")
CABIN_MAP = {"economy": "ECONOMY", "premium_economy": "PREMIUM_ECONOMY", "business": "BUSINESS", "first": "FIRST"}


def _segments_from_ktemia_legs(legs: list[dict]) -> list[SegmentInfo]:
    segments: list[SegmentInfo] = []
    for leg_idx, leg in enumerate(legs):
        for seg in leg.get("segments") or []:
            code = str(seg.get("airline") or "").strip().upper()
            fnum = str(seg.get("flightNumber") or "").strip()
            segments.append(
                SegmentInfo(
                    leg_index=leg_idx,
                    carrier_code=code,
                    carrier_name=str(seg.get("airlineName") or code or "Airline"),
                    flight_number=f"{code}{fnum}" if code and not fnum.startswith(code) else fnum,
                    origin=str(seg.get("origin") or "").upper(),
                    destination=str(seg.get("destination") or "").upper(),
                    departure_time=str(seg.get("departure") or ""),
                    arrival_time=str(seg.get("arrival") or ""),
                    duration_minutes=int(seg.get("duration") or 0),
                    aircraft=str(seg.get("aircraft") or ""),
                )
            )
    return segments


def search_ktemia_itineraries(query: FlightSearchQuery, user=None) -> ProviderFetchResult:
    """Search flights via Ktemia POST /flights/search -> GET /flights/results when KTEMIA_API_KEY is configured."""
    if not settings.KTEMIA_API_KEY:
        return ProviderFetchResult(provider_name="Ktemia", itineraries=[], mode="live", status="unconfigured", message="")

    endpoint = f"{settings.KTEMIA_API_BASE_URL}/flights/search"
    summary = f"{query.origin_code}->{query.destination_code} ({query.departure_date})"
    headers = {"X-API-Key": settings.KTEMIA_API_KEY, "Content-Type": "application/json"}
    legs = [{"origin": query.origin_code, "destination": query.destination_code, "departureDate": query.departure_date}]
    if query.trip_type == "round_trip" and query.return_date:
        legs.append({"origin": query.destination_code, "destination": query.origin_code, "departureDate": query.return_date})

    payload = {
        "legs": legs,
        "passengers": {"adults": query.adults, "children": query.children, "infants": query.infants},
        "cabinClass": CABIN_MAP.get(query.travel_class, "ECONOMY"),
    }
    logs: list[dict] = []
    start = time.monotonic()
    try:
        s_resp = requests.post(endpoint, json=payload, headers=headers, timeout=settings.EXTERNAL_API_TIMEOUT)
        if not s_resp.ok:
            raise requests.HTTPError(f"HTTP {s_resp.status_code}: {s_resp.text[:240]}", response=s_resp)
        token = s_resp.json().get("searchToken")
        if not token:
            raise ValueError("Ktemia did not return searchToken.")

        r_resp = requests.get(f"{settings.KTEMIA_API_BASE_URL}/flights/results", params={"token": token}, headers=headers, timeout=settings.EXTERNAL_API_TIMEOUT)
        elapsed_ms = int((time.monotonic() - start) * 1000)
        if not r_resp.ok:
            raise requests.HTTPError(f"HTTP {r_resp.status_code}: {r_resp.text[:240]}", response=r_resp)

        itineraries: list[NormalizedItinerary] = []
        for flight in r_resp.json().get("flights") or []:
            segs = _segments_from_ktemia_legs(flight.get("legs") or [])
            if not segs:
                continue
            out_segs = [s for s in segs if s.leg_index == 0]
            in_segs = [s for s in segs if s.leg_index == 1]
            out_leg = (flight.get("legs") or [])[0]
            ret_no, ret_dep, ret_arr, ret_dur, ret_stops = "", "", "", 0, 0
            if len(flight.get("legs") or []) > 1 and in_segs:
                in_leg = flight["legs"][1]
                ret_no = " / ".join(s.flight_number for s in in_segs)
                ret_dep = str(in_leg.get("departure") or in_segs[0].departure_time)
                ret_arr = str(in_leg.get("arrival") or in_segs[-1].arrival_time)
                ret_dur = int(in_leg.get("duration") or 0)
                ret_stops = int(in_leg.get("stops", max(0, len(in_segs) - 1)))

            price_val: Decimal | None = None
            curr = query.currency
            for opt in flight.get("bookingOptions") or []:
                raw_p = opt.get("totalPrice") if opt.get("totalPrice") is not None else opt.get("price")
                try:
                    if raw_p is not None:
                        v = Decimal(str(raw_p))
                        if v > 0 and (price_val is None or v < price_val):
                            price_val = v
                            curr = opt.get("currency") or curr
                except (InvalidOperation, TypeError):
                    pass

            sig = compute_itinerary_signature(segs, query.travel_class)
            itineraries.append(
                NormalizedItinerary(
                    itinerary_signature=sig,
                    airline_name=out_segs[0].carrier_name,
                    airline_code=out_segs[0].carrier_code,
                    flight_number=" / ".join(s.flight_number for s in out_segs),
                    origin_code=out_segs[0].origin or query.origin_code,
                    destination_code=out_segs[-1].destination or query.destination_code,
                    departure_time=str(out_leg.get("departure") or out_segs[0].departure_time),
                    arrival_time=str(out_leg.get("arrival") or out_segs[-1].arrival_time),
                    duration_minutes=int(out_leg.get("duration") or 0),
                    stops=int(out_leg.get("stops", max(0, len(out_segs) - 1))),
                    stopover_airports=", ".join(s.destination for s in out_segs[:-1] if s.destination),
                    segments=segs,
                    cabin_class=query.travel_class,
                    indicative_price=price_val,
                    currency=str(curr),
                    return_flight_number=ret_no,
                    return_departure_time=ret_dep,
                    return_arrival_time=ret_arr,
                    return_duration_minutes=ret_dur,
                    return_stops=ret_stops,
                    source_api="Ktemia",
                    ktemia_token=token,
                    ktemia_result_id=str(flight.get("id") or ""),
                    is_demo=False,
                )
            )
        logs.append({"provider": "Ktemia", "endpoint": endpoint, "category": "search", "query_summary": summary, "status_code": r_resp.status_code, "response_time_ms": elapsed_ms, "is_success": True, "mode": "live", "user": user})
        return ProviderFetchResult(provider_name="Ktemia", itineraries=itineraries, mode="live", status="ok" if itineraries else "empty", message=f"Ktemia returned {len(itineraries)} flight(s).", log_entries=logs)
    except Exception as exc:
        elapsed_ms = int((time.monotonic() - start) * 1000)
        status_code = getattr(getattr(exc, "response", None), "status_code", None)
        logger.exception("Ktemia search failed: %s", summary)
        logs.append({"provider": "Ktemia", "endpoint": endpoint, "category": "search", "query_summary": summary, "status_code": status_code, "response_time_ms": elapsed_ms, "is_success": False, "mode": "live", "error_message": str(exc), "user": user})
        return ProviderFetchResult(provider_name="Ktemia", itineraries=[], mode="live", status="error", message=f"Ktemia error: {exc}", log_entries=logs)


def fetch_ktemia_booking_offers(itinerary, user=None) -> ProviderComparisonResult:
    if not settings.KTEMIA_API_KEY or not itinerary.ktemia_token or not itinerary.ktemia_result_id:
        return ProviderComparisonResult(source_api="Ktemia", offers=[], mode="live", status="unconfigured", message="")

    endpoint = f"{settings.KTEMIA_API_BASE_URL}/flights/details"
    headers = {"X-API-Key": settings.KTEMIA_API_KEY, "Content-Type": "application/json"}
    logs: list[dict] = []
    start = time.monotonic()
    try:
        resp = requests.get(endpoint, params={"token": itinerary.ktemia_token, "resultId": itinerary.ktemia_result_id}, headers=headers, timeout=settings.EXTERNAL_API_TIMEOUT)
        elapsed_ms = int((time.monotonic() - start) * 1000)
        if not resp.ok:
            raise requests.HTTPError(f"HTTP {resp.status_code}: {resp.text[:240]}", response=resp)
        data = resp.json()
        providers_map = data.get("providers") or {}
        offers: list[NormalizedBookingOffer] = []
        for opt in data.get("bookingOptions") or []:
            pcode = str(opt.get("providerCode") or "")
            pname = (providers_map.get(pcode) or {}).get("name") if isinstance(providers_map, dict) else None
            raw_p = opt.get("totalPrice") if opt.get("totalPrice") is not None else opt.get("price")
            amt = None
            if raw_p is not None:
                try:
                    v = Decimal(str(raw_p))
                    if v > 0:
                        amt = v
                except (InvalidOperation, TypeError):
                    pass
            offers.append(
                NormalizedBookingOffer(
                    source_api="Ktemia",
                    provider_name=str(pname or pcode or "Partner"),
                    provider_type="airline" if opt.get("isDirect") else "third_party",
                    total_price=amt,
                    currency=str(opt.get("currency") or itinerary.currency),
                    price_status="verified" if amt is not None else "unavailable",
                    booking_url=str(opt.get("providerUrl") or opt.get("bookingUrl") or ""),
                    specificity="exact_flight",
                )
            )
        logs.append({"provider": "Ktemia", "endpoint": endpoint, "category": "search", "query_summary": itinerary.flight_number, "status_code": resp.status_code, "response_time_ms": elapsed_ms, "is_success": True, "mode": "live", "user": user})
        return ProviderComparisonResult(source_api="Ktemia", offers=offers, mode="live", status="ok" if offers else "empty", message=f"Ktemia returned {len(offers)} offer(s).", log_entries=logs)
    except Exception as exc:
        elapsed_ms = int((time.monotonic() - start) * 1000)
        status_code = getattr(getattr(exc, "response", None), "status_code", None)
        logger.exception("Ktemia details failed: %s", itinerary.flight_number)
        logs.append({"provider": "Ktemia", "endpoint": endpoint, "category": "search", "query_summary": itinerary.flight_number, "status_code": status_code, "response_time_ms": elapsed_ms, "is_success": False, "mode": "live", "error_message": str(exc), "user": user})
        return ProviderComparisonResult(source_api="Ktemia", offers=[], mode="live", status="error", message=f"Ktemia error: {exc}", log_entries=logs)
