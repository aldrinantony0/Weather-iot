"""
app.py
-------
Entry point for the real-time IoT weather monitoring & analytics app.

Runs:
  - A background scheduler that polls Open-Meteo for Kochi's current
    temperature every POLL_INTERVAL_MINUTES and writes it to the
    configured database (Supabase or local SQLite fallback).
  - A Flask web server serving a live dashboard plus a small JSON API
    the dashboard's JS polls for updates (current reading, history,
    stats, time-series breakdown, and the daily summary report).

Run with:  python app.py
Then open: http://localhost:5000
"""

from __future__ import annotations

import logging
import os
from datetime import datetime, timezone

from apscheduler.schedulers.background import BackgroundScheduler
from flask import Flask, jsonify, render_template, send_file

import analytics
import config
import database
from weather_fetcher import fetch_current_temperature

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(levelname)s: %(message)s")
logger = logging.getLogger("app")

app = Flask(__name__)

# In-memory cache of the very last successful poll, so the dashboard has
# something to show instantly without hitting the DB on every request.
_last_reading: dict | None = None
_last_error: str | None = None


def poll_and_store():
    """Scheduled job: fetch current temperature and persist it."""
    global _last_reading, _last_error
    try:
        reading = fetch_current_temperature()
        stored = database.record_reading(reading)
        _last_reading = stored
        _last_error = None
        logger.info("Stored reading: %.1f°C at %s", reading["temperature_c"], reading["observed_at"])
    except Exception as exc:  # noqa: BLE001 - we want to keep the scheduler alive no matter what
        _last_error = str(exc)
        logger.exception("Polling failed")


def start_scheduler():
    scheduler = BackgroundScheduler(timezone="UTC")
    scheduler.add_job(
        poll_and_store,
        "interval",
        minutes=config.POLL_INTERVAL_MINUTES,
        next_run_time=datetime.now(timezone.utc),  # fire immediately on startup too
        id="poll_weather",
        max_instances=1,
        coalesce=True,
    )
    scheduler.start()
    return scheduler


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------
@app.route("/")
def dashboard():
    return render_template(
        "dashboard.html",
        city=config.CITY_NAME,
        poll_interval=config.POLL_INTERVAL_MINUTES,
    )


# ---------------------------------------------------------------------------
# JSON API consumed by the dashboard's JS (polling, not websockets, to
# keep the demo dependency-light — trivially swappable for SSE/websocket
# later if truer "push" updates are wanted).
# ---------------------------------------------------------------------------
@app.route("/api/current")
def api_current():
    backend = database.get_backend()
    latest = backend.get_latest(limit=1)
    return jsonify({
        "reading": latest[0] if latest else _last_reading,
        "error": _last_error,
    })


@app.route("/api/history")
def api_history():
    backend = database.get_backend()
    rows = backend.get_latest(limit=config.DASHBOARD_HISTORY_LIMIT)
    rows = list(reversed(rows))  # chronological for the table/chart
    return jsonify({"readings": rows, "count": len(rows)})


@app.route("/api/stats")
def api_stats():
    readings = database.readings_for_day()
    return jsonify(analytics.compute_statistics(readings))


@app.route("/api/timeseries")
def api_timeseries():
    readings = database.readings_for_day()
    return jsonify({
        "trend": analytics.temperature_trend_series(readings),
        "hourly_average": analytics.hourly_average(readings),
        "extremes": analytics.extremes_with_time(readings),
    })


@app.route("/api/summary")
def api_summary():
    readings = database.readings_for_day()
    return jsonify(analytics.generate_daily_summary(readings, city=config.CITY_NAME))


@app.route("/api/trend.png")
def api_trend_png():
    readings = database.readings_for_day()
    out_path = os.path.join("/tmp", "kochi_trend.png")
    result = analytics.plot_trend_png(readings, out_path)
    if not result:
        return jsonify({"error": "no data yet"}), 404
    return send_file(result, mimetype="image/png")


@app.route("/health")
def health():
    return jsonify({
        "status": "ok",
        "backend": "supabase" if config.USE_SUPABASE else "sqlite",
        "poll_interval_minutes": config.POLL_INTERVAL_MINUTES,
    })


if __name__ == "__main__":
    start_scheduler()
    app.run(host=config.FLASK_HOST, port=config.FLASK_PORT, debug=config.FLASK_DEBUG, use_reloader=False)
