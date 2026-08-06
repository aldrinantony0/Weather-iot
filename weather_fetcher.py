"""
weather_fetcher.py
-------------------
Thin wrapper around the Open-Meteo "current weather" API for a fixed
location (Kochi by default, configurable in config.py).

Open-Meteo requires no API key, which keeps this demo runnable without
any signup. https://open-meteo.com/en/docs
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Optional, TypedDict

import requests

import config

logger = logging.getLogger("weather_fetcher")


class Reading(TypedDict):
    temperature_c: float
    windspeed_kmh: Optional[float]
    weathercode: Optional[int]
    observed_at: str  # ISO 8601, from the API itself (station time)
    fetched_at: str   # ISO 8601, UTC, when *we* pulled it


def fetch_current_temperature(timeout: int = 10) -> Reading:
    """
    Calls the Open-Meteo forecast endpoint with current_weather=true and
    returns a normalized Reading. Raises requests.RequestException on
    network failure and ValueError if the payload is malformed, so
    callers can decide how to handle/retry failures.
    """
    params = {
        "latitude": config.LATITUDE,
        "longitude": config.LONGITUDE,
        "current_weather": "true",
        "timezone": config.TIMEZONE,
    }

    response = requests.get(config.OPEN_METEO_URL, params=params, timeout=timeout)
    response.raise_for_status()
    payload = response.json()

    current = payload.get("current_weather")
    if not current or "temperature" not in current:
        raise ValueError(f"Unexpected Open-Meteo response shape: {payload}")

    reading: Reading = {
        "temperature_c": float(current["temperature"]),
        "windspeed_kmh": current.get("windspeed"),
        "weathercode": current.get("weathercode"),
        "observed_at": current.get("time"),
        "fetched_at": datetime.now(timezone.utc).isoformat(),
    }
    return reading


if __name__ == "__main__":
    # Quick manual smoke test: python weather_fetcher.py
    logging.basicConfig(level=logging.INFO)
    r = fetch_current_temperature()
    print(f"{config.CITY_NAME}: {r['temperature_c']}°C at {r['observed_at']} "
          f"(wind {r['windspeed_kmh']} km/h)")
