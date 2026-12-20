# FrostLink Historical Weather Dataset

- **File:** `data/delhi_weather_hourly_2016_2025.csv`
- **Source:** [Open-Meteo Historical Weather API (ERA5 Reanalysis)](https://open-meteo.com/en/docs/historical-weather-api)
- **Location:** New Delhi, India (`28.6139° N, 77.2090° E`, ERA5 grid cell `28.58° N, 77.19° E`)
- **Date Range:** `2016-01-01` to `2025-12-31` (hourly, `Asia/Kolkata` timezone)
- **Rows:** `87,672` observations, `0` missing values
- **Columns:**
  - `timestamp` — local hourly timestamp
  - `temperature_c` — 2 m air temperature (°C)
  - `humidity_pct` — 2 m relative humidity (%)
  - `wind_speed_ms` — 10 m wind speed (m/s)
  - `weather_code` — WMO weather code
  - `latitude`, `longitude` — ERA5 grid coordinates

## Reproduce Download
```powershell
python ml/fetch_data.py
```

## Disclaimer & Attribution
Weather data provided by [Open-Meteo.com](https://open-meteo.com/) (ERA5 reanalysis, CC BY 4.0).
This dataset is used to train a **decision-support prototype** — always rely on official meteorological agencies (e.g., IMD) for official cold-wave warnings.
