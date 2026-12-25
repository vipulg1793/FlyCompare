from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from accounts.models import CustomerProfile


class AccountsTests(TestCase):
    def test_customer_registration_login_and_profile_update(self):
        resp = self.client.post(
            reverse("accounts:register"),
            {
                "username": "vipul_fly",
                "full_name": "Vipul Garg",
                "email": "vipul@example.com",
                "mobile_number": "+91 9876543210",
                "password1": "StrongPass123!",
                "password2": "StrongPass123!",
            },
        )
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(User.objects.filter(username="vipul_fly").exists())
        profile = CustomerProfile.objects.get(user__username="vipul_fly")
        self.assertEqual(profile.mobile_number, "+91 9876543210")

        # Update profile
        update_resp = self.client.post(
            reverse("accounts:profile"),
            {
                "action": "update_profile",
                "full_name": "Vipul Kumar Garg",
                "email": "vipul@example.com",
                "mobile_number": "+91 9876500000",
                "preferred_airport": "bom",
                "preferred_currency": "USD",
            },
        )
        self.assertEqual(update_resp.status_code, 302)
        profile.refresh_from_db()
        self.assertEqual(profile.full_name, "Vipul Kumar Garg")
        self.assertEqual(profile.preferred_airport, "BOM")

        # Logout and login again
        self.client.get(reverse("accounts:logout"))
        login_resp = self.client.post(
            reverse("accounts:login"),
            {"username": "vipul_fly", "password": "StrongPass123!"},
        )
        self.assertEqual(login_resp.status_code, 302)
