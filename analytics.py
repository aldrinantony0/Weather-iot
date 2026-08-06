"""
analytics.py
-------------
Statistical and time-series analysis over stored temperature readings,
plus a human-readable daily summary report.

All functions take a list[dict] of readings (the shape produced by
database.py: temperature_c, observed_at, fetched_at, ...) so they work
the same whether the data came from Supabase or SQLite.
"""

from __future__ import annotations

import statistics
from datetime import datetime
from typing import Optional

import pandas as pd


def _to_dataframe(readings: list[dict]) -> pd.DataFrame:
    if not readings:
        return pd.DataFrame(columns=["temperature_c", "fetched_at", "observed_at"])
    df = pd.DataFrame(readings)
    df["fetched_at"] = pd.to_datetime(df["fetched_at"])
    df = df.sort_values("fetched_at").reset_index(drop=True)
    return df


# ---------------------------------------------------------------------------
# 1. Descriptive statistics
# ---------------------------------------------------------------------------
def compute_statistics(readings: list[dict]) -> dict:
    """Mean, median, mode, max, min, range, variance, standard deviation."""
    temps = [r["temperature_c"] for r in readings]
    if not temps:
        return {"count": 0}

    stats = {
        "count": len(temps),
        "mean": round(statistics.fmean(temps), 3),
        "median": round(statistics.median(temps), 3),
        "max": round(max(temps), 3),
        "min": round(min(temps), 3),
        "range": round(max(temps) - min(temps), 3),
    }

    # Mode: only meaningful if a value actually repeats; statistics.mode
    # picks the first-encountered value even with no repeats, which is
    # misleading, so we compute it manually.
    try:
        mode_val, mode_count = statistics.multimode(temps), None
        counts = {t: temps.count(t) for t in set(temps)}
        top_count = max(counts.values())
        if top_count > 1:
            modes = sorted([t for t, c in counts.items() if c == top_count])
            stats["mode"] = modes if len(modes) > 1 else modes[0]
        else:
            stats["mode"] = None  # no value repeats
    except statistics.StatisticsError:
        stats["mode"] = None

    if len(temps) > 1:
        stats["variance"] = round(statistics.variance(temps), 4)
        stats["std_dev"] = round(statistics.stdev(temps), 4)
    else:
        stats["variance"] = 0.0
        stats["std_dev"] = 0.0

    return stats


# ---------------------------------------------------------------------------
# 2. Time series analysis
# ---------------------------------------------------------------------------
def hourly_average(readings: list[dict]) -> list[dict]:
    """Average temperature grouped by hour-of-day, chronological."""
    df = _to_dataframe(readings)
    if df.empty:
        return []
    df["hour"] = df["fetched_at"].dt.floor("h")
    grouped = df.groupby("hour")["temperature_c"].mean().round(2)
    return [{"hour": h.strftime("%Y-%m-%d %H:00"), "avg_temp_c": v} for h, v in grouped.items()]


def extremes_with_time(readings: list[dict]) -> dict:
    """Timestamp at which the max and min temperature occurred."""
    df = _to_dataframe(readings)
    if df.empty:
        return {"max": None, "min": None}
    max_row = df.loc[df["temperature_c"].idxmax()]
    min_row = df.loc[df["temperature_c"].idxmin()]
    return {
        "max": {"temperature_c": float(max_row["temperature_c"]),
                "at": max_row["fetched_at"].isoformat()},
        "min": {"temperature_c": float(min_row["temperature_c"]),
                "at": min_row["fetched_at"].isoformat()},
    }


def temperature_trend_series(readings: list[dict]) -> list[dict]:
    """Raw chronological (timestamp, temperature) pairs — the trend line itself."""
    df = _to_dataframe(readings)
    if df.empty:
        return []
    return [
        {"timestamp": row["fetched_at"].isoformat(), "temperature_c": row["temperature_c"]}
        for _, row in df.iterrows()
    ]


def plot_trend_png(readings: list[dict], out_path: str) -> Optional[str]:
    """
    Renders the day's temperature trend as a PNG using Matplotlib
    (for the downloadable report; the live dashboard itself uses Plotly).
    Returns the path written, or None if there's no data.
    """
    df = _to_dataframe(readings)
    if df.empty:
        return None

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(10, 4.5))
    ax.plot(df["fetched_at"], df["temperature_c"], marker="o", markersize=3, linewidth=1.5, color="#e0703c")
    ax.set_title("Kochi Temperature Trend")
    ax.set_xlabel("Time")
    ax.set_ylabel("Temperature (°C)")
    ax.grid(True, alpha=0.3)
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(out_path, dpi=120)
    plt.close(fig)
    return out_path


# ---------------------------------------------------------------------------
# 3. Daily summary report
# ---------------------------------------------------------------------------
def generate_daily_summary(readings: list[dict], city: str = "Kochi") -> dict:
    stats = compute_statistics(readings)
    ext = extremes_with_time(readings)

    if stats["count"] == 0:
        return {
            "city": city,
            "date": datetime.now().strftime("%Y-%m-%d"),
            "total_readings": 0,
            "observations": ["No readings collected yet for this period."],
        }

    observations = []
    spread = stats["range"]
    if spread < 2:
        observations.append("Temperature was very stable through the period (range under 2°C).")
    elif spread < 5:
        observations.append("Temperature showed moderate variation through the period.")
    else:
        observations.append("Temperature fluctuated significantly through the period (range over 5°C).")

    if stats["std_dev"] < 0.5:
        observations.append("Low variability — readings stayed tightly clustered around the mean.")
    elif stats["std_dev"] > 2:
        observations.append("High variability — readings were widely spread around the mean.")

    if ext["max"] and ext["min"]:
        observations.append(
            f"Peak of {ext['max']['temperature_c']}°C recorded at {ext['max']['at']}; "
            f"low of {ext['min']['temperature_c']}°C recorded at {ext['min']['at']}."
        )

    return {
        "city": city,
        "date": datetime.now().strftime("%Y-%m-%d"),
        "total_readings": stats["count"],
        "average_temperature_c": stats["mean"],
        "median_temperature_c": stats["median"],
        "mode_temperature_c": stats.get("mode"),
        "max": ext["max"],
        "min": ext["min"],
        "range_c": stats["range"],
        "variance": stats["variance"],
        "std_dev": stats["std_dev"],
        "observations": observations,
    }
