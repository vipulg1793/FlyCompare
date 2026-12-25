import json
from pathlib import Path

from django.db.models import Q

from .models import Airport, ApiUsageLog

AIRPORTS_DATA_PATH = Path(__file__).resolve().parent / "data" / "airports.json"


def ensure_airports_seeded() -> int:
    """Populate the Airport table from core/data/airports.json if empty."""
    if Airport.objects.exists():
        return 0
    if not AIRPORTS_DATA_PATH.exists():
        return 0
    records = json.loads(AIRPORTS_DATA_PATH.read_text(encoding="utf-8"))
    objs = [Airport(**item) for item in records]
    Airport.objects.bulk_create(objs, ignore_conflicts=True)
    return len(objs)


def search_airports_local_and_live(query: str, user=None, limit: int = 12) -> list[dict]:
    """Search airports by IATA/ICAO code, airport name, city, or country."""
    ensure_airports_seeded()
    cleaned = (query or "").strip()
    if not cleaned:
        qs = Airport.objects.all()[:limit]
    else:
        from django.db.models import Case, IntegerField, When

        qs = (
            Airport.objects.filter(
                Q(iata_code__icontains=cleaned)
                | Q(icao_code__icontains=cleaned)
                | Q(name__icontains=cleaned)
                | Q(city__icontains=cleaned)
                | Q(country__icontains=cleaned)
            )
            .annotate(
                relevance=Case(
                    When(iata_code__iexact=cleaned, then=0),
                    When(city__iexact=cleaned, then=1),
                    When(city__istartswith=cleaned, then=2),
                    default=3,
                    output_field=IntegerField(),
                )
            )
            .order_by("relevance", "iata_code")[:limit]
        )

    return [
        {
            "iata_code": airport.iata_code,
            "icao_code": airport.icao_code,
            "name": airport.name,
            "city": airport.city,
            "country": airport.country,
            "latitude": airport.latitude,
            "longitude": airport.longitude,
            "label": f"{airport.city} - {airport.name} ({airport.iata_code})",
        }
        for airport in qs
    ]


def resolve_airport_code(raw_input: str) -> tuple[str, str]:
    """
    Resolve an airport input such as 'DEL', 'Indira Gandhi International Airport',
    or 'New Delhi - Indira Gandhi International Airport (DEL)' into (IATA, display_name).
    """
    ensure_airports_seeded()
    text = (raw_input or "").strip()
    if not text:
        return "", ""

    # Match trailing "(DEL)" from autocomplete label
    if text.endswith(")") and "(" in text:
        candidate = text.rsplit("(", 1)[-1].rstrip(")").strip().upper()
        if len(candidate) == 3 and candidate.isalpha():
            airport = Airport.objects.filter(iata_code=candidate).first()
            return candidate, airport.name if airport else text

    upper = text.upper()
    if len(upper) == 3 and upper.isalpha():
        airport = Airport.objects.filter(iata_code=upper).first()
        if airport:
            return upper, airport.name

    airport = Airport.objects.filter(
        Q(iata_code__iexact=text) | Q(name__icontains=text) | Q(city__icontains=text)
    ).first()
    if airport:
        return airport.iata_code, airport.name

    return upper[:3], text


def log_api_usage(
    *,
    provider: str,
    endpoint: str,
    category: str,
    query_summary: str,
    status_code: int | None,
    response_time_ms: int,
    is_success: bool,
    mode: str,
    error_message: str = "",
    user=None,
) -> None:
    """Centralized helper to record API usage and errors."""
    ApiUsageLog.objects.create(
        provider=provider,
        endpoint=endpoint,
        category=category,
        query_summary=query_summary[:255],
        status_code=status_code,
        response_time_ms=max(0, int(response_time_ms)),
        is_success=is_success,
        mode=mode,
        error_message=(error_message or "")[:1000],
        user=user if getattr(user, "is_authenticated", False) else None,
    )
