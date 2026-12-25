from decimal import Decimal
from .base import (
    FlightSearchQuery,
    NormalizedBookingOffer,
    NormalizedItinerary,
    SegmentInfo,
    compute_itinerary_signature,
)

# Only used when FLIGHT_API_MODE=demo explicitly (never in live mode).
DEMO_ITINERARIES = [
    ("Air India", "AI", "805", 0, "", 135, "7 kg Cabin + 25 kg Checked", Decimal("5420")),
    ("IndiGo", "6E", "204", 0, "", 130, "7 kg Cabin + 15 kg Checked", Decimal("4980")),
    ("Vistara", "UK", "955", 0, "", 140, "7 kg Cabin + 20 kg Checked", Decimal("5690")),
    ("Emirates", "EK", "511", 1, "DXB", 310, "7 kg Cabin + 30 kg Checked", Decimal("18450")),
]


def generate_demo_itineraries(provider_name: str, query: FlightSearchQuery) -> list[NormalizedItinerary]:
    results: list[NormalizedItinerary] = []
    for idx, (airline, code, num, stops, stopover, dur, bag, base_fare) in enumerate(DEMO_ITINERARIES):
        dep_t = f"{query.departure_date}T{7 + idx * 3:02d}:15"
        arr_h = 7 + idx * 3 + (dur // 60)
        arr_t = f"{query.departure_date}T{arr_h % 24:02d}:{(15 + dur) % 60:02d}"
        segs = [
            SegmentInfo(
                leg_index=0,
                carrier_code=code,
                carrier_name=airline,
                flight_number=f"{code}{num}",
                origin=query.origin_code,
                destination=query.destination_code,
                departure_time=dep_t,
                arrival_time=arr_t,
                duration_minutes=dur,
            )
        ]
        ret_no, ret_dep, ret_arr, ret_dur, ret_stops = "", "", "", 0, 0
        if query.trip_type == "round_trip" and query.return_date:
            ret_num = f"{code}{int(num) + 1}"
            ret_dep = f"{query.return_date}T{12 + idx * 2:02d}:30"
            ret_arr = f"{query.return_date}T{(12 + idx * 2 + dur // 60) % 24:02d}:45"
            ret_no = ret_num
            ret_dur = dur + 10
            ret_stops = stops
            segs.append(
                SegmentInfo(
                    leg_index=1,
                    carrier_code=code,
                    carrier_name=airline,
                    flight_number=ret_num,
                    origin=query.destination_code,
                    destination=query.origin_code,
                    departure_time=ret_dep,
                    arrival_time=ret_arr,
                    duration_minutes=ret_dur,
                )
            )
        sig = compute_itinerary_signature(segs, query.travel_class)
        results.append(
            NormalizedItinerary(
                itinerary_signature=sig,
                airline_name=airline,
                airline_code=code,
                flight_number=f"{code}{num}",
                origin_code=query.origin_code,
                destination_code=query.destination_code,
                departure_time=dep_t,
                arrival_time=arr_t,
                duration_minutes=dur,
                stops=stops,
                stopover_airports=stopover,
                segments=segs,
                baggage_info=bag,
                cabin_class=query.travel_class,
                indicative_price=base_fare * Decimal(query.total_passengers),
                currency=query.currency,
                return_flight_number=ret_no,
                return_departure_time=ret_dep,
                return_arrival_time=ret_arr,
                return_duration_minutes=ret_dur,
                return_stops=ret_stops,
                source_api=provider_name,
                is_demo=True,
            )
        )
    return results


def generate_demo_booking_offers(source_api: str, itinerary) -> list[NormalizedBookingOffer]:
    from .booking_sites import build_ota_search_url

    base = itinerary.indicative_price or Decimal("5200.00")
    search = itinerary.search
    dep_iso = search.departure_date.isoformat()
    ret_iso = search.return_date.isoformat() if search.return_date else None

    templates = {
        "SerpApi": [
            (itinerary.airline_name, "airline", Decimal("0.98"), "7 kg Cabin + 15 kg Checked"),
            ("Cleartrip", "third_party", Decimal("1.02"), "7 kg Cabin + 15 kg Checked"),
            ("MakeMyTrip", "third_party", Decimal("1.04"), "7 kg Cabin + 15 kg Checked"),
            ("Paytm", "third_party", Decimal("1.01"), "7 kg Cabin + 15 kg Checked"),
            ("Goibibo", "third_party", Decimal("1.03"), "7 kg Cabin + 15 kg Checked"),
            ("ixigo", "third_party", Decimal("1.00"), "7 kg Cabin + 15 kg Checked"),
        ],
    }
    offers = []
    for pname, ptype, mult, bag in templates.get(source_api, []):
        url = build_ota_search_url(
            pname,
            origin_code=itinerary.origin_code,
            destination_code=itinerary.destination_code,
            departure_date=dep_iso,
            return_date=ret_iso,
            trip_type=search.trip_type,
            adults=search.adults,
            children=search.children,
            infants=search.infants,
            travel_class=itinerary.cabin_class,
            airline_code=itinerary.airline_code,
        )
        offers.append(
            NormalizedBookingOffer(
                source_api=source_api,
                provider_name=pname,
                provider_type=ptype,
                fare_name="Offline Preview Fare (Not Live)",
                total_price=(base * mult).quantize(Decimal("0.01")),
                currency=itinerary.currency,
                price_status="unverified",
                baggage_info=bag,
                booking_url=url,
                specificity="search_results",
                is_demo=True,
            )
        )
    return offers
