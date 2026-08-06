"""
generate_report.py
--------------------
Standalone CLI to produce the daily statistics + summary report from
whatever's currently in the database, without needing the Flask server
running. Useful for a cron job (e.g. run once at 23:55 daily) or for
manually inspecting today's data.

Usage:
    python generate_report.py                 # prints report to stdout
    python generate_report.py --save report/   # also writes JSON + PNG trend chart
"""

from __future__ import annotations

import argparse
import json
import os
from datetime import datetime

import analytics
import config
import database


def main():
    parser = argparse.ArgumentParser(description="Generate the daily Kochi weather report")
    parser.add_argument("--save", metavar="DIR", help="Directory to save report.json and trend.png into")
    args = parser.parse_args()

    readings = database.readings_for_day()
    stats = analytics.compute_statistics(readings)
    summary = analytics.generate_daily_summary(readings, city=config.CITY_NAME)
    hourly = analytics.hourly_average(readings)

    print(f"\n=== {config.CITY_NAME} Daily Weather Report — {summary['date']} ===\n")
    if stats["count"] == 0:
        print("No readings collected yet today.")
        return

    print(f"Total readings collected : {stats['count']}")
    print(f"Mean temperature         : {stats['mean']} °C")
    print(f"Median temperature       : {stats['median']} °C")
    print(f"Mode temperature         : {stats['mode']}")
    print(f"Max temperature          : {stats['max']} °C")
    print(f"Min temperature          : {stats['min']} °C")
    print(f"Range                    : {stats['range']} °C")
    print(f"Variance                 : {stats['variance']}")
    print(f"Standard deviation       : {stats['std_dev']}")
    print()
    print(f"Peak observed at  : {summary['max']['at']} ({summary['max']['temperature_c']} °C)")
    print(f"Lowest observed at: {summary['min']['at']} ({summary['min']['temperature_c']} °C)")
    print()
    print("Hourly averages:")
    for row in hourly:
        print(f"  {row['hour']}  ->  {row['avg_temp_c']} °C")
    print()
    print("Observations:")
    for obs in summary["observations"]:
        print(f"  - {obs}")

    if args.save:
        os.makedirs(args.save, exist_ok=True)
        report_path = os.path.join(args.save, "report.json")
        with open(report_path, "w") as f:
            json.dump({
                "statistics": stats,
                "summary": summary,
                "hourly_average": hourly,
                "generated_at": datetime.now().isoformat(),
            }, f, indent=2, default=str)

        png_path = os.path.join(args.save, "trend.png")
        analytics.plot_trend_png(readings, png_path)

        print(f"\nSaved: {report_path}")
        print(f"Saved: {png_path}")


if __name__ == "__main__":
    main()
