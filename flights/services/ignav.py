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

logger = logging.getLogger("flights.ignav")

CURRENCY_TO_MARKET = {
    "INR": "IN",
    "USD": "US",
    "GBP": "GB",
    "EUR": "DE",
    "AED": "AE",
    "SGD": "SG",
}


def _extract_ignav_error(resp: requests.Response) -> str:
    """Parse Ignav ErrorResponseModel (error.code + error.message) without exposing headers/keys."""
    try:
        data = resp.json()
        err = data.get("error")
        if isinstance(err, dict):
            code = err.get("code") or ""
            msg = err.get("message") or ""
            field = err.get("field") or ""
            parts = [p for p in (code, msg, f"(field: {field})" if field else "") if p]
            if parts:
                return " - ".join(parts)
    except Exception:
        pass
    return resp.text[:240] or f"HTTP {resp.status_code}"


def _format_ignav_baggage(bags: dict | None, bag_pricing: dict | None = None) -> str:
    parts = []
    if isinstance(bags, dict):
        if bags.get("carry_on") is not None:
            parts.append(f"Carry-on: {bags['carry_on']}")
        if bags.get("checked") is not None:
            parts.append(f"Checked: {bags['checked']}")
    if isinstance(bag_pricing, dict) and not parts:
        for key, val in bag_pricing.items():
            if isinstance(val, dict) and val.get("label"):
                parts.append(f"{key}: {val['label']}")
    return ", ".join(parts)


def _parse_ignav_itineraries(payload: dict, query: FlightSearchQuery) -> list[NormalizedItinerary]:
    results: list[NormalizedItinerary] = []
    for item in payload.get("itineraries") or []:
        legs = item.get("legs") or []
        if not legs and item.get("outbound"):
            legs = [item["outbound"]]
            if item.get("inbound"):
                legs.append(item["inbound"])
        if not legs:
            continue

        all_segments: list[SegmentInfo] = []
        for leg_idx, leg in enumerate(legs):
            for seg in leg.get("segments") or []:
                code = (seg.get("marketing_carrier_code") or "").strip().upper()
                fnum = str(seg.get("flight_number") or "").strip()
                all_segments.append(
                    SegmentInfo(
                        leg_index=leg_idx,
                        carrier_code=code,
                        carrier_name=seg.get("marketing_carrier_name") or code or "Airline",
                        flight_number=f"{code}{fnum}" if code and not fnum.startswith(code) else fnum,
                        origin=(seg.get("departure_airport") or "").upper(),
                        destination=(seg.get("arrival_airport") or "").upper(),
                        departure_time=seg.get("departure_time_local") or "",
                        arrival_time=seg.get("arrival_time_local") or "",
                        duration_minutes=int(seg.get("duration_minutes") or 0),
                        aircraft=seg.get("aircraft") or "",
                    )
                )
        if not all_segments:
            continue

        out_segs = [s for s in all_segments if s.leg_index == 0]
        in_segs = [s for s in all_segments if s.leg_index == 1]
        out_leg = legs[0]
        ret_no, ret_dep, ret_arr, ret_dur, ret_stops, ret_stopovers = "", "", "", 0, 0, ""
        if len(legs) > 1 and in_segs:
            in_leg = legs[1]
            ret_no = " / ".join(s.flight_number for s in in_segs)
            ret_dep = in_segs[0].departure_time
            ret_arr = in_segs[-1].arrival_time
            ret_dur = int(in_leg.get("duration_minutes") or sum(s.duration_minutes for s in in_segs))
            ret_stops = max(0, len(in_segs) - 1)
            ret_stopovers = ", ".join(s.destination for s in in_segs[:-1] if s.destination)

        price_obj = item.get("price") or {}
        indicative_price: Decimal | None = None
        currency = query.currency
        if isinstance(price_obj, dict) and price_obj.get("amount") is not None:
            try:
                val = Decimal(str(price_obj["amount"]))
                if val > 0:
                    indicative_price = val
                    currency = price_obj.get("currency") or query.currency
            except (InvalidOperation, TypeError):
                indicative_price = None

        cabin = item.get("cabin_class") or query.travel_class
        sig = compute_itinerary_signature(all_segments, cabin)
        first_out, last_out = out_segs[0], out_segs[-1]

        results.append(
            NormalizedItinerary(
                itinerary_signature=sig,
                airline_name=out_leg.get("carrier") or first_out.carrier_name,
                airline_code=first_out.carrier_code,
                flight_number=" / ".join(s.flight_number for s in out_segs),
                origin_code=first_out.origin or query.origin_code,
                destination_code=last_out.destination or query.destination_code,
                departure_time=first_out.departure_time,
                arrival_time=last_out.arrival_time,
                duration_minutes=int(out_leg.get("duration_minutes") or sum(s.duration_minutes for s in out_segs)),
                stops=max(0, len(out_segs) - 1),
                stopover_airports=", ".join(s.destination for s in out_segs[:-1] if s.destination),
                segments=all_segments,
                baggage_info=_format_ignav_baggage(item.get("bags"), item.get("baggage_pricing")),
                cabin_class=cabin,
                indicative_price=indicative_price,
                currency=str(currency),
                return_flight_number=ret_no,
                return_departure_time=ret_dep,
                return_arrival_time=ret_arr,
                return_duration_minutes=ret_dur,
                return_stops=ret_stops,
                return_stopover_airports=ret_stopovers,
                source_api="Ignav",
                ignav_id=str(item.get("ignav_id") or ""),
                is_demo=False,
            )
        )
    return results


