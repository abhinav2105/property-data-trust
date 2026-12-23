"""Apply any new files in migrations/ to the database.

Run by hand: python scripts/migrate.py

The app never changes tables when it starts, so a redeploy can't wipe data.
Each file runs once, in name order, in one transaction with its log entry.
"""

import os
import sys
from pathlib import Path

import psycopg
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent


def migrate(url: str) -> list[str]:
    applied_now = []
    with psycopg.connect(url, prepare_threshold=None) as conn:
        # Stops two people from running migrations at the same moment.
        conn.execute("SELECT pg_advisory_xact_lock(726001)")
        conn.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations ("
            "name text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())"
        )
        done = {row[0] for row in conn.execute("SELECT name FROM schema_migrations")}
        for path in sorted((ROOT / "migrations").glob("*.sql")):
            if path.name in done:
                continue
            conn.execute(path.read_text())
            conn.execute("INSERT INTO schema_migrations (name) VALUES (%s)", (path.name,))
            applied_now.append(path.name)
    return applied_now


if __name__ == "__main__":
    load_dotenv(ROOT / ".env")
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        sys.exit("DATABASE_URL is not set. Add it to .env first.")
    names = migrate(database_url)
    print("Applied: " + ", ".join(names) if names else "Nothing to apply. Database is up to date.")
