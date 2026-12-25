from django.http import HttpResponseRedirect
from django.shortcuts import render

from .forms import FlightTrackingForm
from .models import FlightTrackingLog


def tracking_view(request):
    """
    Flight Tracking page: validates alphanumeric flight number, records the lookup
    (associated with request.user when authenticated), and redirects to Flightradar24.
    """
    error_message = ""
    if request.method == "POST":
        form = FlightTrackingForm(request.POST)
        if form.is_valid():
            normalized = form.cleaned_data["flight_number"]
            FlightTrackingLog.objects.create(
                user=request.user if request.user.is_authenticated else None,
                query_type="flight_number",
                flight_number=normalized.upper(),
                data_source="flightradar24",
            )
            return HttpResponseRedirect(
                f"https://www.flightradar24.com/data/flights/{normalized}"
            )
        error_message = next(iter(form.errors.get("flight_number", [])), "Enter a valid flight number.")
    else:
        form = FlightTrackingForm()

    recent_logs = None
    if request.user.is_authenticated:
        recent_logs = (
            FlightTrackingLog.objects.filter(
                user=request.user,
                query_type="flight_number",
            )
            .exclude(data_source="demo")
            .order_by("-searched_at")[:10]
        )

    return render(
        request,
        "tracking/tracking.html",
        {
            "flight_form": form,
            "error_message": error_message,
            "recent_logs": recent_logs,
        },
    )
