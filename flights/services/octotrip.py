import json
import logging
import threading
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

logger = logging.getLogger("flights.octotrip")
_RATE_LOCK = threading.Lock()
_LAST_CALL_TS = 0.0

OCTOTRIP_TRIP_CLASS = {
    "economy": "Y",
    "premium_economy": "Y",
    "business": "C",
    "first": "C",
}


def _respect_rate_limit() -> None:
    """Enforce OctoTrip's 1 request per second rate limit."""
    global _LAST_CALL_TS
    with _RATE_LOCK:
        now = time.monotonic()
        wait = 1.05 - (now - _LAST_CALL_TS)
        if wait > 0:
            time.sleep(wait)
        _LAST_CALL_TS = time.monotonic()


def _parse_sse_json(resp: requests.Response) -> dict:
    content_type = resp.headers.get("Content-Type", "").lower()
    if "text/event-stream" in content_type or resp.text.lstrip().startswith("event:"):
        for line in resp.text.splitlines():
            line = line.strip()
            if line.startswith("data:"):
                payload_str = line[5:].strip()
                if payload_str:
                    return json.loads(payload_str)
    return resp.json()


def _extract_octotrip_results(parsed: dict) -> tuple[list[dict], str | None]:
    if "error" in parsed:
        return [], str(parsed["error"])

    result = parsed.get("result") or {}
    content = result.get("content") or []
    for block in content:
        if block.get("type") == "text" and isinstance(block.get("text"), str):
            raw_text = block["text"].strip()
            if raw_text.startswith("{") or raw_text.startswith("["):
                data = json.loads(raw_text)
                if isinstance(data, dict):
                    if data.get("error"):
                        return [], f"{data['error']}: {data.get('message', '')}".strip()
                    return data.get("results") or data.get("flights") or [], None
                if isinstance(data, list):
                    return data, None
    return [], None


def _parse_octotrip_itineraries(
    items: list[dict],
    query: FlightSearchQuery,
) -> tuple[list[NormalizedItinerary], dict[str, list[NormalizedBookingOffer]]]:
    itineraries: list[NormalizedItinerary] = []
    offers_by_sig: dict[str, list[NormalizedBookingOffer]] = {}

    for item in items:
        raw_segs = item.get("segments") or []
        segments: list[SegmentInfo] = []
        if raw_segs:
            for seg in raw_segs:
                code = str(seg.get("airline_code") or seg.get("carrier") or "").upper()
                fnum = str(seg.get("flight_number") or "").strip()
                segments.append(
                    SegmentInfo(
                        leg_index=int(seg.get("leg_index", 0)),
                        carrier_code=code,
                        carrier_name=str(seg.get("airline") or code or "Airline"),
                        flight_number=f"{code}{fnum}" if code and not fnum.startswith(code) else fnum,
                        origin=str(seg.get("origin") or query.origin_code).upper(),
                        destination=str(seg.get("destination") or query.destination_code).upper(),
                        departure_time=str(seg.get("departure_time") or ""),
                        arrival_time=str(seg.get("arrival_time") or ""),
                        duration_minutes=int(seg.get("duration_minutes") or 0),
                    )
                )
        else:
            fnum = str(item.get("flight_number") or item.get("flightNumber") or "").strip()
            code = str(item.get("airline_code") or fnum[:2]).upper()
            if not fnum:
                continue
            segments.append(
                SegmentInfo(
                    leg_index=0,
                    carrier_code=code,
                    carrier_name=str(item.get("airline") or code or "Airline"),
                    flight_number=fnum,
                    origin=query.origin_code,
                    destination=query.destination_code,
                    departure_time=str(item.get("departure_time") or item.get("departure") or ""),
                    arrival_time=str(item.get("arrival_time") or item.get("arrival") or ""),
                    duration_minutes=int(item.get("duration_minutes") or item.get("duration") or 0),
                )
            )

        sig = compute_itinerary_signature(segments, query.travel_class)
        raw_price = item.get("price")
        if isinstance(raw_price, dict):
            raw_amt = raw_price.get("amount")
            currency = raw_price.get("currency") or query.currency
        else:
            raw_amt = raw_price
            currency = item.get("currency") or query.currency

        price_val: Decimal | None = None
        if raw_amt is not None:
            try:
                dec = Decimal(str(raw_amt))
                if dec > 0:
                    price_val = dec
            except (InvalidOperation, TypeError):
                price_val = None

        booking_url = str(item.get("booking_url") or item.get("bookingUrl") or item.get("url") or "")
        provider_label = str(item.get("provider_name") or item.get("agency") or "OctoTrip")

        out_segs = [s for s in segments if s.leg_index == 0]
        first_out = out_segs[0]
        last_out = out_segs[-1]

        itineraries.append(
            NormalizedItinerary(
                itinerary_signature=sig,
                airline_name=first_out.carrier_name,
                airline_code=first_out.carrier_code,
                flight_number=" / ".join(s.flight_number for s in out_segs),
                origin_code=first_out.origin,
                destination_code=last_out.destination,
                departure_time=first_out.departure_time,
                arrival_time=last_out.arrival_time,
                duration_minutes=int(item.get("duration_minutes") or sum(s.duration_minutes for s in out_segs)),
                stops=int(item.get("stops", max(0, len(out_segs) - 1))),
                stopover_airports=str(item.get("stopover_airports") or ""),
                segments=segments,
                baggage_info=str(item.get("baggage") or ""),
                cabin_class=query.travel_class,
                indicative_price=price_val,
                currency=str(currency),
                source_api="OctoTrip",
                octotrip_ref=str(item.get("id") or sig),
                octotrip_booking_url=booking_url,
                is_demo=False,
            )
        )

        if booking_url or price_val is not None:
            offers_by_sig.setdefault(sig, []).append(
                NormalizedBookingOffer(
                    source_api="OctoTrip",
                    provider_name=provider_label,
                    provider_type="third_party",
                    fare_name=str(item.get("fare_name") or ""),
                    total_price=price_val,
                    currency=str(currency),
                    price_status="verified" if price_val is not None else "unavailable",
                    baggage_info=str(item.get("baggage") or ""),
                    booking_url=booking_url,
                    specificity="exact_flight",
                    is_demo=False,
                )
            )

    return itineraries, offers_by_sig


