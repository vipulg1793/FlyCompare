import logging
import re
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

logger = logging.getLogger("flights.duffel")
DUFFEL_OFFER_REQUESTS_URL = "https://api.duffel.com/air/offer_requests"
DUFFEL_OFFERS_URL = "https://api.duffel.com/air/offers"


def _parse_iso_duration(iso_str: str) -> int:
    match = re.match(r"^PT(?:(\d+)H)?(?:(\d+)M)?", iso_str or "")
    if not match:
        return 0
    return int(match.group(1) or 0) * 60 + int(match.group(2) or 0)


def _duffel_headers() -> dict:
    return {
        "Authorization": f"Bearer {settings.DUFFEL_API_TOKEN}",
        "Duffel-Version": "v2",
        "Accept": "application/json",
        "Content-Type": "application/json",
    }


def _parse_duffel_offers(payload: dict, query: FlightSearchQuery) -> list[NormalizedItinerary]:
    data = payload.get("data") or {}
    offers = data.get("offers") or []
    results: list[NormalizedItinerary] = []

    for offer in offers:
        slices = offer.get("slices") or []
        if not slices:
            continue

        segments: list[SegmentInfo] = []
        baggage_parts: list[str] = []

        for leg_idx, slc in enumerate(slices):
            for seg in slc.get("segments") or []:
                carrier = seg.get("marketing_carrier") or {}
                code = str(carrier.get("iata_code") or "").upper()
                num = str(seg.get("marketing_carrier_flight_number") or "").strip()
                origin_ap = (seg.get("origin") or {}).get("iata_code") or ""
                dest_ap = (seg.get("destination") or {}).get("iata_code") or ""
                segments.append(
                    SegmentInfo(
                        leg_index=leg_idx,
                        carrier_code=code,
                        carrier_name=str(carrier.get("name") or code or "Airline"),
                        flight_number=f"{code}{num}" if code and not num.startswith(code) else num,
                        origin=str(origin_ap).upper(),
                        destination=str(dest_ap).upper(),
                        departure_time=str(seg.get("departing_at") or ""),
                        arrival_time=str(seg.get("arriving_at") or ""),
                        duration_minutes=_parse_iso_duration(seg.get("duration", "")),
                        aircraft=str((seg.get("aircraft") or {}).get("name") or ""),
                    )
                )
                if not baggage_parts and seg.get("passengers"):
                    for bag in seg["passengers"][0].get("baggages") or []:
                        qty = bag.get("quantity", 0)
                        btype = str(bag.get("type") or "").replace("_", " ").title()
                        if qty:
                            baggage_parts.append(f"{qty}x {btype}")

        if not segments:
            continue

        out_segs = [s for s in segments if s.leg_index == 0]
        in_segs = [s for s in segments if s.leg_index == 1]

        ret_no, ret_dep, ret_arr, ret_dur, ret_stops, ret_stopovers = "", "", "", 0, 0, ""
        if len(slices) > 1 and in_segs:
            ret_no = " / ".join(s.flight_number for s in in_segs)
            ret_dep = in_segs[0].departure_time
            ret_arr = in_segs[-1].arrival_time
            ret_dur = _parse_iso_duration(slices[1].get("duration", ""))
            ret_stops = max(0, len(in_segs) - 1)
            ret_stopovers = ", ".join(s.destination for s in in_segs[:-1] if s.destination)

        total_price: Decimal | None = None
        currency = str(offer.get("total_currency") or query.currency)
        try:
            if offer.get("total_amount") is not None:
                val = Decimal(str(offer["total_amount"]))
                if val > 0:
                    total_price = val
        except (InvalidOperation, TypeError):
            total_price = None

        owner = offer.get("owner") or {}
        first_out = out_segs[0]
        last_out = out_segs[-1]
        sig = compute_itinerary_signature(segments, query.travel_class)

        results.append(
            NormalizedItinerary(
                itinerary_signature=sig,
                airline_name=str(owner.get("name") or first_out.carrier_name),
                airline_code=str(owner.get("iata_code") or first_out.carrier_code),
                flight_number=" / ".join(s.flight_number for s in out_segs),
                origin_code=first_out.origin or query.origin_code,
                destination_code=last_out.destination or query.destination_code,
                departure_time=first_out.departure_time,
                arrival_time=last_out.arrival_time,
                duration_minutes=_parse_iso_duration(slices[0].get("duration", ""))
                or sum(s.duration_minutes for s in out_segs),
                stops=max(0, len(out_segs) - 1),
                stopover_airports=", ".join(s.destination for s in out_segs[:-1] if s.destination),
                segments=segments,
                baggage_info=", ".join(baggage_parts),
                cabin_class=query.travel_class,
                indicative_price=total_price,
                currency=currency,
                return_flight_number=ret_no,
                return_departure_time=ret_dep,
                return_arrival_time=ret_arr,
                return_duration_minutes=ret_dur,
                return_stops=ret_stops,
                return_stopover_airports=ret_stopovers,
                source_api="Duffel",
                provider_token=f"duffel:{offer.get('id', '')}",
                is_demo=False,
            )
        )

    return results


