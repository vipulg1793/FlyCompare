from datetime import date
from urllib.parse import urlencode

from flights.services.base import NormalizedBookingOffer

AIRLINE_BOOKING_URLS = {
    "6E": ("IndiGo", "https://www.goindigo.in/", "goindigo.in"),
    "AI": ("Air India", "https://www.airindia.com/", "airindia.com"),
    "IX": ("Air India Express", "https://www.airindiaexpress.com/", "airindiaexpress.com"),
    "UK": ("Vistara", "https://www.airindia.com/", "airindia.com"),
    "QP": ("Akasa Air", "https://www.akasaair.com/", "akasaair.com"),
    "SG": ("SpiceJet", "https://www.spicejet.com/", "spicejet.com"),
    "EK": ("Emirates", "https://www.emirates.com/", "emirates.com"),
    "QR": ("Qatar Airways", "https://www.qatarairways.com/", "qatarairways.com"),
    "EY": ("Etihad Airways", "https://www.etihad.com/", "etihad.com"),
    "BA": ("British Airways", "https://www.britishairways.com/", "britishairways.com"),
    "LH": ("Lufthansa", "https://www.lufthansa.com/", "lufthansa.com"),
    "SQ": ("Singapore Airlines", "https://www.singaporeair.com/", "singaporeair.com"),
}

PROVIDER_DOMAINS = {
    "MakeMyTrip": "makemytrip.com",
    "Goibibo": "goibibo.com",
    "Cleartrip": "cleartrip.com",
    "Paytm": "paytm.com",
    "ixigo": "ixigo.com",
    "EaseMyTrip": "easemytrip.com",
    "Yatra": "yatra.com",
    "IndiGo": "goindigo.in",
    "Air India": "airindia.com",
    "Air India Express": "airindiaexpress.com",
    "Akasa Air": "akasaair.com",
    "SpiceJet": "spicejet.com",
    "Emirates": "emirates.com",
    "Qatar Airways": "qatarairways.com",
    "British Airways": "britishairways.com",
    "Lufthansa": "lufthansa.com",
    "Singapore Airlines": "singaporeair.com",
    "Trip.com": "trip.com",
    "Expedia": "expedia.com",
    "Kayak": "kayak.com",
}

PROVIDER_ALIASES = {
    "MAKEMYTRIP": "MakeMyTrip",
    "MMT": "MakeMyTrip",
    "GOIBIBO": "Goibibo",
    "CLEARTRIP": "Cleartrip",
    "PAYTM": "Paytm",
    "EASEMYTRIP": "EaseMyTrip",
    "EMT": "EaseMyTrip",
    "IXIGO": "ixigo",
    "YATRA": "Yatra",
    "TRIP": "Trip.com",
    "TRIP.COM": "Trip.com",
    "EXPEDIA": "Expedia",
    "KAYAK": "Kayak",
    "BOOKING": "Booking.com",
    "AIRINDIAEXPRESS": "Air India Express",
    "AIRINDIA": "Air India",
    "INDIGO": "IndiGo",
}

INDIAN_AIRPORTS = {
    "DEL", "BOM", "BLR", "MAA", "HYD", "CCU", "AMD", "PNQ", "GOI", "GOX",
    "COK", "JAI", "LKO", "ATQ", "IXC", "GAU", "SXR", "TRV", "VNS", "PAT",
}


def normalize_booking_provider_name(raw_name: str) -> str:
    cleaned = (raw_name or "").strip()
    if not cleaned:
        return "Partner Booking Site"
    upper = cleaned.upper().replace(" ", "")
    for key, canonical in PROVIDER_ALIASES.items():
        if key in upper:
            return canonical
    return cleaned


def get_provider_logo_url(provider_name: str) -> str:
    canonical = normalize_booking_provider_name(provider_name)
    domain = PROVIDER_DOMAINS.get(canonical, "")
    if not domain:
        return ""
    return f"https://www.google.com/s2/favicons?domain={domain}&sz=64"


def _format_ddmmyyyy(iso_date: str) -> str:
    try:
        d = date.fromisoformat(str(iso_date)[:10])
        return d.strftime("%d/%m/%Y")
    except ValueError:
        return ""


