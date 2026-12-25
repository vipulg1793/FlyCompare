from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from accounts.models import CustomerProfile
from core.models import Airport


class CoreViewsTests(TestCase):
    def test_home_page_loads_dark_theme_and_seeds_airports(self):
        response = self.client.get(reverse("core:home"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "FlyCompare")
        self.assertContains(response, 'data-bs-theme="dark"')
        self.assertTrue(Airport.objects.exists())

    def test_airport_autocomplete_by_name_and_code(self):
        self.client.get(reverse("core:home"))
        by_code = self.client.get(reverse("core:airport_autocomplete"), {"q": "DEL"})
        self.assertEqual(by_code.status_code, 200)
        self.assertTrue(any(a["iata_code"] == "DEL" for a in by_code.json()["airports"]))

        by_name = self.client.get(reverse("core:airport_autocomplete"), {"q": "Heathrow"})
        self.assertEqual(by_name.status_code, 200)
        self.assertTrue(any(a["iata_code"] == "LHR" for a in by_name.json()["airports"]))

    def test_resolve_airport_code_matches_city_prefix(self):
        from core.services import resolve_airport_code

        code, name = resolve_airport_code("ahm")
        self.assertEqual(code, "AMD")
        self.assertIn("Sardar Vallabhbhai Patel", name)

    def test_admin_monitor_and_powerbi_csv_exports(self):
        self.assertEqual(self.client.get(reverse("core:admin_monitor")).status_code, 302)

        staff = User.objects.create_user(username="staffadmin", password="Password123!", is_staff=True)
        CustomerProfile.objects.create(
            user=staff,
            full_name="Staff Admin",
            email="staff@example.com",
            mobile_number="+91 9876543210",
        )
        self.client.force_login(staff)

        monitor_resp = self.client.get(reverse("core:admin_monitor"))
        self.assertEqual(monitor_resp.status_code, 200)
        self.assertContains(monitor_resp, "Power BI CSV Exports")

        for dataset in ("customers", "routes", "airlines", "providers", "monthly_trends", "booking_clicks"):
            csv_resp = self.client.get(reverse("core:powerbi_export_csv", args=[dataset]))
            self.assertEqual(csv_resp.status_code, 200)
            self.assertIn("text/csv", csv_resp["Content-Type"])
