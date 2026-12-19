"""Direct Leaflet + OpenStreetMap interactive map component for FrostLink.

Follows the project architecture note to integrate Leaflet directly inside Streamlit
with proper OpenStreetMap attribution, marker popups, color-coded categories,
optional proximity radius, and graceful handling of missing coordinates.
"""

from __future__ import annotations

import html
import json
from typing import Any

import streamlit.components.v1 as components


def _valid_coord(lat: Any, lon: Any) -> tuple[float, float] | None:
    try:
        lat_f = float(lat)
        lon_f = float(lon)
    except (TypeError, ValueError):
        return None
    if not (-90.0 <= lat_f <= 90.0 and -180.0 <= lon_f <= 180.0):
        return None
    return lat_f, lon_f


def _shelter_color(status: str) -> str:
    s = (status or "").lower()
    if s == "open":
        return "#16A34A"
    if s == "nearly full":
        return "#D97706"
    if s == "full":
        return "#DC2626"
    return "#64748B"


def _request_color(priority: str, status: str) -> str:
    if (status or "").lower() == "resolved":
        return "#0284C7"
    p = (priority or "").lower()
    if p == "critical":
        return "#B91C1C"
    if p == "high":
        return "#EA580C"
    if p == "medium":
        return "#CA8A04"
    return "#475569"


def _build_markers(
    shelters: list[dict[str, Any]] | None,
    requests: list[dict[str, Any]] | None,
) -> list[dict[str, Any]]:
    markers: list[dict[str, Any]] = []

    for s in shelters or []:
        coord = _valid_coord(s.get("latitude"), s.get("longitude"))
        if coord is None:
            continue
        dist_line = (
            f"<div><b>Distance:</b> {html.escape(str(s['distance_km']))} km</div>"
            if "distance_km" in s
            else ""
        )
        amenities = ", ".join(html.escape(str(a)) for a in s.get("amenities", []))
        popup = (
            f"<div style='min-width:205px;font-family:system-ui,sans-serif;font-size:12.5px;line-height:1.45;'>"
            f"<div style='font-weight:700;font-size:13.5px;color:#0F172A;margin-bottom:3px;'>🏠 {html.escape(str(s.get('name', 'Shelter')))}</div>"
            f"<div><b>Status:</b> {html.escape(str(s.get('status', 'Unknown')))}</div>"
            f"<div><b>Available Beds:</b> {html.escape(str(s.get('available_beds', '?')))} / {html.escape(str(s.get('capacity', '?')))}</div>"
            f"{dist_line}"
            f"<div><b>Address:</b> {html.escape(str(s.get('address', 'N/A')))}</div>"
            f"<div><b>Contact:</b> {html.escape(str(s.get('contact_phone', 'N/A')))}</div>"
            f"{f'<div><b>Amenities:</b> {amenities}</div>' if amenities else ''}"
            f"</div>"
        )
        markers.append(
            {
                "kind": "shelter",
                "lat": coord[0],
                "lon": coord[1],
                "color": _shelter_color(str(s.get("status", ""))),
                "label": "S",
                "title": str(s.get("name", "Shelter")),
                "popup": popup,
            }
        )

    for r in requests or []:
        coord = _valid_coord(r.get("latitude"), r.get("longitude"))
        if coord is None:
            continue
        popup = (
            f"<div style='min-width:210px;font-family:system-ui,sans-serif;font-size:12.5px;line-height:1.45;'>"
            f"<div style='font-weight:700;font-size:13.5px;color:#0F172A;margin-bottom:3px;'>🚨 Request #{html.escape(str(r.get('request_id', '')))}</div>"
            f"<div><b>Category:</b> {html.escape(str(r.get('category', 'N/A')))}</div>"
            f"<div><b>Priority:</b> {html.escape(str(r.get('priority', 'N/A')))}</div>"
            f"<div><b>Status:</b> {html.escape(str(r.get('status', 'Pending')))}</div>"
            f"<div><b>People:</b> {html.escape(str(r.get('people_count', 1)))}</div>"
            f"<div><b>Area:</b> {html.escape(str(r.get('location_label', 'N/A')))}</div>"
            f"<div><b>Notes:</b> {html.escape(str(r.get('description', '')))}</div>"
            f"</div>"
        )
        markers.append(
            {
                "kind": "request",
                "lat": coord[0],
                "lon": coord[1],
                "color": _request_color(str(r.get("priority", "")), str(r.get("status", ""))),
                "label": "!",
                "title": f"Request #{r.get('request_id', '')}",
                "popup": popup,
            }
        )

    return markers


