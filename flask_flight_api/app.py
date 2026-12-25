"""
Standalone Python Flask microservice for FlyCompare live flight search (Duffel & SerpApi).
Run with: python flask_flight_api/app.py (listens on http://127.0.0.1:5001)
"""

import os
from pathlib import Path
from dotenv import load_dotenv
from flask import Flask, jsonify, request
import requests

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

app = Flask(__name__)

DUFFEL_API_TOKEN = os.environ.get("DUFFEL_API_TOKEN", "").strip()
SERPAPI_API_KEY = os.environ.get("SERPAPI_API_KEY", "").strip()
TIMEOUT = int(os.environ.get("EXTERNAL_API_TIMEOUT", "15"))


@app.get("/health")
def health():
    return jsonify(
        {
            "status": "ok",
            "service": "flycompare-flask-flight-api",
            "duffel_configured": bool(DUFFEL_API_TOKEN),
            "serpapi_configured": bool(SERPAPI_API_KEY),
        }
    )


@app.post("/api/flights/search")
def search_flights():
    body = request.get_json(silent=True) or {}
    origin = str(body.get("origin") or "").strip().upper()
    destination = str(body.get("destination") or "").strip().upper()
    departure_date = str(body.get("departure_date") or "").strip()
    return_date = str(body.get("return_date") or "").strip() or None
    adults = int(body.get("adults") or 1)
    children = int(body.get("children") or 0)
    infants = int(body.get("infants") or 0)
    cabin_class = str(body.get("travel_class") or "economy").strip().lower()

    if len(origin) != 3 or len(destination) != 3 or not departure_date:
        return jsonify({"error": "Invalid origin, destination, or departure_date."}), 400

    if not DUFFEL_API_TOKEN and not SERPAPI_API_KEY:
        return jsonify({"offers": [], "message": "No live flight inventory credentials configured."}), 200

    if DUFFEL_API_TOKEN:
        slices = [{"origin": origin, "destination": destination, "departure_date": departure_date}]
        if return_date:
            slices.append({"origin": destination, "destination": origin, "departure_date": return_date})
        passengers = (
            [{"type": "adult"} for _ in range(adults)]
            + [{"type": "child"} for _ in range(children)]
            + [{"type": "infant_without_seat"} for _ in range(infants)]
        )
        try:
            resp = requests.post(
                "https://api.duffel.com/air/offer_requests",
                params={"return_offers": "true"},
                json={"data": {"slices": slices, "passengers": passengers, "cabin_class": cabin_class}},
                headers={
                    "Authorization": f"Bearer {DUFFEL_API_TOKEN}",
                    "Duffel-Version": "v2",
                    "Accept": "application/json",
                    "Content-Type": "application/json",
                },
                timeout=TIMEOUT,
            )
            if not resp.ok:
                return jsonify({"error": f"Duffel HTTP {resp.status_code}"}), 502
            return jsonify({"source": "duffel", "data": resp.json().get("data", {})}), 200
        except requests.RequestException as exc:
            return jsonify({"error": str(exc)}), 502

    return jsonify({"offers": []}), 200


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5001, debug=False)
