import hashlib
from dataclasses import dataclass, field
from decimal import Decimal


@dataclass
class FlightSearchQuery:
    trip_type: str  # "one_way" | "round_trip"
    origin_code: str
    origin_name: str
    destination_code: str
    destination_name: str
    departure_date: str  # YYYY-MM-DD
    return_date: str | None = None
    adults: int = 1
    children: int = 0
    infants: int = 0
    travel_class: str = "economy"  # economy | premium_economy | business | first
    currency: str = "INR"

    @property
    def total_passengers(self) -> int:
        return self.adults + self.children + self.infants


@dataclass
class SegmentInfo:
    leg_index: int  # 0 = outbound, 1 = return
    carrier_code: str
    carrier_name: str
    flight_number: str
    origin: str
    destination: str
    departure_time: str
    arrival_time: str
    duration_minutes: int = 0
    aircraft: str = ""

    def to_dict(self) -> dict:
        return {
            "leg_index": self.leg_index,
            "carrier_code": self.carrier_code,
            "carrier_name": self.carrier_name,
            "flight_number": self.flight_number,
            "origin": self.origin,
            "destination": self.destination,
            "departure_time": self.departure_time,
            "arrival_time": self.arrival_time,
            "duration_minutes": self.duration_minutes,
            "aircraft": self.aircraft,
        }


def compute_itinerary_signature(segments: list[SegmentInfo], cabin_class: str = "economy") -> str:
    """Create a deterministic signature identifying the exact flight segments and timings."""
    parts = []
    for seg in segments:
        code = (seg.carrier_code or "").strip().upper()
        fnum = (seg.flight_number or "").strip().upper().replace(" ", "")
        if code and fnum.startswith(code):
            full_no = fnum
        else:
            full_no = f"{code}{fnum}"
        dep_prefix = (seg.departure_time or "").strip()[:16]
        parts.append(
            f"{seg.leg_index}:{full_no}:{seg.origin.upper()}-{seg.destination.upper()}@{dep_prefix}"
        )
    raw = f"{cabin_class}|" + "|".join(parts)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


@dataclass
class NormalizedItinerary:
    itinerary_signature: str
    airline_name: str
    airline_code: str
    flight_number: str
    origin_code: str
    destination_code: str
    departure_time: str
    arrival_time: str
    duration_minutes: int
    stops: int
    stopover_airports: str
    segments: list[SegmentInfo] = field(default_factory=list)
    baggage_info: str = ""
    cabin_class: str = "economy"
    indicative_price: Decimal | None = None
    currency: str = "INR"
    return_flight_number: str = ""
    return_departure_time: str = ""
    return_arrival_time: str = ""
    return_duration_minutes: int = 0
    return_stops: int = 0
    return_stopover_airports: str = ""
    source_api: str = ""
    ignav_id: str = ""
    ktemia_token: str = ""
    ktemia_result_id: str = ""
    octotrip_ref: str = ""
    octotrip_booking_url: str = ""
    provider_token: str = ""
    is_demo: bool = False


@dataclass
class NormalizedBookingOffer:
    source_api: str
    provider_name: str
    provider_type: str = ""  # airline | third_party
    fare_name: str = ""
    total_price: Decimal | None = None
    currency: str = "INR"
    price_status: str = "verified"  # verified | unverified | unavailable
    baggage_info: str = ""
    booking_url: str = ""
    specificity: str = "exact_flight"  # exact_flight | search_results
    is_demo: bool = False


@dataclass
class ProviderFetchResult:
    provider_name: str
    itineraries: list[NormalizedItinerary] = field(default_factory=list)
    mode: str = "live"  # live | demo
    status: str = "ok"  # ok | unconfigured | error
    message: str = ""
    log_entries: list[dict] = field(default_factory=list)


@dataclass
class ProviderComparisonResult:
    source_api: str
    offers: list[NormalizedBookingOffer] = field(default_factory=list)
    mode: str = "live"
    status: str = "ok"  # ok | unconfigured | unavailable | error
    message: str = ""
    log_entries: list[dict] = field(default_factory=list)
