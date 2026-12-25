import csv
from datetime import date, timedelta

from django.conf import settings
from django.contrib.admin.views.decorators import staff_member_required
from django.db.models import Avg, Count, Min
from django.db.models.functions import TruncMonth
from django.http import HttpResponse, HttpResponseBadRequest, JsonResponse
from django.shortcuts import render

from accounts.models import CustomerProfile
from flights.forms import FlightSearchForm
from flights.models import (
    BookingClick,
    FlightItinerary,
    FlightSearch,
    ProviderBookingOffer,
    RecentlyViewedFlight,
    SavedComparison,
)
from tracking.models import FlightTrackingLog
from .models import ApiUsageLog
from .services import ensure_airports_seeded, search_airports_local_and_live


def home_view(request):
    """FlyCompare Home page with dark-theme search panel and customer dashboard overview."""
    ensure_airports_seeded()
    form = FlightSearchForm()

    recent_searches = []
    recently_viewed = []
    saved_comparisons = []
    total_user_searches = 0

    if request.user.is_authenticated:
        user_searches = FlightSearch.objects.filter(user=request.user)
        total_user_searches = user_searches.count()
        recent_searches = list(user_searches[:4])
        recently_viewed = list(
            RecentlyViewedFlight.objects.filter(user=request.user)
            .select_related("itinerary", "itinerary__search")[:4]
        )
        saved_comparisons = list(
            SavedComparison.objects.filter(user=request.user)
            .select_related("itinerary", "itinerary__search")[:4]
        )

    popular_routes = [
        {"origin": "DEL", "destination": "BOM", "city": "Mumbai", "country": "India", "tag": "High Frequency"},
        {"origin": "DEL", "destination": "DXB", "city": "Dubai", "country": "UAE", "tag": "Popular International"},
        {"origin": "BOM", "destination": "LHR", "city": "London", "country": "United Kingdom", "tag": "Long Haul"},
        {"origin": "BLR", "destination": "SIN", "city": "Singapore", "country": "Singapore", "tag": "Tech Corridor"},
    ]

    return render(
        request,
        "core/home.html",
        {
            "form": form,
            "total_user_searches": total_user_searches,
            "recent_searches": recent_searches,
            "recently_viewed": recently_viewed,
            "saved_comparisons": saved_comparisons,
            "popular_routes": popular_routes,
            "default_departure_date": (date.today() + timedelta(days=7)).isoformat(),
        },
    )


def airport_autocomplete_api(request):
    """Return matching airports for code, airport name, city, or country queries."""
    query = request.GET.get("q", "")
    results = search_airports_local_and_live(query, user=request.user)
    return JsonResponse({"airports": results})


@staff_member_required
def admin_monitor_view(request):
    """Admin analytics, Power BI export center, and API usage/error monitor."""
    provider_filter = request.GET.get("provider", "").strip()
    status_filter = request.GET.get("status", "").strip()

    api_logs = ApiUsageLog.objects.all()
    if provider_filter:
        api_logs = api_logs.filter(provider__iexact=provider_filter)
    if status_filter == "error":
        api_logs = api_logs.filter(is_success=False)
    elif status_filter == "success":
        api_logs = api_logs.filter(is_success=True)

    top_destinations = (
        FlightSearch.objects.values("origin_code", "destination_code", "destination_name")
        .annotate(total=Count("id"))
        .order_by("-total")[:8]
    )
    popular_airlines = (
        FlightItinerary.objects.values("airline_name")
        .annotate(
            total_itineraries=Count("id"),
            avg_price=Avg("indicative_price"),
            min_price=Min("indicative_price"),
        )
        .order_by("-total_itineraries")[:8]
    )
    cheapest_providers = (
        ProviderBookingOffer.objects.filter(is_cheapest=True, total_price__isnull=False)
        .values("provider_name")
        .annotate(cheapest_wins=Count("id"), avg_fare=Avg("total_price"))
        .order_by("-cheapest_wins")[:8]
    )
    provider_clicks = (
        BookingClick.objects.values("provider_name")
        .annotate(total_clicks=Count("id"))
        .order_by("-total_clicks")[:8]
    )
    monthly_trends = (
        FlightSearch.objects.annotate(month=TruncMonth("created_at"))
        .values("month")
        .annotate(searches=Count("id"))
        .order_by("month")[:12]
    )

    price_agg = ProviderBookingOffer.objects.filter(total_price__isnull=False).aggregate(
        avg_price=Avg("total_price"),
        min_price=Min("total_price"),
    )
    total_searches = FlightSearch.objects.count()
    total_clicks = BookingClick.objects.count()
    conversion_rate = round((total_clicks / total_searches) * 100, 1) if total_searches else 0.0

    context = {
        "total_customers": CustomerProfile.objects.count(),
        "total_searches": total_searches,
        "total_clicks": total_clicks,
        "total_tracking_logs": FlightTrackingLog.objects.count(),
        "conversion_rate": conversion_rate,
        "avg_price": price_agg["avg_price"],
        "min_price": price_agg["min_price"],
        "top_destinations": top_destinations,
        "popular_airlines": popular_airlines,
        "cheapest_providers": cheapest_providers,
        "provider_clicks": provider_clicks,
        "monthly_trends": monthly_trends,
        "api_logs": api_logs[:50],
        "api_error_count": ApiUsageLog.objects.filter(is_success=False).count(),
        "api_total_count": ApiUsageLog.objects.count(),
        "providers": ApiUsageLog.objects.values_list("provider", flat=True).distinct(),
        "provider_filter": provider_filter,
        "status_filter": status_filter,
        "powerbi_token": settings.POWERBI_API_TOKEN,
    }
    return render(request, "core/admin_monitor.html", context)


