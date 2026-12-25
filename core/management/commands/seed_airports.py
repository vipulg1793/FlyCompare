import csv
import io
import json
import requests
from django.core.management.base import BaseCommand
from core.models import Airport
from core.services import AIRPORTS_DATA_PATH

OURAIRPORTS_CSV_URL = "https://davidmegginson.github.io/ourairports-data/airports.csv"


class Command(BaseCommand):
    help = "Seed the Airport reference table from OurAirports global CSV (with local airports.json fallback)."

    def handle(self, *args, **options):
        records = []
        try:
            resp = requests.get(OURAIRPORTS_CSV_URL, timeout=20)
            if resp.ok:
                reader = csv.DictReader(io.StringIO(resp.text))
                seen_iata = set()
                for row in reader:
                    iata = (row.get("iata_code") or "").strip().upper()
                    if len(iata) != 3 or not iata.isalpha() or iata in seen_iata:
                        continue
                    seen_iata.add(iata)
                    lat = float(row["latitude_deg"]) if row.get("latitude_deg") else None
                    lon = float(row["longitude_deg"]) if row.get("longitude_deg") else None
                    records.append(
                        Airport(
                            iata_code=iata,
                            icao_code=(row.get("ident") or "")[:4].upper(),
                            name=(row.get("name") or iata)[:200],
                            city=(row.get("municipality") or row.get("name") or iata)[:120],
                            country=(row.get("iso_country") or "")[:120],
                            latitude=lat,
                            longitude=lon,
                        )
                    )
        except Exception as exc:
            self.stderr.write(self.style.WARNING(f"OurAirports download failed ({exc}); using local airports.json."))

        if records:
            Airport.objects.all().delete()
            Airport.objects.bulk_create(records, batch_size=1000, ignore_conflicts=True)
            self.stdout.write(self.style.SUCCESS(f"Seeded {len(records)} global airports from OurAirports CSV."))
            return

        if not AIRPORTS_DATA_PATH.exists():
            self.stderr.write(self.style.ERROR("airports.json not found."))
            return

        local_records = json.loads(AIRPORTS_DATA_PATH.read_text(encoding="utf-8"))
        for item in local_records:
            Airport.objects.update_or_create(iata_code=item["iata_code"], defaults=item)
        self.stdout.write(self.style.SUCCESS(f"Seeded {len(local_records)} airports from local fallback."))
