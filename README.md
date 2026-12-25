# FlyCompare – Flight Metasearch & Live Tracking Platform

FlyCompare is a dark-themed, Skyscanner-inspired Django flight metasearch platform implementing a two-step workflow:

1. **Search Route (`Step 1`):** Search one-way or round-trip routes with airport autocomplete, past-date protection, passenger counts, and cabin classes. Authorised flight data sources (**SerpApi Google Flights**, **Amadeus Self-Service**, and **Aviationstack**) return deduplicated flight cards showing airline logo, flight number, airports, timings, duration, stops, travel date, indicative fare, and a **Select Flight / Compare Prices** button.
2. **Separate Price Comparison Page (`Step 2`):** Selecting a flight opens a dedicated comparison page for that exact itinerary across genuine booking websites (**MakeMyTrip**, **Goibibo**, **Cleartrip**, **Paytm**, **IndiGo**, **Air India**, **ixigo**, **EaseMyTrip**, **Yatra**), sorted ascending from lowest to highest price with the cheapest website highlighted with a **Lowest Price** badge. Websites without a verifiable live fare show **Price unavailable** instead of dummy prices. Clicking **Book Now** logs the click and redirects to the selected website in a new tab.
3. **Live Flight Tracking:** Track live aircraft telemetry via **OpenSky** & **Aviationstack** on an interactive **Leaflet** map (CARTO Voyager + Esri fallback), or jump straight to **Flightradar24**.
4. **PostgreSQL & Power BI Analytics:** Includes PostgreSQL views (`sql/powerbi_views.sql`) and staff CSV exports at `/admin-monitor/`.

---

## Windows Installation & Startup

1. Double-click **`install_windows.bat`** (creates `.venv`, installs `requirements.txt`, creates `.env`, runs migrations, and seeds 61 airports).
2. Edit `.env` to add your authorised API keys and PostgreSQL settings.
3. Double-click **`start_flycompare.bat`** to start the server and open `http://127.0.0.1:8000/`.

---

## Authorised API Configuration (`.env`)

- **`SERPAPI_API_KEY`** ([SerpApi Google Flights](https://serpapi.com/google-flights-api)): Powers both Step 1 route flight lists and Step 2 per-flight booking-website price comparison (`booking_token`).
- **`AMADEUS_CLIENT_ID` & `AMADEUS_CLIENT_SECRET`** ([Amadeus for Developers](https://developers.amadeus.com)): Powers authorised Step 1 flight offers (`GET /v2/shopping/flight-offers`).
- **`AVIATIONSTACK_API_KEY`** ([Aviationstack](https://aviationstack.com)): Powers Step 1 route flight schedules and enriches Step 3 live flight tracking.
- **`OPENSKY_USERNAME` / `OPENSKY_PASSWORD`** (optional): Live ADS-B aircraft position telemetry.
- **`PNR_API_BASE_URL` & `PNR_API_KEY`** (optional): Authorised airline/GDS PNR lookup.

---

## Running Tests

```powershell
.\.venv\Scripts\python.exe manage.py makemigrations
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py test
```