@staff_member_required
def powerbi_export_csv(request, dataset: str):
    """Export Power BI-compatible CSV datasets for customer, fare, and redirect analytics."""
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="flycompare_{dataset}.csv"'
    writer = csv.writer(response)

    if dataset == "customers":
        writer.writerow([
            "customer_id",
            "login_id",
            "full_name",
            "email",
            "mobile_number",
            "preferred_airport",
            "preferred_currency",
            "total_searches",
            "total_bookings",
            "joined_at",
        ])
        for cp in CustomerProfile.objects.select_related("user").all():
            writer.writerow([
                cp.id,
                cp.user.username,
                cp.full_name,
                cp.email,
                cp.mobile_number,
                cp.preferred_airport,
                cp.preferred_currency,
                FlightSearch.objects.filter(user=cp.user).count(),
                BookingClick.objects.filter(user=cp.user).count(),
                cp.created_at.isoformat(),
            ])
    elif dataset == "routes":
        writer.writerow(["origin_code", "destination_code", "destination_name", "search_count", "avg_cheapest_fare"])
        rows = (
            FlightSearch.objects.values("origin_code", "destination_code", "destination_name")
            .annotate(search_count=Count("id"), avg_cheapest=Avg("cheapest_price"))
            .order_by("-search_count")
        )
        for r in rows:
            writer.writerow([r["origin_code"], r["destination_code"], r["destination_name"], r["search_count"], r["avg_cheapest"]])
    elif dataset == "airlines":
        writer.writerow(["airline_name", "itinerary_count", "avg_indicative_fare", "min_indicative_fare"])
        rows = (
            FlightItinerary.objects.values("airline_name")
            .annotate(cnt=Count("id"), avg_p=Avg("indicative_price"), min_p=Min("indicative_price"))
            .order_by("-cnt")
        )
        for r in rows:
            writer.writerow([r["airline_name"], r["cnt"], r["avg_p"], r["min_p"]])
    elif dataset == "providers":
        writer.writerow(["provider_name", "source_api", "offer_count", "cheapest_wins", "avg_total_fare", "min_total_fare"])
        rows = (
            ProviderBookingOffer.objects.values("provider_name", "source_api")
            .annotate(
                offer_count=Count("id"),
                cheapest_wins=Count("id", filter=None),
                avg_fare=Avg("total_price"),
                min_fare=Min("total_price"),
            )
            .order_by("-offer_count")
        )
        for r in rows:
            wins = ProviderBookingOffer.objects.filter(
                provider_name=r["provider_name"],
                source_api=r["source_api"],
                is_cheapest=True,
            ).count()
            writer.writerow([r["provider_name"], r["source_api"], r["offer_count"], wins, r["avg_fare"], r["min_fare"]])
    elif dataset == "monthly_trends":
        writer.writerow(["month", "total_searches"])
        rows = (
            FlightSearch.objects.annotate(month=TruncMonth("created_at"))
            .values("month")
            .annotate(total_searches=Count("id"))
            .order_by("month")
        )
        for r in rows:
            writer.writerow([r["month"].strftime("%Y-%m") if r["month"] else "", r["total_searches"]])
    elif dataset == "booking_clicks":
        writer.writerow([
            "click_id",
            "clicked_at",
            "customer_login_id",
            "customer_name",
            "customer_email",
            "customer_mobile",
            "provider_name",
            "source_api",
            "airline_name",
            "flight_number",
            "origin_code",
            "destination_code",
            "price",
            "currency",
        ])
        for c in BookingClick.objects.select_related("user", "user__customer_profile").all():
            profile = getattr(c.user, "customer_profile", None) if c.user else None
            writer.writerow([
                c.id,
                c.clicked_at.isoformat(),
                c.user.username if c.user else "",
                profile.full_name if profile else (c.user.get_full_name() if c.user else ""),
                profile.email if profile else (c.user.email if c.user else ""),
                profile.mobile_number if profile else "",
                c.provider_name,
                c.source_api,
                c.airline_name,
                c.flight_number,
                c.origin_code,
                c.destination_code,
                c.price,
                c.currency,
            ])
    else:
        return HttpResponseBadRequest("Unknown dataset.")

    return response


