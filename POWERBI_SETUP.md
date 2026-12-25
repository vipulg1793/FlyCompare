# Power BI Integration Guide – FlyCompare

FlyCompare stores all customer, search, flight offer, booking click, tracking, and API monitoring data in PostgreSQL and includes pre-built analytics views in `sql/powerbi_views.sql`.

## 1. Enable PostgreSQL in FlyCompare

1. Install PostgreSQL locally and create the database:
   ```sql
   CREATE DATABASE flycompare_db;
   ```
2. Update `.env`:
   ```env
   DB_ENGINE=postgresql
   DB_NAME=flycompare_db
   DB_USER=postgres
   DB_PASSWORD=your_postgres_password
   DB_HOST=localhost
   DB_PORT=5432
   ```
3. Run Django migrations and create the Power BI views:
   ```powershell
   python manage.py makemigrations
   python manage.py migrate
   python manage.py seed_airports
   python manage.py create_powerbi_views
   ```

## 2. Connect Microsoft Power BI Desktop to PostgreSQL

1. Open **Microsoft Power BI Desktop** on Windows.
2. Click **Get Data** -> **Database** -> **PostgreSQL database**.
3. Enter:
   - **Server:** `localhost:5432`
   - **Database:** `flycompare_db`
   - **Data Connectivity mode:** `Import` (or `DirectQuery` for live refresh).
4. Enter your PostgreSQL username and password (`postgres` / your password).
5. In the Navigator, select the analytics views:
   - `vw_powerbi_customers` — Registered customers (`login_id`, `full_name`, `email`, `mobile_number`, `total_searches`, `total_bookings`, `joined_at`)
   - `vw_powerbi_customer_bookings` — Every customer flight booking redirect joined with customer details, route, airline, provider, and fare
   - `vw_powerbi_summary_kpis` — Total registered customers, total searches, itineraries shown, provider quotes, booking clicks, average & cheapest fares, API errors
   - `vw_powerbi_top_destinations` — Most searched routes & destinations
   - `vw_powerbi_popular_airlines` — Most popular airlines & average fares
   - `vw_powerbi_price_analytics` — Average, cheapest & highest fares by route, cabin class, and booking provider (`cheapest_wins`)
   - `vw_powerbi_provider_clicks` — Most frequently selected booking providers
   - `vw_powerbi_monthly_trends` — Month-wise customer search trends
   - `vw_powerbi_search_to_click_funnel` — Search-to-booking redirection analytics

> **CSV Alternative (Works with SQLite too):** Log in as Admin (`Admin2027`) and download Power BI-ready CSV exports directly from `/admin-monitor/` (`Customers CSV`, `Booking Redirects CSV`, `Most Searched Routes CSV`, `Popular Airlines CSV`, `Cheapest Providers CSV`, `Monthly Trends CSV`), then load them in Power BI Desktop via **Get Data -> Text/CSV**.

## 3. Recommended Dashboard Visuals

- **KPI Cards:** `total_registered_customers`, `total_flight_searches`, `total_booking_clicks`, `average_flight_price`, `overall_cheapest_price` from `vw_powerbi_summary_kpis`.
- **Bar Chart (Top Destinations):** `destination_code` vs `search_count` from `vw_powerbi_top_destinations`.
- **Column Chart (Popular Airlines):** `airline_name` vs `offer_count` & `average_price` from `vw_powerbi_popular_airlines`.
- **Donut / Pie Chart (Booking Providers):** `provider_name` vs `total_clicks` from `vw_powerbi_provider_clicks`.
- **Line Chart (Monthly Search Trends):** `month_label` vs `total_searches` from `vw_powerbi_monthly_trends`.
- **Table (Cheapest Options by Route):** `origin_code`, `destination_code`, `provider_name`, `cheapest_price`, `average_price` from `vw_powerbi_price_analytics`.