def search_duffel_itineraries(query: FlightSearchQuery, user=None) -> ProviderFetchResult:
    """Search live flight offers via Duffel v2 Offer Requests API."""
    summary = f"{query.origin_code}->{query.destination_code} ({query.departure_date})"
    logs: list[dict] = []

    if not settings.DUFFEL_API_TOKEN:
        return ProviderFetchResult(
            provider_name="Duffel",
            itineraries=[],
            mode="live",
            status="unconfigured",
            message="Duffel token is not configured.",
            log_entries=logs,
        )

    slices = [
        {
            "origin": query.origin_code,
            "destination": query.destination_code,
            "departure_date": query.departure_date,
        }
    ]
    if query.trip_type == "round_trip" and query.return_date:
        slices.append(
            {
                "origin": query.destination_code,
                "destination": query.origin_code,
                "departure_date": query.return_date,
            }
        )

    passengers = (
        [{"type": "adult"} for _ in range(query.adults)]
        + [{"type": "child"} for _ in range(query.children)]
        + [{"type": "infant_without_seat"} for _ in range(query.infants)]
    )

    body = {
        "data": {
            "slices": slices,
            "passengers": passengers,
            "cabin_class": query.travel_class,
        }
    }

    start = time.monotonic()
    try:
        resp = requests.post(
            DUFFEL_OFFER_REQUESTS_URL,
            params={"return_offers": "true"},
            json=body,
            headers=_duffel_headers(),
            timeout=settings.EXTERNAL_API_TIMEOUT,
        )
        elapsed_ms = int((time.monotonic() - start) * 1000)

        if resp.status_code in (401, 403):
            err_body = resp.text[:300]
            logger.error(
                "Duffel auth failure: status=%s route=%s->%s date=%s error=%s",
                resp.status_code,
                query.origin_code,
                query.destination_code,
                query.departure_date,
                err_body,
            )
            logs.append(
                {
                    "provider": "Duffel",
                    "endpoint": DUFFEL_OFFER_REQUESTS_URL,
                    "category": "search",
                    "query_summary": summary,
                    "status_code": resp.status_code,
                    "response_time_ms": elapsed_ms,
                    "is_success": False,
                    "mode": "live",
                    "error_message": f"Authentication failure ({resp.status_code}): {err_body}",
                    "user": user,
                }
            )
            return ProviderFetchResult(
                provider_name="Duffel",
                itineraries=[],
                mode="live",
                status="auth_error",
                message="Duffel authentication failed.",
                log_entries=logs,
            )

        if not resp.ok:
            raise requests.HTTPError(f"HTTP {resp.status_code}: {resp.text[:240]}", response=resp)

        payload = resp.json()
        data = payload.get("data") or {}
        offer_request_id = str(data.get("id") or "")
        raw_offers = data.get("offers") or []

        # Fetch additional offers via GET /air/offers if inline offers are empty and offer_request_id exists
        if not raw_offers and offer_request_id:
            page_resp = requests.get(
                DUFFEL_OFFERS_URL,
                params={"offer_request_id": offer_request_id, "limit": 50},
                headers=_duffel_headers(),
                timeout=settings.EXTERNAL_API_TIMEOUT,
            )
            if page_resp.ok:
                raw_offers = page_resp.json().get("data") or []
                payload = {"data": {"offers": raw_offers, "id": offer_request_id}}

        itineraries = _parse_duffel_offers(payload, query)
        logger.info(
            "Duffel search completed: request_id=%s route=%s->%s date=%s pax=%s class=%s status=%s raw_offers=%d processed=%d",
            offer_request_id or "-",
            query.origin_code,
            query.destination_code,
            query.departure_date,
            query.total_passengers,
            query.travel_class,
            resp.status_code,
            len(raw_offers),
            len(itineraries),
        )
        logs.append(
            {
                "provider": "Duffel",
                "endpoint": DUFFEL_OFFER_REQUESTS_URL,
                "category": "search",
                "query_summary": f"{summary} [req:{offer_request_id or '-'}]",
                "status_code": resp.status_code,
                "response_time_ms": elapsed_ms,
                "is_success": True,
                "mode": "live",
                "user": user,
            }
        )
        return ProviderFetchResult(
            provider_name="Duffel",
            itineraries=itineraries,
            mode="live",
            status="ok" if itineraries else "empty",
            message=f"Duffel returned {len(itineraries)} flight offer(s).",
            log_entries=logs,
        )
    except requests.Timeout as exc:
        elapsed_ms = int((time.monotonic() - start) * 1000)
        logger.error(
            "Duffel timeout: route=%s->%s date=%s elapsed_ms=%d error=%s",
            query.origin_code,
            query.destination_code,
            query.departure_date,
            elapsed_ms,
            exc,
        )
        logs.append(
            {
                "provider": "Duffel",
                "endpoint": DUFFEL_OFFER_REQUESTS_URL,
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
            provider_name="Duffel",
            itineraries=[],
            mode="live",
            status="timeout",
            message=f"Duffel request timed out: {exc}",
            log_entries=logs,
        )
    except Exception as exc:
        elapsed_ms = int((time.monotonic() - start) * 1000)
        status_code = getattr(getattr(exc, "response", None), "status_code", None)
        logger.error(
            "Duffel request failure: route=%s->%s date=%s status=%s error=%s",
            query.origin_code,
            query.destination_code,
            query.departure_date,
            status_code,
            exc,
        )
        logs.append(
            {
                "provider": "Duffel",
                "endpoint": DUFFEL_OFFER_REQUESTS_URL,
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
            provider_name="Duffel",
            itineraries=[],
            mode="live",
            status="error",
            message=f"Duffel search failed: {exc}",
            log_entries=logs,
        )


def fetch_duffel_offer_details(itinerary, user=None) -> ProviderComparisonResult:
    """
    Fetch verified airline-inventory offer details for a Duffel offer ID.
    Note: Duffel returns airline inventory pricing, not third-party OTA prices.
    """
    token = (itinerary.provider_token or "").strip()
    if not settings.DUFFEL_API_TOKEN or not token.startswith("duffel:"):
        return ProviderComparisonResult(
            source_api="Duffel",
            offers=[],
            mode="live",
            status="unavailable",
            message="No Duffel offer ID for this itinerary.",
        )

    offer_id = token.split("duffel:", 1)[1]
    endpoint = f"https://api.duffel.com/air/offers/{offer_id}"
    start = time.monotonic()
    logs: list[dict] = []

    try:
        resp = requests.get(
            endpoint,
            headers=_duffel_headers(),
            timeout=settings.EXTERNAL_API_TIMEOUT,
        )
        elapsed_ms = int((time.monotonic() - start) * 1000)
        if not resp.ok:
            raise requests.HTTPError(f"HTTP {resp.status_code}: {resp.text[:240]}", response=resp)

        offer = (resp.json().get("data") or {})
        owner = offer.get("owner") or {}
        total_price = Decimal(str(offer.get("total_amount")))
        currency = str(offer.get("total_currency") or itinerary.currency)
        tax_amount = offer.get("tax_amount")

        from .booking_sites import AIRLINE_BOOKING_URLS

        airline_code = str(owner.get("iata_code") or itinerary.airline_code).upper()
        booking_url = AIRLINE_BOOKING_URLS.get(airline_code, ("", ""))[1]

        logs.append(
            {
                "provider": "Duffel",
                "endpoint": endpoint,
                "category": "search",
                "query_summary": f"Offer {offer_id}",
                "status_code": resp.status_code,
                "response_time_ms": elapsed_ms,
                "is_success": True,
                "mode": "live",
                "user": user,
            }
        )
        return ProviderComparisonResult(
            source_api="Duffel",
            offers=[
                NormalizedBookingOffer(
                    source_api="Duffel",
                    provider_name=str(owner.get("name") or itinerary.airline_name),
                    provider_type="airline",
                    fare_name="Airline Inventory Fare",
                    total_price=total_price,
                    currency=currency,
                    price_status="verified",
                    baggage_info=itinerary.baggage_info,
                    booking_url=booking_url,
                    specificity="exact_flight" if booking_url else "search_results",
                    is_demo=False,
                )
            ],
            mode="live",
            status="ok",
            message=f"Verified airline inventory offer from Duffel (Tax: {tax_amount or 'included'}).",
            log_entries=logs,
        )
    except Exception as exc:
        elapsed_ms = int((time.monotonic() - start) * 1000)
        status_code = getattr(getattr(exc, "response", None), "status_code", None)
        logs.append(
            {
                "provider": "Duffel",
                "endpoint": endpoint,
                "category": "search",
                "query_summary": f"Offer {offer_id}",
                "status_code": status_code,
                "response_time_ms": elapsed_ms,
                "is_success": False,
                "mode": "live",
                "error_message": str(exc),
                "user": user,
            }
        )
        return ProviderComparisonResult(
            source_api="Duffel",
            offers=[],
            mode="live",
            status="error",
            message=f"Duffel offer lookup failed: {exc}",
            log_entries=logs,
        )
