"""
database.py
------------
Storage layer for temperature readings.

Two backends implement the same small interface:

  - SupabaseBackend : used automatically when SUPABASE_URL / SUPABASE_KEY
                       are set (see config.py). Talks to a Postgres table
                       via the `supabase-py` client.
  - SQLiteBackend    : zero-config local fallback so the app runs out of
                       the box for development/demo without any cloud
                       account. Same schema/shape as the Supabase table.

Both expose:
    insert_reading(temperature_c, observed_at, fetched_at, windspeed_kmh, weathercode) -> dict
    get_readings(start=None, end=None) -> list[dict]   # chronological
    get_latest(limit=50) -> list[dict]                  # most recent first

--------------------------------------------------------------------------
Supabase table schema (run this once in the Supabase SQL editor):

    create table weather_readings (
        id bigint generated always as identity primary key,
        city text not null default 'Kochi',
        temperature_c double precision not null,
        windspeed_kmh double precision,
        weathercode integer,
        observed_at timestamptz not null,
        fetched_at timestamptz not null default now()
    );
    create index on weather_readings (fetched_at);
--------------------------------------------------------------------------
"""

from __future__ import annotations

import logging
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Iterable, Optional

import config

logger = logging.getLogger("database")


# ---------------------------------------------------------------------------
# SQLite backend (default / fallback)
# ---------------------------------------------------------------------------
class SQLiteBackend:
    def __init__(self, path: str):
        self.path = path
        self._init_schema()

    @contextmanager
    def _conn(self):
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init_schema(self):
        with self._conn() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS weather_readings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    city TEXT NOT NULL DEFAULT 'Kochi',
                    temperature_c REAL NOT NULL,
                    windspeed_kmh REAL,
                    weathercode INTEGER,
                    observed_at TEXT NOT NULL,
                    fetched_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_fetched_at ON weather_readings (fetched_at)"
            )

    def insert_reading(self, temperature_c, observed_at, fetched_at,
                        windspeed_kmh=None, weathercode=None, city=None) -> dict:
        city = city or config.CITY_NAME
        with self._conn() as conn:
            cur = conn.execute(
                """
                INSERT INTO weather_readings
                    (city, temperature_c, windspeed_kmh, weathercode, observed_at, fetched_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (city, temperature_c, windspeed_kmh, weathercode, observed_at, fetched_at),
            )
            row_id = cur.lastrowid
        return {
            "id": row_id, "city": city, "temperature_c": temperature_c,
            "windspeed_kmh": windspeed_kmh, "weathercode": weathercode,
            "observed_at": observed_at, "fetched_at": fetched_at,
        }

    def get_readings(self, start: Optional[str] = None, end: Optional[str] = None) -> list[dict]:
        query = "SELECT * FROM weather_readings WHERE 1=1"
        params: list = []
        if start:
            query += " AND fetched_at >= ?"
            params.append(start)
        if end:
            query += " AND fetched_at <= ?"
            params.append(end)
        query += " ORDER BY fetched_at ASC"
        with self._conn() as conn:
            rows = conn.execute(query, params).fetchall()
        return [dict(r) for r in rows]

    def get_latest(self, limit: int = 50) -> list[dict]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM weather_readings ORDER BY fetched_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# Supabase backend
# ---------------------------------------------------------------------------
class SupabaseBackend:
    def __init__(self, url: str, key: str, table: str):
        # Imported lazily so `supabase-py` is only a hard dependency when
        # Supabase is actually configured.
        from supabase import create_client

        self.client = create_client(url, key)
        self.table = table

    def insert_reading(self, temperature_c, observed_at, fetched_at,
                        windspeed_kmh=None, weathercode=None, city=None) -> dict:
        city = city or config.CITY_NAME
        payload = {
            "city": city,
            "temperature_c": temperature_c,
            "windspeed_kmh": windspeed_kmh,
            "weathercode": weathercode,
            "observed_at": observed_at,
            "fetched_at": fetched_at,
        }
        result = self.client.table(self.table).insert(payload).execute()
        return result.data[0] if result.data else payload

    def get_readings(self, start: Optional[str] = None, end: Optional[str] = None) -> list[dict]:
        query = self.client.table(self.table).select("*")
        if start:
            query = query.gte("fetched_at", start)
        if end:
            query = query.lte("fetched_at", end)
        result = query.order("fetched_at", desc=False).execute()
        return result.data or []

    def get_latest(self, limit: int = 50) -> list[dict]:
        result = (
            self.client.table(self.table)
            .select("*")
            .order("fetched_at", desc=True)
            .limit(limit)
            .execute()
        )
        return result.data or []


# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------
_backend = None


def get_backend():
    """Returns a singleton backend instance, choosing Supabase when
    configured and falling back to SQLite otherwise (including if the
    Supabase client fails to initialize, e.g. bad credentials)."""
    global _backend
    if _backend is not None:
        return _backend

    if config.USE_SUPABASE:
        try:
            _backend = SupabaseBackend(config.SUPABASE_URL, config.SUPABASE_KEY, config.SUPABASE_TABLE)
            logger.info("Using Supabase backend (table=%s)", config.SUPABASE_TABLE)
            return _backend
        except Exception:
            logger.exception("Failed to initialize Supabase backend; falling back to SQLite")

    _backend = SQLiteBackend(config.SQLITE_PATH)
    logger.info("Using SQLite backend (path=%s)", config.SQLITE_PATH)
    return _backend


def record_reading(reading: dict) -> dict:
    """Convenience wrapper matching the shape returned by weather_fetcher.fetch_current_temperature()."""
    backend = get_backend()
    return backend.insert_reading(
        temperature_c=reading["temperature_c"],
        observed_at=reading["observed_at"],
        fetched_at=reading["fetched_at"],
        windspeed_kmh=reading.get("windspeed_kmh"),
        weathercode=reading.get("weathercode"),
    )


def readings_for_day(day: Optional[datetime] = None) -> list[dict]:
    """Returns all readings whose fetched_at falls on the given UTC calendar day (default: today)."""
    day = day or datetime.now(timezone.utc)
    start = day.strftime("%Y-%m-%dT00:00:00")
    end = day.strftime("%Y-%m-%dT23:59:59")
    return get_backend().get_readings(start=start, end=end)
