from django.contrib import admin
from .models import CustomerProfile


@admin.register(CustomerProfile)
class CustomerProfileAdmin(admin.ModelAdmin):
    list_display = (
        "full_name",
        "login_id",
        "email",
        "mobile_number",
        "preferred_airport",
        "created_at",
    )
    search_fields = ("full_name", "user__username", "email", "mobile_number")
    list_filter = ("preferred_currency", "created_at")

    @admin.display(description="Login ID")
    def login_id(self, obj):
        return obj.user.username