def render_leaflet_map(
    shelters: list[dict[str, Any]] | None = None,
    requests: list[dict[str, Any]] | None = None,
    center: tuple[float, float] = (28.6139, 77.2090),
    zoom: int = 11,
    height: int = 460,
    user_location: tuple[float, float] | None = None,
    user_label: str = "Selected Location",
    radius_km: float | None = None,
    show_legend: bool = True,
) -> None:
    """Render an interactive Leaflet + OpenStreetMap view inside Streamlit."""
    markers = _build_markers(shelters, requests)
    user_coord = _valid_coord(user_location[0], user_location[1]) if user_location else None

    # Escape </script> safely when embedding JSON inside <script>
    markers_json = json.dumps(markers).replace("</", "<\\/")
    user_json = json.dumps(
        {
            "lat": user_coord[0],
            "lon": user_coord[1],
            "label": user_label,
            "radius_m": float(radius_km) * 1000.0 if radius_km else None,
        }
        if user_coord
        else None
    ).replace("</", "<\\/")

    legend_html = (
        """
        <div class="fl-map-legend">
            <div class="fl-leg-title">Map Legend</div>
            <div><span class="fl-dot" style="background:#16A34A;"></span> Shelter (Open)</div>
            <div><span class="fl-dot" style="background:#D97706;"></span> Shelter (Nearly Full)</div>
            <div><span class="fl-dot" style="background:#DC2626;"></span> Shelter (Full)</div>
            <div><span class="fl-sq" style="background:#B91C1C;"></span> Request (Critical)</div>
            <div><span class="fl-sq" style="background:#EA580C;"></span> Request (High)</div>
            <div><span class="fl-sq" style="background:#CA8A04;"></span> Request (Medium)</div>
            <div><span class="fl-sq" style="background:#0284C7;"></span> Request (Resolved)</div>
        </div>
        """
        if show_legend
        else ""
    )

    map_html = f"""
<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<link
    rel="stylesheet"
    href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"
    crossorigin=""
/>
<style>
    html, body {{
        margin: 0;
        padding: 0;
        height: 100%;
        width: 100%;
        font-family: system-ui, -apple-system, sans-serif;
    }}
    #map {{
        height: {int(height)}px;
        width: 100%;
        border-radius: 12px;
        border: 1px solid #CBD5E1;
        box-sizing: border-box;
        background: #E2E8F0;
    }}
    .fl-marker-circle {{
        width: 28px;
        height: 28px;
        border-radius: 50%;
        color: #FFFFFF;
        font-weight: 800;
        font-size: 13px;
        display: flex;
        align-items: center;
        justify-content: center;
        border: 2.5px solid #FFFFFF;
        box-shadow: 0 2px 7px rgba(15, 23, 42, 0.35);
    }}
    .fl-marker-req {{
        width: 24px;
        height: 24px;
        border-radius: 6px;
        color: #FFFFFF;
        font-weight: 900;
        font-size: 13px;
        display: flex;
        align-items: center;
        justify-content: center;
        border: 2px solid #FFFFFF;
        box-shadow: 0 2px 7px rgba(15, 23, 42, 0.35);
    }}
    .fl-marker-user {{
        width: 18px;
        height: 18px;
        border-radius: 50%;
        background: #0284C7;
        border: 3px solid #FFFFFF;
        box-shadow: 0 0 0 5px rgba(2, 132, 199, 0.28);
    }}
    .fl-map-legend {{
        position: absolute;
        bottom: 14px;
        left: 14px;
        z-index: 900;
        background: rgba(255, 255, 255, 0.94);
        border: 1px solid #CBD5E1;
        border-radius: 10px;
        padding: 8px 11px;
        font-size: 11px;
        color: #1E293B;
        line-height: 1.55;
        box-shadow: 0 2px 10px rgba(15, 23, 42, 0.14);
        backdrop-filter: blur(4px);
    }}
    .fl-leg-title {{
        font-weight: 700;
        margin-bottom: 3px;
        font-size: 11.5px;
        color: #0F172A;
    }}
    .fl-dot {{
        display: inline-block;
        width: 9px;
        height: 9px;
        border-radius: 50%;
        margin-right: 5px;
        vertical-align: middle;
    }}
    .fl-sq {{
        display: inline-block;
        width: 9px;
        height: 9px;
        border-radius: 2px;
        margin-right: 5px;
        vertical-align: middle;
    }}
    .fl-offline-note {{
        padding: 18px;
        color: #334155;
        font-size: 13px;
        text-align: center;
    }}
</style>
</head>
<body>
<div id="map"></div>
{legend_html}
<script
    src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"
    crossorigin=""
></script>
<script>
(function() {{
    const mapEl = document.getElementById('map');
    if (typeof L === 'undefined') {{
        mapEl.innerHTML = '<div class="fl-offline-note">Leaflet map library could not be loaded (check internet connectivity). Tabular shelter and request lists below remain fully available.</div>';
        return;
    }}

    const map = L.map('map', {{ scrollWheelZoom: true }}).setView([{float(center[0])}, {float(center[1])}], {int(zoom)});

    L.tileLayer('https://{{s}}.tile.openstreetmap.org/{{z}}/{{x}}/{{y}}.png', {{
        maxZoom: 19,
        attribution: '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank">OpenStreetMap</a> contributors'
    }}).addTo(map);

    const markers = {markers_json};
    const userPin = {user_json};
    const bounds = [];

    markers.forEach(function(m) {{
        const cls = m.kind === 'shelter' ? 'fl-marker-circle' : 'fl-marker-req';
        const icon = L.divIcon({{
            className: '',
            html: '<div class="' + cls + '" style="background:' + m.color + ';">' + m.label + '</div>',
            iconSize: m.kind === 'shelter' ? [28, 28] : [24, 24],
            iconAnchor: m.kind === 'shelter' ? [14, 14] : [12, 12],
            popupAnchor: [0, -14]
        }});
        L.marker([m.lat, m.lon], {{ icon: icon, title: m.title }})
            .addTo(map)
            .bindPopup(m.popup);
        bounds.push([m.lat, m.lon]);
    }});

    if (userPin) {{
        const uIcon = L.divIcon({{
            className: '',
            html: '<div class="fl-marker-user"></div>',
            iconSize: [18, 18],
            iconAnchor: [9, 9]
        }});
        L.marker([userPin.lat, userPin.lon], {{ icon: uIcon }})
            .addTo(map)
            .bindPopup('<b>' + String(userPin.label).replace(/[<>]/g, '') + '</b>');
        bounds.push([userPin.lat, userPin.lon]);

        if (userPin.radius_m) {{
            L.circle([userPin.lat, userPin.lon], {{
                radius: userPin.radius_m,
                color: '#0284C7',
                fillColor: '#38BDF8',
                fillOpacity: 0.10,
                weight: 1.5,
                dashArray: '5, 5'
            }}).addTo(map);
        }}
    }}

    if (bounds.length >= 2) {{
        map.fitBounds(bounds, {{ padding: [36, 36], maxZoom: 14 }});
    }} else if (bounds.length === 1) {{
        map.setView(bounds[0], 13);
    }}
}})();
</script>
</body>
</html>
"""
    components.html(map_html, height=int(height) + 8, scrolling=False)
