from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from tracking.models import FlightTrackingLog


class FlightTrackingTests(TestCase):
    def test_tracking_page_has_single_button_and_target_blank(self):
        resp = self.client.get(reverse("tracking:index"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Track Flight")
        self.assertContains(resp, 'target="_blank"')
        self.assertNotContains(resp, "Track on Flightradar24")
        self.assertNotContains(resp, "temporarily unavailable")

    def test_valid_flight_numbers_redirect_and_save_log(self):
        cases = [
            ("DE 1519", "de1519", "DE1519"),
            ("DE-1519", "de1519", "DE1519"),
            ("AI101", "ai101", "AI101"),
            ("EK511", "ek511", "EK511"),
        ]
        for raw, expected_slug, expected_stored in cases:
            resp = self.client.post(reverse("tracking:index"), {"flight_number": raw})
            self.assertEqual(resp.status_code, 302)
            self.assertEqual(
                resp["Location"],
                f"https://www.flightradar24.com/data/flights/{expected_slug}",
            )
            self.assertTrue(
                FlightTrackingLog.objects.filter(
                    flight_number=expected_stored,
                    data_source="flightradar24",
                ).exists()
            )

    def test_empty_or_invalid_flight_number_shows_error_without_redirect(self):
        for bad in ("", "   ", "AI@101!", "DE 15-19#"):
            resp = self.client.post(reverse("tracking:index"), {"flight_number": bad})
            self.assertEqual(resp.status_code, 200)
        self.assertEqual(FlightTrackingLog.objects.count(), 0)

    def test_tracking_history_is_isolated_per_user_and_hidden_when_logged_out(self):
        # Legacy/anonymous lookup with user=None
        FlightTrackingLog.objects.create(
            user=None,
            query_type="flight_number",
            flight_number="LH761",
            data_source="flightradar24",
        )

        # Visitor who is not logged in sees prompt, not LH761
        anon_resp = self.client.get(reverse("tracking:index"))
        self.assertContains(anon_resp, "to see your tracking history")
        self.assertNotContains(anon_resp, "LH761")

        # Two separate accounts
        alice = User.objects.create_user(username="alice", password="Password123!")
        bob = User.objects.create_user(username="bob", password="Password123!")

        # New account sees "No lookups yet."
        self.client.force_login(alice)
        alice_empty = self.client.get(reverse("tracking:index"))
        self.assertContains(alice_empty, "No lookups yet.")
        self.assertNotContains(alice_empty, "LH761")

        # Alice tracks AI101
        self.client.post(reverse("tracking:index"), {"flight_number": "AI101"})
        alice_page = self.client.get(reverse("tracking:index"))
        self.assertContains(alice_page, '<td class="fw-semibold">AI101</td>')
        self.assertNotContains(alice_page, "LH761")

        # Bob tracks EK511 and sees only EK511
        self.client.force_login(bob)
        bob_empty = self.client.get(reverse("tracking:index"))
        self.assertContains(bob_empty, "No lookups yet.")
        self.assertNotContains(bob_empty, '<td class="fw-semibold">AI101</td>')

        self.client.post(reverse("tracking:index"), {"flight_number": "EK511"})
        bob_page = self.client.get(reverse("tracking:index"))
        self.assertContains(bob_page, '<td class="fw-semibold">EK511</td>')
        self.assertNotContains(bob_page, '<td class="fw-semibold">AI101</td>')
        self.assertNotContains(bob_page, "LH761")

        # Alice still sees only AI101, not EK511
        self.client.force_login(alice)
        alice_after = self.client.get(reverse("tracking:index"))
        self.assertContains(alice_after, '<td class="fw-semibold">AI101</td>')
        self.assertNotContains(alice_after, '<td class="fw-semibold">EK511</td>')
