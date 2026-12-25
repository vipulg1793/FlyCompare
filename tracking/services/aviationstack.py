import time
import requests
from django.conf import settings
from core.services import log_api_usage


def fetch_aviationstack_flight(flight_number: str, user=None) -> tuple[dict | None, str | None]:
    """
    Query Aviationstack /flights for schedule, airline, airports, status, and live position.
    Returns (flight_dict, error_message).
    """
    if not settings.AVIATIONSTACK_API_KEY or settings.TRACKING_API_MODE == "demo":
        return None, None

    endpoint = f"{settings.AVIATIONSTACK_BASE_URL}/flights"
    cleaned = flight_number.strip().upper().replace(" ", "")
    start = time.monotonic()
    try:
        resp = requests.get(
            endpoint,
            params={
                "access_key": settings.AVIATIONSTACK_API_KEY,
                "flight_iata": cleaned,
                "limit": 1,
            },
            timeout=settings.EXTERNAL_API_TIMEOUT,
        )
        elapsed_ms = int((time.monotonic() - start) * 1000)
        if not resp.ok:
            raise requests.HTTPError(f"HTTP {resp.status_code}", response=resp)

        payload = resp.json()
        if "error" in payload:
            err_msg = payload["error"].get("message") or str(payload["error"])
            raise ValueError(err_msg)

        items = payload.get("data") or []
        log_api_usage(
            provider="Aviationstack",
            endpoint=endpoint,
            category="tracking",
            query_summary=f"Flight {cleaned}",
            status_code=resp.status_code,
            response_time_ms=elapsed_ms,
            is_success=True,
            mode="live",
            user=user,
        )
        if not items:
            return None, f"Aviationstack found no active record for {cleaned}."

        item = items[0]
        airline = item.get("airline") or {}
        flight_info = item.get("flight") or {}
        dep = item.get("departure") or {}
        arr = item.get("arrival") or {}
        live = item.get("live") or {}

        return {
            "flight_number": flight_info.get("iata") or cleaned,
            "icao_number": flight_info.get("icao") or "",
            "airline_name": airline.get("name") or "Unknown Airline",
            "status": (item.get("flight_status") or "scheduled").replace("_", " ").title(),
            "origin_code": dep.get("iata") or "",
            "origin_name": dep.get("airport") or "",
            "origin_terminal": dep.get("terminal") or "",
            "origin_gate": dep.get("gate") or "",
            "scheduled_departure": dep.get("scheduled") or "",
            "destination_code": arr.get("iata") or "",
            "destination_name": arr.get("airport") or "",
            "destination_terminal": arr.get("terminal") or "",
            "destination_gate": arr.get("gate") or "",
            "scheduled_arrival": arr.get("scheduled") or "",
            "latitude": live.get("latitude"),
            "longitude": live.get("longitude"),
            "altitude_m": live.get("altitude"),
            "velocity_kmh": live.get("speed_horizontal"),
            "heading": live.get("direction"),
            "source": "aviationstack",
        }, None
    except Exception as exc:
        elapsed_ms = int((time.monotonic() - start) * 1000)
        status_code = getattr(getattr(exc, "response", None), "status_code", None)
        log_api_usage(
            provider="Aviationstack",
            endpoint=endpoint,
            category="tracking",
            query_summary=f"Flight {cleaned}",
            status_code=status_code,
            response_time_ms=elapsed_ms,
            is_success=False,
            mode="live",
            error_message=str(exc),
            user=user,
        )
        return None, f"Aviationstack error: {exc}"