def _format_ddmmyyyy_compact(iso_date: str) -> str:
    try:
        d = date.fromisoformat(str(iso_date)[:10])
        return d.strftime("%d%m%Y")
    except ValueError:
        return ""


def _format_yyyymmdd(iso_date: str) -> str:
    try:
        d = date.fromisoformat(str(iso_date)[:10])
        return d.strftime("%Y%m%d")
    except ValueError:
        return ""


def build_ota_search_url(
    provider_name: str,
    *,
    origin_code: str,
    destination_code: str,
    departure_date: str,
    return_date: str | None = None,
    trip_type: str = "one_way",
    adults: int = 1,
    children: int = 0,
    infants: int = 0,
    travel_class: str = "economy",
    airline_code: str = "",
) -> str:
    """Build an itinerary-aware booking/search URL for genuine Indian & global booking websites."""
    origin = (origin_code or "").upper()
    dest = (destination_code or "").upper()
    is_round = trip_type == "round_trip" and bool(return_date)
    is_intl = not (origin in INDIAN_AIRPORTS and dest in INDIAN_AIRPORTS)

    if provider_name == "MakeMyTrip":
        dep_slashed = _format_ddmmyyyy(departure_date)
        itinerary_str = f"{origin}-{dest}-{dep_slashed}"
        if is_round and return_date:
            itinerary_str += f"_{dest}-{origin}-{_format_ddmmyyyy(return_date)}"
        cabin_map = {"economy": "E", "premium_economy": "PE", "business": "B", "first": "F"}
        params = urlencode(
            {
                "itinerary": itinerary_str,
                "tripType": "R" if is_round else "O",
                "paxType": f"A-{adults}_C-{children}_I-{infants}",
                "intl": "true" if is_intl else "false",
                "cabinClass": cabin_map.get(travel_class, "E"),
                "ccde": "IN",
                "lang": "eng",
            }
        )
        return f"https://www.makemytrip.com/flight/search?{params}"

    if provider_name == "Goibibo":
        dep_ymd = _format_yyyymmdd(departure_date)
        ret_ymd = _format_yyyymmdd(return_date) if is_round and return_date else ""
        cabin_map = {"economy": "E", "premium_economy": "W", "business": "B", "first": "F"}
        dom_flag = "I" if is_intl else "D"
        return (
            f"https://www.goibibo.com/flights/"
            f"air-{origin}-{dest}-{dep_ymd}-{ret_ymd}-{adults}-{children}-{infants}-"
            f"{cabin_map.get(travel_class, 'E')}-{dom_flag}/"
        )

    if provider_name == "Cleartrip":
        cabin_map = {
            "economy": "Economy",
            "premium_economy": "Premium Economy",
            "business": "Business",
            "first": "First",
        }
        query = {
            "from": origin,
            "to": dest,
            "depart_date": _format_ddmmyyyy(departure_date),
            "adults": adults,
            "childs": children,
            "infants": infants,
            "class": cabin_map.get(travel_class, "Economy"),
            "trip_type": "roundtrip" if is_round else "oneway",
        }
        if is_round and return_date:
            query["return_date"] = _format_ddmmyyyy(return_date)
        return f"https://www.cleartrip.com/flights/results?{urlencode(query)}"

    if provider_name == "Paytm":
        cabin_map = {"economy": "E", "premium_economy": "W", "business": "B", "first": "F"}
        dep_iso = str(departure_date)[:10]
        base = f"https://tickets.paytm.com/flights/flightSearch/{origin}/{dest}/{adults}/{children}/{infants}/{cabin_map.get(travel_class, 'E')}/{dep_iso}"
        if is_round and return_date:
            base += f"/{str(return_date)[:10]}"
        return base

    if provider_name == "ixigo":
        cabin_map = {"economy": "e", "premium_economy": "w", "business": "b", "first": "f"}
        query = {
            "from": origin,
            "to": dest,
            "date": _format_ddmmyyyy_compact(departure_date),
            "returnDate": _format_ddmmyyyy_compact(return_date) if is_round and return_date else "",
            "adults": adults,
            "children": children,
            "infants": infants,
            "class": cabin_map.get(travel_class, "e"),
        }
        return f"https://www.ixigo.com/search/result/flight?{urlencode(query)}"

    if provider_name == "EaseMyTrip":
        return "https://www.easemytrip.com/flights.html"

    if provider_name == "Yatra":
        return "https://www.yatra.com/flights"

    if provider_name == "IndiGo":
        return "https://www.goindigo.in/"

    if provider_name == "Air India":
        return "https://www.airindia.com/"

    code = (airline_code or "").upper()
    if code in AIRLINE_BOOKING_URLS:
        return AIRLINE_BOOKING_URLS[code][1]

    return "https://www.makemytrip.com/flights/"