def _is_powerbi_authorized(request) -> bool:
    if request.user.is_authenticated and request.user.is_staff:
        return True
    token = request.GET.get("token") or request.headers.get("X-PowerBI-Token", "")
    return bool(settings.POWERBI_API_TOKEN and token == settings.POWERBI_API_TOKEN)


def powerbi_live_feed(request, dataset: str):
    """JSON endpoint for Power BI Desktop ('Get Data -> From Web') live refresh."""
    if not _is_powerbi_authorized(request):
        return JsonResponse({"error": "Unauthorized. Provide valid Power BI token."}, status=401)

    if dataset == "customers":
        rows = []
        for cp in CustomerProfile.objects.select_related("user").all():
            rows.append({
                "customer_id": cp.id,
                "login_id": cp.user.username,
                "full_name": cp.full_name,
                "email": cp.email,
                "preferred_airport": cp.preferred_airport,
                "preferred_currency": cp.preferred_currency,
                "total_searches": FlightSearch.objects.filter(user=cp.user).count(),
                "total_bookings": BookingClick.objects.filter(user=cp.user).count(),
                "joined_at": cp.created_at.isoformat(),
            })
        return JsonResponse(rows, safe=False)

    if dataset == "searches":
        rows = []
        for s in FlightSearch.objects.select_related("user", "user__customer_profile").all():
            profile = getattr(s.user, "customer_profile", None) if s.user else None
            rows.append({
                "search_id": s.id,
                "searched_at": s.created_at.isoformat(),
                "customer_login_id": s.user.username if s.user else "Guest",
                "customer_name": profile.full_name if profile else (s.user.username if s.user else "Guest"),
                "customer_email": profile.email if profile else (s.user.email if s.user else ""),
                "trip_type": s.trip_type,
                "origin_code": s.origin_code,
                "origin_name": s.origin_name,
                "destination_code": s.destination_code,
                "destination_name": s.destination_name,
                "departure_date": s.departure_date.isoformat() if s.departure_date else "",
                "return_date": s.return_date.isoformat() if s.return_date else "",
                "adults": s.adults,
                "children": s.children,
                "infants": s.infants,
                "travel_class": s.travel_class,
                "results_count": s.results_count,
                "cheapest_price": float(s.cheapest_price) if s.cheapest_price is not None else None,
                "currency": s.currency,
            })
        return JsonResponse(rows, safe=False)

    if dataset == "bookings":
        rows = []
        for c in BookingClick.objects.select_related("user", "user__customer_profile").all():
            profile = getattr(c.user, "customer_profile", None) if c.user else None
            rows.append({
                "click_id": c.id,
                "clicked_at": c.clicked_at.isoformat(),
                "customer_login_id": c.user.username if c.user else "Guest",
                "customer_name": profile.full_name if profile else (c.user.username if c.user else "Guest"),
                "customer_email": profile.email if profile else (c.user.email if c.user else ""),
                "airline_name": c.airline_name,
                "flight_number": c.flight_number,
                "origin_code": c.origin_code,
                "destination_code": c.destination_code,
                "provider_name": c.provider_name,
                "source_api": c.source_api,
                "price": float(c.price) if c.price is not None else None,
                "currency": c.currency,
            })
        return JsonResponse(rows, safe=False)

    if dataset == "tracking":
        rows = []
        for t in FlightTrackingLog.objects.select_related("user", "user__customer_profile").all():
            profile = getattr(t.user, "customer_profile", None) if t.user else None
            rows.append({
                "tracking_id": t.id,
                "tracked_at": t.created_at.isoformat(),
                "customer_login_id": t.user.username if t.user else "Guest",
                "customer_name": profile.full_name if profile else (t.user.username if t.user else "Guest"),
                "lookup_type": t.lookup_type,
                "query_value": t.query_value,
                "airline_name": t.airline_name,
                "flight_number": t.flight_number,
                "origin_code": t.origin_code,
                "destination_code": t.destination_code,
                "status": t.status,
            })
        return JsonResponse(rows, safe=False)

    return JsonResponse({"error": "Unknown dataset."}, status=400)