def search_ignav_itineraries(query: FlightSearchQuery, user=None) -> ProviderFetchResult:
    """
    Search flights via Ignav documented endpoints:
    - One-way: POST https://ignav.com/api/fares/one-way
    - Round-trip: POST https://ignav.com/api/fares/round-trip
    """
    if not settings.IGNAV_API_KEY:
        return ProviderFetchResult(
            provider_name="Ignav",
            itineraries=[],
            mode="live",
            status="auth_error",
            message="Ignav API key is missing on the server.",
        )

    is_round = query.trip_type == "round_trip" and bool(query.return_date)
    path = "/api/fares/round-trip" if is_round else "/api/fares/one-way"
    endpoint = f"{settings.IGNAV_API_BASE_URL}{path}"
    summary = f"{query.origin_code}->{query.destination_code} ({query.departure_date})"

    payload = {
        "origin": query.origin_code,
        "destination": query.destination_code,
        "departure_date": query.departure_date,
        "adults": query.adults,
        "children": query.children,
        "infants_on_lap": query.infants,
        "cabin_class": query.travel_class,
        "allow_third_party": True,
        "market": CURRENCY_TO_MARKET.get(query.currency.upper(), "IN"),
    }
    if is_round:
        payload["return_date"] = query.return_date

    headers = {
        "X-Api-Key": settings.IGNAV_API_KEY,
        "Content-Type": "application/json",
    }
    logs: list[dict] = []
    start = time.monotonic()
    try:
        resp = requests.post(
            endpoint,
            json=payload,
            headers=headers,
            timeout=settings.EXTERNAL_API_TIMEOUT,
        )
        elapsed_ms = int((time.monotonic() - start) * 1000)

        if not resp.ok:
            err_detail = _extract_ignav_error(resp)
            logger.error(
                "Ignav API error: endpoint=%s status=%s route=%s detail=%s",
                path,
                resp.status_code,
                summary,
                err_detail,
            )
            logs.append(
                {
                    "provider": "Ignav",
                    "endpoint": endpoint,
                    "category": "search",
                    "query_summary": summary,
                    "status_code": resp.status_code,
                    "response_time_ms": elapsed_ms,
                    "is_success": False,
                    "mode": "live",
                    "error_message": f"HTTP {resp.status_code}: {err_detail}",
                    "user": user,
                }
            )
            return ProviderFetchResult(
                provider_name="Ignav",
                itineraries=[],
                mode="live",
                status="auth_error" if resp.status_code in (401, 403) else "error",
                message=f"HTTP {resp.status_code}: {err_detail}",
                log_entries=logs,
            )

        data = resp.json()
        itins = _parse_ignav_itineraries(data, query)
        logger.info(
            "Ignav search completed: endpoint=%s route=%s status=%s itineraries=%d",
            path,
            summary,
            resp.status_code,
            len(itins),
        )
        logs.append(
            {
                "provider": "Ignav",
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
            provider_name="Ignav",
            itineraries=itins,
            mode="live",
            status="ok" if itins else "empty",
            message=f"Ignav returned {len(itins)} flight(s).",
            log_entries=logs,
        )
    except requests.Timeout as exc:
        elapsed_ms = int((time.monotonic() - start) * 1000)
        logger.error("Ignav timeout: route=%s error=%s", summary, exc)
        logs.append(
            {
                "provider": "Ignav",
                "endpoint": endpoint,
                "category": "search",
                "query_summary": summary,
                "status_code": 504,
                "response_time_ms": elapsed_ms,
                "is_success": False,
                "mode": "live",
                "error_message": "Request timed out",
                "user": user,
            }
        )
        return ProviderFetchResult(
            provider_name="Ignav",
            itineraries=[],
            mode="live",
            status="timeout",
            message="HTTP 504: Ignav request timed out.",
            log_entries=logs,
        )
    except Exception as exc:
        elapsed_ms = int((time.monotonic() - start) * 1000)
        logger.error("Ignav request failed: route=%s error=%s", summary, exc)
        logs.append(
            {
                "provider": "Ignav",
                "endpoint": endpoint,
                "category": "search",
                "query_summary": summary,
                "status_code": None,
                "response_time_ms": elapsed_ms,
                "is_success": False,
                "mode": "live",
                "error_message": str(exc),
                "user": user,
            }
        )
        return ProviderFetchResult(
            provider_name="Ignav",
            itineraries=[],
            mode="live",
            status="error",
            message=f"Ignav request failed: {exc}",
            log_entries=logs,
        )


def fetch_ignav_booking_offers(itinerary, user=None) -> ProviderComparisonResult:
    """Fetch booking links for the selected itinerary via POST https://ignav.com/api/fares/booking-links."""
    if not settings.IGNAV_API_KEY:
        return ProviderComparisonResult(source_api="Ignav", offers=[], mode="live", status="auth_error", message="Ignav API key is missing.")
    if not itinerary.ignav_id:
        return ProviderComparisonResult(source_api="Ignav", offers=[], mode="live", status="unavailable", message="No Ignav itinerary ID available.")

    endpoint = f"{settings.IGNAV_API_BASE_URL}/api/fares/booking-links"
    headers = {
        "X-Api-Key": settings.IGNAV_API_KEY,
        "Content-Type": "application/json",
    }
    logs: list[dict] = []
    start = time.monotonic()
    try:
        resp = requests.post(
            endpoint,
            json={"ignav_id": itinerary.ignav_id},
            headers=headers,
            timeout=settings.EXTERNAL_API_TIMEOUT,
        )
        elapsed_ms = int((time.monotonic() - start) * 1000)
        if not resp.ok:
            err_detail = _extract_ignav_error(resp)
            logger.error("Ignav booking-links error: status=%s detail=%s", resp.status_code, err_detail)
            logs.append(
                {
                    "provider": "Ignav",
                    "endpoint": endpoint,
                    "category": "search",
                    "query_summary": itinerary.flight_number,
                    "status_code": resp.status_code,
                    "response_time_ms": elapsed_ms,
                    "is_success": False,
                    "mode": "live",
                    "error_message": f"HTTP {resp.status_code}: {err_detail}",
                    "user": user,
                }
            )
            return ProviderComparisonResult(
                source_api="Ignav",
                offers=[],
                mode="live",
                status="error",
                message=f"HTTP {resp.status_code}: {err_detail}",
                log_entries=logs,
            )

        offers: list[NormalizedBookingOffer] = []
        for opt in resp.json().get("booking_options") or []:
            for link in opt.get("links") or []:
                pobj = link.get("price") or {}
                amt = None
                curr = itinerary.currency
                if isinstance(pobj, dict) and pobj.get("amount") is not None:
                    try:
                        val = Decimal(str(pobj["amount"]))
                        if val > 0:
                            amt = val
                            curr = pobj.get("currency") or curr
                    except (InvalidOperation, TypeError):
                        pass
                offers.append(
                    NormalizedBookingOffer(
                        source_api="Ignav",
                        provider_name=str(link.get("provider_name") or "Partner"),
                        provider_type=str(link.get("provider_type") or ""),
                        fare_name=str(link.get("fare_name") or ""),
                        total_price=amt,
                        currency=str(curr),
                        price_status="verified" if amt is not None else "unavailable",
                        baggage_info=_format_ignav_baggage(None, link.get("baggage_pricing")) or itinerary.baggage_info,
                        booking_url=str(link.get("url") or ""),
                        specificity=str(link.get("specificity") or "exact_flight"),
                    )
                )
        logs.append(
            {
                "provider": "Ignav",
                "endpoint": endpoint,
                "category": "search",
                "query_summary": itinerary.flight_number,
                "status_code": resp.status_code,
                "response_time_ms": elapsed_ms,
                "is_success": True,
                "mode": "live",
                "user": user,
            }
        )
        return ProviderComparisonResult(
            source_api="Ignav",
            offers=offers,
            mode="live",
            status="ok" if offers else "empty",
            message=f"Ignav returned {len(offers)} booking option(s).",
            log_entries=logs,
        )
    except Exception as exc:
        elapsed_ms = int((time.monotonic() - start) * 1000)
        logger.error("Ignav booking-links failed: %s", exc)
        logs.append(
            {
                "provider": "Ignav",
                "endpoint": endpoint,
                "category": "search",
                "query_summary": itinerary.flight_number,
                "status_code": None,
                "response_time_ms": elapsed_ms,
                "is_success": False,
                "mode": "live",
                "error_message": str(exc),
                "user": user,
            }
        )
        return ProviderComparisonResult(
            source_api="Ignav",
            offers=[],
            mode="live",
            status="error",
            message=f"Ignav booking-links failed: {exc}",
            log_entries=logs,
        )
