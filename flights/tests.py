from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse

from flights.forms import FlightSearchForm
from flights.models import (
    BookingClick,
    FlightItinerary,
    FlightSearch,
    ProviderBookingOffer,
    RecentlyViewedFlight,
    SavedComparison,
)
from flask_flight_api.app import app as flask_app


class _FakeResponse:
    def __init__(self, status_code: int, payload: dict):
        self.status_code = status_code
        self._payload = payload
        self.text = str(payload)

    @property
    def ok(self) -> bool:
        return 200 <= self.status_code < 300

    def json(self):
        return self._payload


@override_settings(
    FLIGHT_API_MODE="live",
    DUFFEL_API_TOKEN="duffel_test_token",
    SERPAPI_API_KEY="test-serpapi-key",
    AVIATIONSTACK_API_KEY="",
)
class DuffelAndSerpApiWorkflowTests(TestCase):
    def _mock_requests_post(self, url, **kwargs):
        if "api.duffel.com/air/offer_requests" in url:
            return _FakeResponse(
                200,
                {
                    "data": {
                        "offers": [
                            {
                                "id": "off_duffel_6e204",
                                "total_amount": "5890.00",
                                "total_currency": "INR",
                                "tax_amount": "720.00",
                                "owner": {"name": "IndiGo", "iata_code": "6E"},
                                "slices": [
                                    {
                                        "duration": "PT1H35M",
                                        "segments": [
                                            {
                                                "origin": {"iata_code": "AMD"},
                                                "destination": {"iata_code": "DEL"},
                                                "departing_at": "2027-01-15T12:20:00",
                                                "arriving_at": "2027-01-15T13:55:00",
                                                "duration": "PT1H35M",
                                                "marketing_carrier": {"name": "IndiGo", "iata_code": "6E"},
                                                "marketing_carrier_flight_number": "204",
                                                "passengers": [{"baggages": [{"type": "checked", "quantity": 1}]}],
                                            }
                                        ],
                                    }
                                ],
                            }
                        ]
                    }
                },
            )
        raise AssertionError(f"Unexpected POST URL: {url}")

    def _mock_requests_get(self, url, **kwargs):
        params = kwargs.get("params") or {}

        if "api.duffel.com/air/offers/off_duffel_6e204" in url:
            return _FakeResponse(
                200,
                {
                    "data": {
                        "id": "off_duffel_6e204",
                        "total_amount": "5890.00",
                        "total_currency": "INR",
                        "tax_amount": "720.00",
                        "owner": {"name": "IndiGo", "iata_code": "6E"},
                    }
                },
            )

        if "serpapi.com/search.json" in url:
            if "booking_token" in params:
                return _FakeResponse(
                    200,
                    {
                        "booking_options": [
                            {
                                "together": {
                                    "book_with": "MakeMyTrip",
                                    "price": 6470,
                                    "extensions": ["24/7 customer support"],
                                    "booking_request": {"url": "https://www.makemytrip.com/flight/book?id=1"},
                                }
                            },
                            {
                                "together": {
                                    "book_with": "Paytm",
                                    "booking_request": {"url": "https://tickets.paytm.com/flights/book/6E204"},
                                }
                            },
                        ]
                    },
                )
            return _FakeResponse(
                200,
                {
                    "best_flights": [
                        {
                            "total_duration": 95,
                            "price": 6050,
                            "booking_token": "serp_tok_6e204",
                            "flights": [
                                {
                                    "airline": "IndiGo",
                                    "flight_number": "6E 204",
                                    "duration": 95,
                                    "departure_airport": {"id": "AMD", "time": "2027-01-15T12:20"},
                                    "arrival_airport": {"id": "DEL", "time": "2027-01-15T13:55"},
                                }
                            ],
                        }
                    ]
                },
            )

        raise AssertionError(f"Unexpected GET URL: {url}")

    def test_duffel_and_serpapi_two_step_workflow(self):
        dep = (date.today() + timedelta(days=10)).isoformat()
        user = User.objects.create_user(username="flyer1", password="Password123!")
        self.client.force_login(user)

        with patch("requests.post", side_effect=self._mock_requests_post), patch(
            "requests.get", side_effect=self._mock_requests_get
        ):
            search_resp = self.client.post(
                reverse("flights:search"),
                {
                    "trip_type": "one_way",
                    "origin": "AMD",
                    "destination": "DEL",
                    "departure_date": dep,
                    "adults": 1,
                    "children": 0,
                    "infants": 0,
                    "travel_class": "economy",
                },
            )
            self.assertEqual(search_resp.status_code, 302)
            search = FlightSearch.objects.first()
            self.assertIsNotNone(search)

            # Duffel + SerpApi returned identical 6E204 -> merged into ONE FlightItinerary
            self.assertEqual(FlightItinerary.objects.filter(search=search).count(), 1)
            itinerary = FlightItinerary.objects.get(search=search)

            results_resp = self.client.get(reverse("flights:results_detail", args=[search.id]))
            self.assertEqual(results_resp.status_code, 200)
            self.assertContains(results_resp, "View Prices")
            self.assertNotContains(results_resp, "MakeMyTrip")

            compare_resp = self.client.get(reverse("flights:compare_price", args=[itinerary.id]))
            self.assertEqual(compare_resp.status_code, 200)
            self.assertContains(compare_resp, "IndiGo")
            self.assertContains(compare_resp, "MakeMyTrip")
            self.assertContains(compare_resp, "Lowest Price")
            self.assertNotContains(compare_resp, "DUFFEL_API_TOKEN")

            offers = list(ProviderBookingOffer.objects.filter(itinerary=itinerary))
            priced = [o for o in offers if o.total_price is not None]
            self.assertEqual([o.provider_name for o in priced], ["IndiGo", "MakeMyTrip"])
            self.assertTrue(priced[0].is_cheapest)
            self.assertEqual(priced[0].total_price, Decimal("5890.00"))

            self.assertTrue(RecentlyViewedFlight.objects.filter(user=user, itinerary=itinerary).exists())
            self.client.post(reverse("flights:toggle_save", args=[itinerary.id]))
            self.assertTrue(SavedComparison.objects.filter(user=user, itinerary=itinerary).exists())

            book_resp = self.client.get(reverse("flights:book_provider", args=[priced[0].id]))
            self.assertEqual(book_resp.status_code, 302)
            self.assertEqual(book_resp["Location"], "https://www.goindigo.in/")
            self.assertEqual(BookingClick.objects.filter(provider_name="IndiGo").count(), 1)

    def test_flask_flight_api_health_and_validation(self):
        client = flask_app.test_client()
        health = client.get("/health")
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.get_json()["service"], "flycompare-flask-flight-api")

        bad_req = client.post("/api/flights/search", json={"origin": "DE", "destination": "AMD"})
        self.assertEqual(bad_req.status_code, 400)

    def test_past_dates_and_invalid_return_dates_are_rejected(self):
        yesterday = (date.today() - timedelta(days=1)).isoformat()
        today = date.today().isoformat()
        next_week = (date.today() + timedelta(days=7)).isoformat()

        past_one_way = FlightSearchForm(
            data={
                "trip_type": "one_way",
                "origin": "AMD",
                "destination": "DEL",
                "departure_date": yesterday,
                "adults": 1,
                "travel_class": "economy",
            }
        )
        self.assertFalse(past_one_way.is_valid())
        self.assertIn("departure_date", past_one_way.errors)

        bad_round_trip = FlightSearchForm(
            data={
                "trip_type": "round_trip",
                "origin": "AMD",
                "destination": "DEL",
                "departure_date": next_week,
                "return_date": today,
                "adults": 1,
                "travel_class": "economy",
            }
        )
        self.assertFalse(bad_round_trip.is_valid())
        self.assertIn("return_date", bad_round_trip.errors)
