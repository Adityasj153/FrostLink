"""Fetch real historical hourly weather observations from Open-Meteo ERA5 archive.

Target location defaults to New Delhi (28.6139, 77.2090), matching the FrostLink
prototype. No API key is required for Open-Meteo's Historical Weather API.

Usage:
    python ml/fetch_data.py
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd
import requests

ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
DEFAULT_LAT = 28.6139
DEFAULT_LON = 77.2090
DEFAULT_START = "2016-01-01"
DEFAULT_END = "2025-12-31"
DEFAULT_OUT = Path(__file__).resolve().parent.parent / "data" / "delhi_weather_hourly_2016_2025.csv"


def fetch_open_meteo_hourly(
    latitude: float = DEFAULT_LAT,
    longitude: float = DEFAULT_LON,
    start_date: str = DEFAULT_START,
    end_date: str = DEFAULT_END,
    timezone: str = "Asia/Kolkata",
) -> pd.DataFrame:
    """Download real historical hourly weather records from Open-Meteo."""
    params = {
        "latitude": latitude,
        "longitude": longitude,
        "start_date": start_date,
        "end_date": end_date,
        "hourly": "temperature_2m,relative_humidity_2m,wind_speed_10m,weather_code",
        "wind_speed_unit": "ms",
        "timezone": timezone,
    }
    resp = requests.get(ARCHIVE_URL, params=params, timeout=60)
    resp.raise_for_status()
    payload = resp.json()

    hourly = payload.get("hourly")
    if not hourly or "time" not in hourly:
        raise RuntimeError("Open-Meteo response did not contain hourly weather arrays.")

    df = pd.DataFrame(
        {
            "timestamp": pd.to_datetime(hourly["time"]),
            "temperature_c": hourly["temperature_2m"],
            "humidity_pct": hourly["relative_humidity_2m"],
            "wind_speed_ms": hourly["wind_speed_10m"],
            "weather_code": hourly["weather_code"],
        }
    )
    df["latitude"] = payload.get("latitude", latitude)
    df["longitude"] = payload.get("longitude", longitude)
    return df


def main() -> None:
    parser = argparse.ArgumentParser(description="Download real historical weather data via Open-Meteo.")
    parser.add_argument("--lat", type=float, default=DEFAULT_LAT)
    parser.add_argument("--lon", type=float, default=DEFAULT_LON)
    parser.add_argument("--start", type=str, default=DEFAULT_START)
    parser.add_argument("--end", type=str, default=DEFAULT_END)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()

    print(f"Fetching Open-Meteo ERA5 hourly data ({args.start} to {args.end}) for ({args.lat}, {args.lon})...")
    df = fetch_open_meteo_hourly(
        latitude=args.lat,
        longitude=args.lon,
        start_date=args.start,
        end_date=args.end,
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(args.out, index=False)
    print(f"Saved {len(df):,} rows to {args.out}")
    print(df.head(5).to_string(index=False))
    print("\nMissing values:")
    print(df.isna().sum().to_string())


if __name__ == "__main__":
    main()
