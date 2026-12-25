from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme

from flights.models import BookingClick, FlightSearch
from tracking.models import FlightTrackingLog
from .forms import CustomerLoginForm, CustomerProfileForm, CustomerRegistrationForm
from .models import CustomerProfile


def register_view(request):
    if request.user.is_authenticated:
        return redirect("core:home")

    if request.method == "POST":
        form = CustomerRegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(
                request,
                f"Welcome to FlyCompare, {user.customer_profile.full_name}! Your account has been created.",
            )
            next_url = request.POST.get("next") or request.GET.get("next") or ""
            if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
                return redirect(next_url)
            return redirect("core:home")
    else:
        form = CustomerRegistrationForm()

    return render(request, "accounts/register.html", {"form": form})


def login_view(request):
    if request.user.is_authenticated:
        return redirect("core:home")

    if request.method == "POST":
        form = CustomerLoginForm(request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            login(request, user)
            messages.success(request, f"Welcome back, {user.username}!")
            next_url = request.POST.get("next") or request.GET.get("next") or ""
            if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
                return redirect(next_url)
            return redirect("core:home")
    else:
        form = CustomerLoginForm(request)

    return render(request, "accounts/login.html", {"form": form})


def logout_view(request):
    logout(request)
    messages.info(request, "You have been logged out securely.")
    return redirect("core:home")


@login_required
def profile_view(request):
    profile, _ = CustomerProfile.objects.get_or_create(
        user=request.user,
        defaults={
            "full_name": request.user.get_full_name() or request.user.username,
            "email": request.user.email or "",
            "mobile_number": "",
        },
    )

    profile_form = CustomerProfileForm(instance=profile)
    password_form = PasswordChangeForm(user=request.user)
    for field in password_form.fields.values():
        field.widget.attrs["class"] = "form-control"

    if request.method == "POST":
        action = request.POST.get("action", "update_profile")
        if action == "change_password":
            password_form = PasswordChangeForm(user=request.user, data=request.POST)
            for field in password_form.fields.values():
                field.widget.attrs["class"] = "form-control"
            if password_form.is_valid():
                user = password_form.save()
                update_session_auth_hash(request, user)
                messages.success(request, "Your password has been updated.")
                return redirect("accounts:profile")
        else:
            profile_form = CustomerProfileForm(request.POST, instance=profile)
            if profile_form.is_valid():
                saved = profile_form.save()
                request.user.email = saved.email
                parts = saved.full_name.split(None, 1)
                request.user.first_name = parts[0]
                request.user.last_name = parts[1] if len(parts) > 1 else ""
                request.user.save(update_fields=["email", "first_name", "last_name"])
                messages.success(request, "Your customer profile has been updated.")
                return redirect("accounts:profile")

    recent_searches = FlightSearch.objects.filter(user=request.user)[:10]
    recent_clicks = BookingClick.objects.filter(user=request.user)[:10]
    recent_tracking = FlightTrackingLog.objects.filter(user=request.user)[:10]

    return render(
        request,
        "accounts/profile.html",
        {
            "profile": profile,
            "profile_form": profile_form,
            "password_form": password_form,
            "recent_searches": recent_searches,
            "recent_clicks": recent_clicks,
            "recent_tracking": recent_tracking,
        },
    )
