from django.conf import settings
from django.db import models


class CustomerProfile(models.Model):
    """Stores customer contact and preference details alongside Django User auth."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="customer_profile",
    )
    full_name = models.CharField(max_length=150)
    email = models.EmailField(db_index=True)
    mobile_number = models.CharField(max_length=20, blank=True, default="")
    preferred_airport = models.CharField(max_length=3, blank=True, default="DEL")
    preferred_currency = models.CharField(max_length=3, default="INR")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.full_name} ({self.user.username})"
