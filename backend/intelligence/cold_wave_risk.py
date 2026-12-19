"""Rule-based baseline cold-wave risk assessment engine."""

from __future__ import annotations

from typing import Any

RISK_LEVELS = ("LOW", "MODERATE", "HIGH", "CRITICAL")


def compute_wind_chill_c(temperature_c: float, wind_speed_ms: float) -> float:
    """Estimate wind chill in Celsius using standard North American/WMO formula.

    Applies when temperature <= 10 C and wind speed > 1.34 m/s (4.8 km/h).
    Otherwise returns ambient temperature.
    """
    wind_kmh = max(0.0, wind_speed_ms * 3.6)
    if temperature_c <= 10.0 and wind_kmh > 4.8:
        wc = (
            13.12
            + 0.6215 * temperature_c
            - 11.37 * (wind_kmh ** 0.16)
            + 0.3965 * temperature_c * (wind_kmh ** 0.16)
        )
        return round(wc, 2)
    return round(float(temperature_c), 2)


def assess_cold_wave_risk(
    temperature_c: float,
    wind_speed_ms: float = 0.0,
    humidity_pct: float = 50.0,
    weather_condition: str = "clear",
    data_source: str = "OBSERVED",
) -> dict[str, Any]:
    """Classify cold-wave risk using transparent, documented meteorological thresholds.

    Clearly tags whether the assessment used OBSERVED, CACHED, or SIMULATED input data.
    """
    if wind_speed_ms < 0:
        raise ValueError("wind_speed_ms cannot be negative.")
    if not (0.0 <= humidity_pct <= 100.0):
        raise ValueError("humidity_pct must be between 0 and 100.")

    wind_chill = compute_wind_chill_c(temperature_c, wind_speed_ms)
    score = 0.0
    reasons: list[str] = []

    # Wind chill / apparent temperature thresholds
    if wind_chill <= -5.0:
        score += 65.0
        reasons.append(f"Extreme wind chill ({wind_chill:.1f}°C <= -5°C)")
    elif wind_chill <= 2.0:
        score += 48.0
        reasons.append(f"Severe cold wind chill ({wind_chill:.1f}°C <= 2°C)")
    elif wind_chill <= 6.0:
        score += 30.0
        reasons.append(f"Cold-wave threshold ({wind_chill:.1f}°C <= 6°C)")
    elif wind_chill <= 10.0:
        score += 15.0
        reasons.append(f"Chilly conditions ({wind_chill:.1f}°C <= 10°C)")
    else:
        reasons.append(f"Mild temperature ({wind_chill:.1f}°C)")

    # High wind factor
    if wind_speed_ms >= 10.0:
        score += 15.0
        reasons.append(f"Strong winds ({wind_speed_ms:.1f} m/s)")
    elif wind_speed_ms >= 5.0:
        score += 7.0
        reasons.append(f"Moderate winds ({wind_speed_ms:.1f} m/s)")

    # High humidity intensifies conductive heat loss in cold air
    if humidity_pct >= 80.0 and temperature_c <= 10.0:
        score += 10.0
        reasons.append(f"High humidity in cold air ({humidity_pct:.0f}%)")

    # Adverse precipitation / fog conditions
    cond = (weather_condition or "").lower()
    if any(k in cond for k in ("blizzard", "snow", "sleet", "freezing", "ice", "storm")):
        score += 15.0
        reasons.append(f"Hazardous winter condition: {weather_condition}")
    elif any(k in cond for k in ("rain", "drizzle", "fog", "mist")):
        score += 7.0
        reasons.append(f"Wet/low-visibility condition: {weather_condition}")

    risk_score = int(round(max(0.0, min(100.0, score))))
    if risk_score >= 75:
        risk_level = "CRITICAL"
    elif risk_score >= 50:
        risk_level = "HIGH"
    elif risk_score >= 25:
        risk_level = "MODERATE"
    else:
        risk_level = "LOW"

    return {
        "risk_level": risk_level,
        "risk_score": risk_score,
        "wind_chill_c": wind_chill,
        "model_source": "RULE_BASED_BASELINE",
        "data_source": data_source,
        "confidence": None,
        "reasons": reasons,
    }
