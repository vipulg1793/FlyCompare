from django.urls import path
from . import views

app_name = "flights"

urlpatterns = [
    path("search/", views.flight_search_view, name="search"),
    path("results/", views.flight_results_view, name="results"),
    path("results/<int:search_id>/", views.flight_results_view, name="results_detail"),
    path("compare/", views.compare_index_view, name="compare_index"),
    path("compare/<int:itinerary_id>/", views.compare_price_view, name="compare_price"),
    path("compare/<int:itinerary_id>/save/", views.toggle_saved_comparison_view, name="toggle_save"),
    path("my-searches/", views.my_searches_view, name="my_searches"),
    path("book-provider/<int:offer_id>/", views.book_provider_offer_view, name="book_provider"),
    path("book/<int:offer_id>/", views.book_offer_view, name="book_offer"),
]
