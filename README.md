# Kochi Live Weather Station

A real-time IoT-style weather monitoring & analytics app for **Kochi**, built with
Flask, Requests, Pandas, Matplotlib, Plotly (client-side), and a pluggable
cloud database (Supabase, with an automatic local SQLite fallback).

It polls the [Open-Meteo](https://open-meteo.com) forecast API on a
schedule, stores each reading, and serves a live-updating dashboard plus a
small analytics API and a CLI report generator.

## Features

- **Background poller** — fetches Kochi's current temperature every
  `POLL_INTERVAL_MINUTES` (default 5) via APScheduler and writes it to the DB.
- **Cloud storage** — uses **Supabase** (Postgres) when `SUPABASE_URL` /
  `SUPABASE_KEY` are set; otherwise transparently falls back to a local
  **SQLite** file (`weather_data.db`) so the app runs with zero cloud setup.
- **Live dashboard** (`/`) — current temperature, a live Plotly time-series
  chart with max/min markers, a scrolling reading-history table, a
  statistics panel, and a daily summary report. The page polls the server
  every 30s; the server itself fetches new data every `POLL_INTERVAL_MINUTES`.
- **Statistics** — mean, median, mode, max, min, range, variance, standard
  deviation (`analytics.compute_statistics`).
- **Time-series analysis** — hourly averages, timestamps of the day's max/min,
  and the raw trend series (`analytics.hourly_average`,
  `analytics.extremes_with_time`).
- **Daily summary report** — total readings, average temperature, high/low
  with timestamps, and generated observations — available both as JSON
  (`/api/summary`) and via a standalone CLI (`generate_report.py`).

## Project layout

```
weather_app/
├── app.py                 # Flask app + scheduler + JSON API
├── config.py               # All settings (env-var overridable)
├── weather_fetcher.py       # Open-Meteo API client
├── database.py              # Supabase / SQLite storage abstraction
├── analytics.py              # Statistics + time-series + report logic
├── generate_report.py         # CLI: prints/saves the daily report
├── templates/dashboard.html    # Live dashboard UI
├── requirements.txt
└── .env.example
```

## Quick start (local, SQLite — no cloud account needed)

```bash
python -m venv venv && source venv/bin/activate     # optional but recommended
pip install -r requirements.txt
python app.py
```

Open **http://localhost:5000**. The scheduler fires an immediate fetch on
startup, then every 5 minutes after that — the dashboard will show its
first reading within a few seconds.

Generate a one-off report from the CLI at any time:

```bash
python generate_report.py                 # print to terminal
python generate_report.py --save report/   # also writes report.json + trend.png
```

## Switching to Supabase (cloud database)

1. Create a free project at [supabase.com](https://supabase.com).
2. In the SQL editor, run:

   ```sql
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
   ```

3. Copy `.env.example` to `.env` and fill in your project's URL and API key:

   ```
   SUPABASE_URL=https://YOUR-PROJECT.supabase.co
   SUPABASE_KEY=YOUR-SERVICE-OR-ANON-KEY
   ```

4. Run `python app.py` as before — `database.py` detects the credentials
   and automatically switches backends. No other code changes needed.

> `python-dotenv` isn't auto-loaded by `config.py` — either `export` the
> variables in your shell, use a process manager that loads `.env` (e.g.
> `honcho`, Docker Compose's `env_file`), or add `from dotenv import
> load_dotenv; load_dotenv()` at the top of `app.py` if you want `.env`
> picked up automatically in local dev.

## Configuration

All settings in `config.py` can be overridden with environment variables
— see `.env.example` for the full list (location, polling interval,
Supabase credentials/table name, Flask host/port, dashboard history size).

## API endpoints

| Endpoint            | Returns                                              |
|----------------------|-------------------------------------------------------|
| `GET /`               | The live dashboard (HTML)                             |
| `GET /api/current`     | Most recent stored reading                             |
| `GET /api/history`      | Last N readings (chronological)                        |
| `GET /api/stats`         | Mean/median/mode/max/min/range/variance/std-dev for today |
| `GET /api/timeseries`     | Raw trend series, hourly averages, max/min timestamps    |
| `GET /api/summary`         | Full daily summary report (JSON)                        |
| `GET /api/trend.png`         | Matplotlib PNG of today's trend                         |
| `GET /health`                 | Backend in use + poll interval                           |

## Notes on the Open-Meteo API

No API key is required. The app calls:

```
GET https://api.open-meteo.com/v1/forecast
    ?latitude=9.9312&longitude=76.2673&current_weather=true&timezone=Asia/Kolkata
```

Coordinates default to Kochi, Kerala, India and are configurable via
`WEATHER_LAT` / `WEATHER_LON` in `.env` if you want to point the station
at a different city.

## Deploying

The app is a standard Flask app — deploy it anywhere that runs Python
(Render, Railway, Fly.io, a VM, etc.) behind a WSGI server like `gunicorn`:

```bash
gunicorn -w 1 -b 0.0.0.0:5000 app:app
```

Use **one worker** (`-w 1`) unless you move the APScheduler job to an
external cron/worker process — multiple web workers would otherwise each
run their own poller and duplicate readings.
