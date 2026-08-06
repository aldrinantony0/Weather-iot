"""
Central configuration for the IoT Weather Monitoring & Analytics app.

All values can be overridden with environment variables (e.g. via a .env
file — see .env.example). Nothing here is secret; real credentials belong
only in your local .env / hosting provider's env settings, never in code.
"""

import os

# ---------------------------------------------------------------------------
# Location: Kochi, Kerala, India
# ---------------------------------------------------------------------------
CITY_NAME = "Kochi"
LATITUDE = float(os.getenv("WEATHER_LAT", "9.9312"))
LONGITUDE = float(os.getenv("WEATHER_LON", "76.2673"))
TIMEZONE = os.getenv("WEATHER_TZ", "Asia/Kolkata")

# Open-Meteo forecast endpoint (no API key required)
OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"

# ---------------------------------------------------------------------------
# Polling
# ---------------------------------------------------------------------------
POLL_INTERVAL_MINUTES = int(os.getenv("POLL_INTERVAL_MINUTES", "5"))

# ---------------------------------------------------------------------------
# Database backend
#
# The app will use Supabase (Postgres) when SUPABASE_URL and
# SUPABASE_KEY are both set. Otherwise it transparently falls back to a
# local SQLite file so the whole thing runs out-of-the-box with zero
# cloud setup for development/demo purposes.
# ---------------------------------------------------------------------------
SUPABASE_URL = os.getenv("SUPABASE_URL", "")
SUPABASE_KEY = os.getenv("SUPABASE_KEY", "")
USE_SUPABASE = bool(SUPABASE_URL and SUPABASE_KEY)

SUPABASE_TABLE = os.getenv("SUPABASE_TABLE", "weather_readings")

SQLITE_PATH = os.getenv("SQLITE_PATH", os.path.join(os.path.dirname(__file__), "weather_data.db"))

# ---------------------------------------------------------------------------
# Flask
# ---------------------------------------------------------------------------
FLASK_HOST = os.getenv("FLASK_HOST", "0.0.0.0")
FLASK_PORT = int(os.getenv("FLASK_PORT", "5000"))
FLASK_DEBUG = os.getenv("FLASK_DEBUG", "false").lower() == "true"

# How many recent readings the dashboard's "history" table shows
DASHBOARD_HISTORY_LIMIT = int(os.getenv("DASHBOARD_HISTORY_LIMIT", "50"))
