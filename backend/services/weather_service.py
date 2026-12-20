"""Weather observation retrieval (OpenWeather API + caching) and cold-wave risk service."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import requests
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.config.logging_config import get_logger
from backend.config.settings import Settings, get_settings
from backend.database.connection import session_scope
from backend.database.models import WeatherObservationCache
from backend.intelligence.ml_predictor import ColdWaveMLPredictor
from backend.utils.geo_utils import location_cache_key, validate_coordinates
from backend.utils.helpers import ensure_utc, utc_now

logger = get_logger("services.weather_service")

_DEFAULT_PREDICTOR = ColdWaveMLPredictor()


def _get_cached_observation(
    loc_key: str,
    ttl_seconds: int,
    session: Session | None = None,
) -> dict[str, Any] | None:
    if ttl_seconds <= 0:
        return None
    cutoff = utc_now() - timedelta(seconds=ttl_seconds)
    with session_scope(session) as db:
        row = db.scalar(
            select(WeatherObservationCache)
            .where(WeatherObservationCache.location_key == loc_key)
            .order_by(WeatherObservationCache.fetched_at.desc())
        )
        if row is None or ensure_utc(row.fetched_at) < cutoff:
            return None
        return {
            "location_name": row.location_name,
            "latitude": row.latitude,
            "longitude": row.longitude,
            "temperature_c": row.temperature_c,
            "wind_speed_ms": row.wind_speed_ms,
            "humidity_pct": row.humidity_pct,
            "weather_condition": row.weather_condition,
            "observed_at": ensure_utc(row.observed_at).isoformat(),
            "data_source": "CACHED",
        }


def _store_observation(obs: dict[str, Any], loc_key: str, session: Session | None = None) -> None:
    with session_scope(session) as db:
        observed_dt = datetime.fromisoformat(obs["observed_at"])
        record = WeatherObservationCache(
            location_key=loc_key,
            location_name=obs["location_name"],
            latitude=obs["latitude"],
            longitude=obs["longitude"],
            temperature_c=obs["temperature_c"],
            wind_speed_ms=obs["wind_speed_ms"],
            humidity_pct=obs["humidity_pct"],
            weather_condition=obs["weather_condition"],
            data_source=obs["data_source"],
            observed_at=observed_dt,
            fetched_at=utc_now(),
        )
        db.add(record)
        db.flush()


def fetch_weather_observation(
    latitude: float,
    longitude: float,
    settings: Settings | None = None,
    session: Session | None = None,
) -> dict[str, Any]:
    """Fetch weather from OpenWeather API with DB caching.

    Returns a dictionary explicitly tagged with ``data_source``:
    - ``OBSERVED``: live response from OpenWeather API.
    - ``CACHED``: recent cached response stored in database.
    Raises RuntimeError if OpenWeather is unconfigured/unreachable and no cache exists.
    """
    lat, lon = validate_coordinates(latitude, longitude)
    cfg = settings or get_settings()
    loc_key = location_cache_key(lat, lon)

    cached = _get_cached_observation(loc_key, cfg.weather_cache_ttl_seconds, session=session)
    if cached is not None:
        return cached

    if not cfg.openweather_api_key:
        raise RuntimeError(
            "OPENWEATHER_API_KEY is not configured and no fresh cached weather observation exists."
        )

    try:
        resp = requests.get(
            cfg.openweather_base_url,
            params={
                "lat": lat,
                "lon": lon,
                "appid": cfg.openweather_api_key,
                "units": "metric",
            },
            timeout=10,
        )
        resp.raise_for_status()
        payload = resp.json()
    except requests.RequestException as exc:
        # Log exception type and HTTP status only — never log full URL (may contain appid).
        status_code = getattr(getattr(exc, "response", None), "status_code", None)
        logger.error(
            "OpenWeather API request failed",
            extra={
                "event": "weather.api_error",
                "error_type": type(exc).__name__,
                "status_code": status_code,
            },
        )
        raise RuntimeError(
            f"Failed to retrieve weather data from OpenWeather API ({type(exc).__name__})."
        ) from exc
    except ValueError as exc:
        logger.error(
            "OpenWeather API returned malformed JSON",
            extra={"event": "weather.malformed_json"},
        )
        raise RuntimeError("OpenWeather API returned malformed JSON response.") from exc

    if not isinstance(payload, dict):
        raise RuntimeError("OpenWeather API returned an unexpected response structure.")

    main = payload.get("main")
    if not isinstance(main, dict) or "temp" not in main:
        raise RuntimeError("OpenWeather API response is missing required field 'main.temp'.")

    wind = payload.get("wind") if isinstance(payload.get("wind"), dict) else {}
    weather_raw = payload.get("weather")
    weather_list = weather_raw if isinstance(weather_raw, list) and weather_raw and isinstance(weather_raw[0], dict) else [{}]
    obs_ts = payload.get("dt")
    try:
        observed_at = (
            datetime.fromtimestamp(int(obs_ts), tz=timezone.utc).isoformat()
            if obs_ts is not None
            else utc_now().isoformat()
        )
        temp_c = float(main["temp"])
        wind_ms = float(wind.get("speed", 0.0))
        humidity_pct = float(main.get("humidity", 50.0))
    except (TypeError, ValueError) as exc:
        raise RuntimeError("OpenWeather API response contained invalid numeric weather fields.") from exc

    observation = {
        "location_name": payload.get("name") or f"({lat:.2f}, {lon:.2f})",
        "latitude": lat,
        "longitude": lon,
        "temperature_c": temp_c,
        "wind_speed_ms": wind_ms,
        "humidity_pct": humidity_pct,
        "weather_condition": str(weather_list[0].get("description", "unknown")),
        "observed_at": observed_at,
        "data_source": "OBSERVED",
    }
    _store_observation(observation, loc_key, session=session)
    return observation


def get_weather_risk(
    latitude: float,
    longitude: float,
    allow_simulated_fallback: bool = False,
    settings: Settings | None = None,
    predictor: ColdWaveMLPredictor | None = None,
    session: Session | None = None,
) -> dict[str, Any]:
    """Retrieve weather data and assess cold-wave risk (ML model or rule-based baseline).

    Never disguises simulated fallback data as real observations.
    """
    ml_engine = predictor or _DEFAULT_PREDICTOR
    warning: str | None = None
    try:
        obs = fetch_weather_observation(latitude, longitude, settings=settings, session=session)
    except RuntimeError as exc:
        if not allow_simulated_fallback:
            raise
        warning = str(exc)
        lat, lon = validate_coordinates(latitude, longitude)
        obs = {
            "location_name": f"Simulated Location ({lat:.2f}, {lon:.2f})",
            "latitude": lat,
            "longitude": lon,
            "temperature_c": 3.0,
            "wind_speed_ms": 6.5,
            "humidity_pct": 82.0,
            "weather_condition": "fog (simulated fallback)",
            "observed_at": utc_now().isoformat(),
            "data_source": "SIMULATED",
        }

    risk = ml_engine.predict(
        features={
            "temperature_c": obs["temperature_c"],
            "wind_speed_ms": obs["wind_speed_ms"],
            "humidity_pct": obs["humidity_pct"],
        },
        weather_condition=obs["weather_condition"],
        data_source=obs["data_source"],
    )

    result: dict[str, Any] = {
        "observation": obs,
        "risk": risk,
    }
    if warning:
        result["warning"] = warning
    return result


def get_geographical_risk_summary(
    locations: list[dict[str, Any]],
    allow_simulated_fallback: bool = False,
    settings: Settings | None = None,
    session: Session | None = None,
) -> list[dict[str, Any]]:
    """Evaluate cold-wave risk across multiple named locations (e.g., zones or shelters)."""
    summary: list[dict[str, Any]] = []
    for loc in locations:
        result = get_weather_risk(
            latitude=float(loc["latitude"]),
            longitude=float(loc["longitude"]),
            allow_simulated_fallback=allow_simulated_fallback,
            settings=settings,
            session=session,
        )
        summary.append(
            {
                "name": loc.get("name", result["observation"]["location_name"]),
                "latitude": loc["latitude"],
                "longitude": loc["longitude"],
                "temperature_c": result["observation"]["temperature_c"],
                "data_source": result["observation"]["data_source"],
                "risk_level": result["risk"]["risk_level"],
                "risk_score": result["risk"].get("risk_score"),
                "model_source": result["risk"]["model_source"],
            }
        )
    return summary