def _call_octotrip(query: FlightSearchQuery) -> tuple[list[dict], int, str | None]:
    endpoint = settings.OCTOTRIP_MCP_URL
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }
    arguments = {
        "origin": query.origin_code,
        "destination": query.destination_code,
        "departure_date": query.departure_date,
        "adults": query.adults,
        "trip_class": OCTOTRIP_TRIP_CLASS.get(query.travel_class, "Y"),
        "currency": query.currency,
    }
    if query.trip_type == "round_trip" and query.return_date:
        arguments["return_date"] = query.return_date

    _respect_rate_limit()
    resp = requests.post(
        endpoint,
        headers=headers,
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": "search", "arguments": arguments},
        },
        timeout=settings.EXTERNAL_API_TIMEOUT,
    )
    if not resp.ok:
        raise requests.HTTPError(f"HTTP {resp.status_code}: {resp.text[:240]}", response=resp)

    parsed = _parse_sse_json(resp)
    items, mcp_error = _extract_octotrip_results(parsed)
    return items, resp.status_code, mcp_error


def search_octotrip_itineraries(query: FlightSearchQuery, user=None) -> ProviderFetchResult:
    """Search flights via OctoTrip MCP Streamable HTTP endpoint."""
    endpoint = settings.OCTOTRIP_MCP_URL
    summary = f"{query.origin_code}->{query.destination_code} ({query.departure_date})"
    logs: list[dict] = []

    if not settings.OCTOTRIP_ENABLED:
        return ProviderFetchResult(
            provider_name="OctoTrip",
            itineraries=[],
            mode="live",
            status="unconfigured",
            message="OctoTrip is disabled.",
            log_entries=logs,
        )

    start = time.monotonic()
    try:
        items, status_code, mcp_error = _call_octotrip(query)
        elapsed_ms = int((time.monotonic() - start) * 1000)
        if mcp_error:
            logger.error("OctoTrip MCP error: route=%s status=%s error=%s", summary, status_code, mcp_error)
            logs.append(
                {
                    "provider": "OctoTrip",
                    "endpoint": endpoint,
                    "category": "search",
                    "query_summary": summary,
                    "status_code": status_code,
                    "response_time_ms": elapsed_ms,
                    "is_success": False,
                    "mode": "live",
                    "error_message": mcp_error,
                    "user": user,
                }
            )
            return ProviderFetchResult(
                provider_name="OctoTrip",
                itineraries=[],
                mode="live",
                status="error",
                message=f"OctoTrip: {mcp_error}",
                log_entries=logs,
            )

        itineraries, _ = _parse_octotrip_itineraries(items, query)
        logger.info("OctoTrip search completed: route=%s status=%s raw=%d processed=%d", summary, status_code, len(items), len(itineraries))
        logs.append(
            {
                "provider": "OctoTrip",
                "endpoint": endpoint,
                "category": "search",
                "query_summary": summary,
                "status_code": status_code,
                "response_time_ms": elapsed_ms,
                "is_success": True,
                "mode": "live",
                "user": user,
            }
        )
        return ProviderFetchResult(
            provider_name="OctoTrip",
            itineraries=itineraries,
            mode="live",
            status="ok" if itineraries else "empty",
            message=f"OctoTrip returned {len(itineraries)} flight(s).",
            log_entries=logs,
        )
    except Exception as exc:
        elapsed_ms = int((time.monotonic() - start) * 1000)
        status_code = getattr(getattr(exc, "response", None), "status_code", None)
        logger.exception("OctoTrip request failed: route=%s", summary)
        logs.append(
            {
                "provider": "OctoTrip",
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
            provider_name="OctoTrip",
            itineraries=[],
            mode="live",
            status="error",
            message=f"OctoTrip error: {exc}",
            log_entries=logs,
        )


def fetch_octotrip_booking_offers(itinerary, user=None) -> ProviderComparisonResult:
    """Query OctoTrip MCP for booking offers matching the exact selected itinerary."""
    endpoint = settings.OCTOTRIP_MCP_URL
    summary = f"Compare {itinerary.airline_code} {itinerary.flight_number}"
    logs: list[dict] = []

    if not settings.OCTOTRIP_ENABLED:
        return ProviderComparisonResult(source_api="OctoTrip", offers=[], mode="live", status="unconfigured", message="OctoTrip disabled.")

    search = itinerary.search
    q = FlightSearchQuery(
        trip_type=search.trip_type,
        origin_code=search.origin_code,
        origin_name=search.origin_name,
        destination_code=search.destination_code,
        destination_name=search.destination_name,
        departure_date=search.departure_date.isoformat(),
        return_date=search.return_date.isoformat() if search.return_date else None,
        adults=search.adults,
        children=search.children,
        infants=search.infants,
        travel_class=search.travel_class,
        currency=search.currency,
    )
    start = time.monotonic()
    try:
        items, status_code, mcp_error = _call_octotrip(q)
        elapsed_ms = int((time.monotonic() - start) * 1000)
        if mcp_error:
            logs.append({"provider": "OctoTrip", "endpoint": endpoint, "category": "search", "query_summary": summary, "status_code": status_code, "response_time_ms": elapsed_ms, "is_success": False, "mode": "live", "error_message": mcp_error, "user": user})
            return ProviderComparisonResult(source_api="OctoTrip", offers=[], mode="live", status="error", message=f"OctoTrip: {mcp_error}", log_entries=logs)
        _, offers_by_sig = _parse_octotrip_itineraries(items, q)
        matched = offers_by_sig.get(itinerary.itinerary_signature, [])
        logs.append({"provider": "OctoTrip", "endpoint": endpoint, "category": "search", "query_summary": summary, "status_code": status_code, "response_time_ms": elapsed_ms, "is_success": True, "mode": "live", "user": user})
        return ProviderComparisonResult(source_api="OctoTrip", offers=matched, mode="live", status="ok" if matched else "empty", message=f"OctoTrip returned {len(matched)} offer(s).", log_entries=logs)
    except Exception as exc:
        elapsed_ms = int((time.monotonic() - start) * 1000)
        status_code = getattr(getattr(exc, "response", None), "status_code", None)
        logger.exception("OctoTrip compare failed: %s", summary)
        logs.append({"provider": "OctoTrip", "endpoint": endpoint, "category": "search", "query_summary": summary, "status_code": status_code, "response_time_ms": elapsed_ms, "is_success": False, "mode": "live", "error_message": str(exc), "user": user})
        return ProviderComparisonResult(source_api="OctoTrip", offers=[], mode="live", status="error", message=f"OctoTrip error: {exc}", log_entries=logs)