def build_direct_booking_links_for_search(search) -> list[dict]:
    """Build direct search/booking links for genuine booking websites when live fare APIs are unconfigured."""
    sites = [
        "MakeMyTrip",
        "Goibibo",
        "Cleartrip",
        "Paytm",
        "ixigo",
        "EaseMyTrip",
        "Yatra",
        "IndiGo",
        "Air India",
    ]
    dep_iso = search.departure_date.isoformat()
    ret_iso = search.return_date.isoformat() if search.return_date else None
    links = []
    for site in sites:
        url = build_ota_search_url(
            site,
            origin_code=search.origin_code,
            destination_code=search.destination_code,
            departure_date=dep_iso,
            return_date=ret_iso,
            trip_type=search.trip_type,
            adults=search.adults,
            children=search.children,
            infants=search.infants,
            travel_class=search.travel_class,
        )
        links.append(
            {
                "provider_name": site,
                "logo_url": get_provider_logo_url(site),
                "url": url,
                "note": (
                    "Pre-filled route, dates & passengers"
                    if site in ("MakeMyTrip", "Goibibo", "Cleartrip", "Paytm", "ixigo")
                    else "Official booking website"
                ),
            }
        )
    return links


def append_unavailable_genuine_providers(
    existing_offers: list[NormalizedBookingOffer],
    itinerary,
) -> list[NormalizedBookingOffer]:
    """
    Append major genuine booking websites (MakeMyTrip, Goibibo, Cleartrip, Paytm,
    IndiGo, Air India, ixigo, EaseMyTrip, Yatra) marked 'Price unavailable' if no
    live API returned a verified price for them.
    """
    search = itinerary.search
    dep_iso = search.departure_date.isoformat()
    ret_iso = search.return_date.isoformat() if search.return_date else None

    seen_names = {normalize_booking_provider_name(o.provider_name).lower() for o in existing_offers}
    enriched = list(existing_offers)

    candidate_sites: list[tuple[str, str]] = []
    airline_code = (itinerary.airline_code or "").upper()
    if airline_code in AIRLINE_BOOKING_URLS:
        candidate_sites.append((AIRLINE_BOOKING_URLS[airline_code][0], "airline"))

    for site_name, ptype in (
        ("MakeMyTrip", "third_party"),
        ("Goibibo", "third_party"),
        ("Cleartrip", "third_party"),
        ("Paytm", "third_party"),
        ("ixigo", "third_party"),
        ("EaseMyTrip", "third_party"),
        ("Yatra", "third_party"),
        ("IndiGo", "airline"),
        ("Air India", "airline"),
    ):
        candidate_sites.append((site_name, ptype))

    for site_name, ptype in candidate_sites:
        if site_name.lower() in seen_names:
            continue
        url = build_ota_search_url(
            site_name,
            origin_code=itinerary.origin_code,
            destination_code=itinerary.destination_code,
            departure_date=dep_iso,
            return_date=ret_iso,
            trip_type=search.trip_type,
            adults=search.adults,
            children=search.children,
            infants=search.infants,
            travel_class=itinerary.cabin_class,
            airline_code=airline_code,
        )
        enriched.append(
            NormalizedBookingOffer(
                source_api="Direct Booking Link",
                provider_name=site_name,
                provider_type=ptype,
                fare_name="Check fare on booking website",
                total_price=None,
                currency=itinerary.currency,
                price_status="unavailable",
                baggage_info=itinerary.baggage_info or "Verify on booking website",
                booking_url=url,
                specificity="search_results",
                is_demo=False,
            )
        )
        seen_names.add(site_name.lower())

    return enriched
