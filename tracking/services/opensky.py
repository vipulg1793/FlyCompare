import time
import requests
from django.conf import settings
from core.services import log_api_usage

IATA_TO_ICAO_AIRLINE = {
    "AI": "AIC",
    "6E": "IGO",
    "UK": "VTI",
    "SG": "SEJ",
    "QP": "AKJ",
    "IX": "AXB",
    "EK": "UAE",
    "EY": "ETD",
    "QR": "QTR",
    "BA": "BAW",
    "LH": "DLH",
    "AF": "AFR",
    "KL": "KLM",
    "SQ": "SIA",
    "TG": "THA",
    "UA": "UAL",
    "DL": "DAL",
    "AA": "AAL",
    "AC": "ACA",
    "QF": "QFA",
    "TK": "THY",
}


def _candidate_callsigns(flight_number: str) -> set[str]:
    cleaned = flight_number.strip().upper().replace(" ", "")
    candidates = {cleaned}
    if len(cleaned) >= 3:
        prefix2 = cleaned[:2]
        rest = cleaned[2:].lstrip("0") or cleaned[2:]
        if prefix2 in IATA_TO_ICAO_AIRLINE:
            icao_prefix = IATA_TO_ICAO_AIRLINE[prefix2]
            candidates.add(f"{icao_prefix}{cleaned[2:]}")
            candidates.add(f"{icao_prefix}{rest}")
    return candidates


def fetch_opensky_state(
    flight_number: str,
    icao_callsign: str = "",
    user=None,
) -> tuple[dict | None, str | None]:
    """
    Query OpenSky Network /states/all for live aircraft telemetry matching callsign.
    Returns (telemetry_dict, error_message).
    """
    if settings.TRACKING_API_MODE == "demo":
        return None, None

    endpoint = f"{settings.OPENSKY_BASE_URL}/states/all"
    candidates = _candidate_callsigns(flight_number)
    if icao_callsign:
        candidates.add(icao_callsign.strip().upper())

    auth = None
    if settings.OPENSKY_USERNAME and settings.OPENSKY_PASSWORD:
        auth = (settings.OPENSKY_USERNAME, settings.OPENSKY_PASSWORD)

    start = time.monotonic()
    try:
        resp = requests.get(
            endpoint,
            auth=auth,
            timeout=settings.EXTERNAL_API_TIMEOUT,
        )
        elapsed_ms = int((time.monotonic() - start) * 1000)
        if not resp.ok:
            raise requests.HTTPError(f"HTTP {resp.status_code}", response=resp)

        states = resp.json().get("states") or []
        matched = None
        for row in states:
            callsign = (row[1] or "").strip().upper()
            if callsign and callsign in candidates:
                matched = row
                break

        log_api_usage(
            provider="OpenSky",
            endpoint=endpoint,
            category="tracking",
            query_summary=f"Callsigns {sorted(candidates)[:2]}",
            status_code=resp.status_code,
            response_time_ms=elapsed_ms,
            is_success=True,
            mode="live",
            user=user,
        )

        if not matched:
            return None, "Aircraft not currently broadcasting ADS-B callsign on OpenSky."

        velocity_ms = matched[9]
        velocity_kmh = round(velocity_ms * 3.6, 1) if velocity_ms is not None else None
        altitude = matched[13] if matched[13] is not None else matched[7]

        return {
            "icao24": matched[0],
            "callsign": (matched[1] or "").strip(),
            "origin_country": matched[2] or "",
            "longitude": matched[5],
            "latitude": matched[6],
            "altitude_m": round(altitude, 1) if altitude is not None else None,
            "on_ground": bool(matched[8]),
            "velocity_kmh": velocity_kmh,
            "heading": matched[10],
            "source": "opensky",
        }, None
    except Exception as exc:
        elapsed_ms = int((time.monotonic() - start) * 1000)
        status_code = getattr(getattr(exc, "response", None), "status_code", None)
        log_api_usage(
            provider="OpenSky",
            endpoint=endpoint,
            category="tracking",
            query_summary=f"Flight {flight_number}",
            status_code=status_code,
            response_time_ms=elapsed_ms,
            is_success=False,
            mode="live",
            error_message=str(exc),
            user=user,
        )
        return None, f"OpenSky error: {exc}"
