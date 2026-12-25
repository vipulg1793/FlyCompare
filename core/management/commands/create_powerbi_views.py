from pathlib import Path
from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import connection


class Command(BaseCommand):
    help = "Apply PostgreSQL analytics views for Microsoft Power BI from sql/powerbi_views.sql."

    def handle(self, *args, **options):
        if connection.vendor != "postgresql":
            self.stdout.write(
                self.style.WARNING(
                    f"Active database vendor is '{connection.vendor}'. "
                    "Power BI SQL views are designed for PostgreSQL (DB_ENGINE=postgresql). Skipping execution."
                )
            )
            return

        sql_path = Path(settings.BASE_DIR) / "sql" / "powerbi_views.sql"
        if not sql_path.exists():
            self.stderr.write(self.style.ERROR(f"SQL file not found: {sql_path}"))
            return

        sql_content = sql_path.read_text(encoding="utf-8")
        with connection.cursor() as cursor:
            cursor.execute(sql_content)

        self.stdout.write(
            self.style.SUCCESS("Power BI PostgreSQL views created/refreshed successfully.")
        )
