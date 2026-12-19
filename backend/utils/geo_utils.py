"""Geospatial calculation utilities using the Haversine formula."""

from __future__ import annotations

import math

EARTH_RADIUS_KM = 6371.0088


def validate_coordinates(latitude: float, longitude: float) -> tuple[float, float]:
    """Validate geographic coordinates in WGS84 decimal degrees."""
    lat = float(latitude)
    lon = float(longitude)
    if math.isnan(lat) or math.isnan(lon) or math.isinf(lat) or math.isinf(lon):
        raise ValueError("Latitude and longitude must be finite numbers.")
    if not (-90.0 <= lat <= 90.0):
        raise ValueError(f"Latitude {lat} out of range [-90, 90].")
    if not (-180.0 <= lon <= 180.0):
        raise ValueError(f"Longitude {lon} out of range [-180, 180].")
    return lat, lon


def haversine_distance_km(
    lat1: float, lon1: float, lat2: float, lon2: float
) -> float:
    """Calculate great-circle distance between two points in kilometres."""
    lat1, lon1 = validate_coordinates(lat1, lon1)
    lat2, lon2 = validate_coordinates(lat2, lon2)

    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)

    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return EARTH_RADIUS_KM * c


def estimate_road_distance_km(straight_line_km: float, detour_factor: float = 1.25) -> float:
    """Estimate travel distance from straight-line distance using a detour factor."""
    if straight_line_km < 0:
        raise ValueError("Distance cannot be negative.")
    return round(straight_line_km * detour_factor, 2)


def location_cache_key(latitude: float, longitude: float, precision: int = 2) -> str:
    """Create a grid-rounded cache key for weather observations (~1.1 km at precision=2)."""
    lat, lon = validate_coordinates(latitude, longitude)
    return f"{round(lat, precision):.{precision}f},{round(lon, precision):.{precision}f}"
