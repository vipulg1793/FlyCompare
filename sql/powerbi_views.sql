-- FlyCompare PostgreSQL Analytics Views for Microsoft Power BI
-- Run via: python manage.py create_powerbi_views (when DB_ENGINE=postgresql)

CREATE OR REPLACE VIEW vw_powerbi_summary_kpis AS
SELECT
    (SELECT COUNT(*) FROM accounts_customerprofile) AS total_registered_customers,
    (SELECT COUNT(*) FROM flights_flightsearch) AS total_flight_searches,
    (SELECT COUNT(*) FROM flights_flightitinerary) AS total_itineraries_shown,
    (SELECT COUNT(*) FROM flights_providerbookingoffer WHERE total_price IS NOT NULL) AS total_provider_quotes,
    (SELECT COUNT(*) FROM flights_bookingclick) AS total_booking_clicks,
    (SELECT COUNT(*) FROM tracking_flighttrackinglog) AS total_tracking_lookups,
    (SELECT ROUND(AVG(total_price)::numeric, 2) FROM flights_providerbookingoffer WHERE total_price IS NOT NULL) AS average_compared_fare,
    (SELECT MIN(total_price) FROM flights_providerbookingoffer WHERE total_price IS NOT NULL) AS overall_cheapest_fare,
    (SELECT COUNT(*) FROM core_apiusagelog WHERE is_success = FALSE) AS total_api_errors;

CREATE OR REPLACE VIEW vw_powerbi_top_destinations AS
SELECT
    origin_code,
    destination_code,
    COALESCE(NULLIF(MAX(destination_name), ''), destination_code) AS destination_name,
    COUNT(*) AS search_count,
    ROUND(AVG(cheapest_price)::numeric, 2) AS avg_cheapest_price
FROM flights_flightsearch
GROUP BY origin_code, destination_code
ORDER BY search_count DESC;

CREATE OR REPLACE VIEW vw_powerbi_popular_airlines AS
SELECT
    airline_name,
    COUNT(*) AS itinerary_count,
    ROUND(AVG(indicative_price)::numeric, 2) AS average_price,
    MIN(indicative_price) AS minimum_price
FROM flights_flightitinerary
GROUP BY airline_name
ORDER BY itinerary_count DESC;

CREATE OR REPLACE VIEW vw_powerbi_price_analytics AS
SELECT
    fs.origin_code,
    fs.destination_code,
    fs.travel_class,
    pbo.provider_name,
    pbo.source_api,
    COUNT(pbo.id) AS total_quotes,
    SUM(CASE WHEN pbo.is_cheapest THEN 1 ELSE 0 END) AS cheapest_wins,
    ROUND(AVG(pbo.total_price)::numeric, 2) AS average_price,
    MIN(pbo.total_price) AS cheapest_price,
    MAX(pbo.total_price) AS highest_price
FROM flights_providerbookingoffer pbo
JOIN flights_flightitinerary fi ON fi.id = pbo.itinerary_id
JOIN flights_flightsearch fs ON fs.id = fi.search_id
WHERE pbo.total_price IS NOT NULL
GROUP BY fs.origin_code, fs.destination_code, fs.travel_class, pbo.provider_name, pbo.source_api;

CREATE OR REPLACE VIEW vw_powerbi_provider_clicks AS
SELECT
    provider_name,
    source_api,
    COUNT(*) AS total_clicks,
    ROUND(AVG(price)::numeric, 2) AS avg_clicked_price,
    MIN(price) AS min_clicked_price
FROM flights_bookingclick
GROUP BY provider_name, source_api
ORDER BY total_clicks DESC;

CREATE OR REPLACE VIEW vw_powerbi_monthly_trends AS
SELECT
    DATE_TRUNC('month', created_at)::date AS search_month,
    TO_CHAR(created_at, 'YYYY-MM') AS month_label,
    COUNT(*) AS total_searches,
    SUM(adults + children + infants) AS total_passengers_searched,
    ROUND(AVG(cheapest_price)::numeric, 2) AS avg_cheapest_price
FROM flights_flightsearch
GROUP BY DATE_TRUNC('month', created_at)::date, TO_CHAR(created_at, 'YYYY-MM')
ORDER BY search_month;

CREATE OR REPLACE VIEW vw_powerbi_search_to_click_funnel AS
SELECT
    fs.id AS search_id,
    fs.created_at::date AS search_date,
    fs.origin_code,
    fs.destination_code,
    fs.trip_type,
    fs.travel_class,
    fs.results_count,
    fs.cheapest_price,
    COUNT(bc.id) AS booking_clicks_count
FROM flights_flightsearch fs
LEFT JOIN flights_bookingclick bc ON bc.search_id = fs.id
GROUP BY fs.id, fs.created_at::date, fs.origin_code, fs.destination_code, fs.trip_type, fs.travel_class, fs.results_count, fs.cheapest_price;

CREATE OR REPLACE VIEW vw_powerbi_customers AS
SELECT
    cp.id AS customer_id,
    u.username AS login_id,
    cp.full_name,
    cp.email,
    cp.mobile_number,
    cp.preferred_airport,
    cp.preferred_currency,
    cp.created_at AS joined_at,
    COUNT(DISTINCT fs.id) AS total_searches,
    COUNT(DISTINCT bc.id) AS total_bookings
FROM accounts_customerprofile cp
JOIN auth_user u ON u.id = cp.user_id
LEFT JOIN flights_flightsearch fs ON fs.user_id = u.id
LEFT JOIN flights_bookingclick bc ON bc.user_id = u.id
GROUP BY cp.id, u.username, cp.full_name, cp.email, cp.mobile_number, cp.preferred_airport, cp.preferred_currency, cp.created_at;

CREATE OR REPLACE VIEW vw_powerbi_customer_bookings AS
SELECT
    bc.id AS booking_click_id,
    bc.clicked_at,
    u.username AS customer_login_id,
    COALESCE(cp.full_name, u.username) AS customer_name,
    COALESCE(cp.email, u.email) AS customer_email,
    COALESCE(cp.mobile_number, '') AS customer_mobile,
    bc.origin_code,
    bc.destination_code,
    bc.airline_name,
    bc.flight_number,
    bc.provider_name,
    bc.source_api,
    bc.price,
    bc.currency,
    fs.trip_type,
    fs.travel_class,
    fs.departure_date
FROM flights_bookingclick bc
LEFT JOIN auth_user u ON u.id = bc.user_id
LEFT JOIN accounts_customerprofile cp ON cp.user_id = u.id
LEFT JOIN flights_flightsearch fs ON fs.id = bc.search_id;
