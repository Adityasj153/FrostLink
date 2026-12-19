"""Weather & Cold-Wave ML Risk — Wired to backend weather_service + trained Joblib model."""

from __future__ import annotations

import html

import pandas as pd
import streamlit as st

from utils.backend_client import (
    LOCATION_PRESETS,
    get_geographical_risk_summary,
    get_weather_risk,
)
from utils.ui import (
    render_footer,
    render_kpi,
    render_page_header,
    render_sidebar,
    status_pill,
)

st.set_page_config(
    page_title="Weather & ML Risk • FrostLink",
    page_icon="🌡️",
    layout="wide",
)

render_sidebar()
render_page_header(
    "Weather & Cold-Wave ML Risk",
    "Uses backend OpenWeather API (with DB caching + transparent fallback) and the trained Scikit-learn model.",
    badge="ML Integrated",
)

st.warning(
    "**Decision Support Only:** Cold-wave risk predictions are prototype decision support and "
    "**not** official meteorological warnings. Always verify with IMD or local emergency authorities."
)

selected_zone = st.selectbox("Select Monitoring Zone", list(LOCATION_PRESETS.keys()), index=0)
lat, lon = LOCATION_PRESETS[selected_zone]
allow_fallback = st.checkbox(
    "Allow clearly-tagged simulated fallback when OpenWeather API key is not configured",
    value=True,
)

try:
    result = get_weather_risk(lat, lon, allow_simulated_fallback=allow_fallback)
except RuntimeError as exc:
    st.error(f"Could not fetch live weather data: {exc}")
    render_footer()
    st.stop()

obs = result["observation"]
risk = result["risk"]

if result.get("warning"):
    st.info(f"**Weather Fallback Notice:** {result['warning']}")

risk_level = str(risk.get("risk_level", "UNKNOWN"))
tone_map = {"CRITICAL": "severe", "HIGH": "high", "MODERATE": "moderate", "LOW": "low"}
banner_tone = tone_map.get(risk_level.upper(), "moderate")
model_src = risk.get("model_source", "UNKNOWN")
conf = risk.get("confidence")

st.markdown(
    f"""
    <div class="fl-risk-banner fl-risk-{banner_tone}">
        <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:0.5rem;">
            <div>
                <div style="font-size:0.78rem; font-weight:700; text-transform:uppercase; letter-spacing:0.05em;">
                    {html.escape(selected_zone)} • Model: {html.escape(model_src)} • Data: {html.escape(obs['data_source'])}
                </div>
                <div style="font-size:1.65rem; font-weight:800; margin-top:0.15rem;">
                    {html.escape(risk_level)} Cold-Wave Risk
                    {f" &nbsp;(confidence {conf:.1%})" if conf is not None else ""}
                </div>
            </div>
            <div style="font-size:0.88rem; max-width:460px;">
                <strong>Wind Chill:</strong> {risk.get('wind_chill_c', 'N/A')}°C &nbsp;|&nbsp;
                <strong>Observed:</strong> {html.escape(str(obs.get('observed_at', ''))[:19].replace('T', ' '))} UTC
            </div>
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

k1, k2, k3, k4 = st.columns(4)
with k1:
    render_kpi("Temperature", f"{obs['temperature_c']}°C", obs["weather_condition"], accent="#0284C7")
with k2:
    render_kpi("Wind Chill", f"{risk.get('wind_chill_c', obs['temperature_c'])}°C", "WMO formula", accent="#DC2626")
with k3:
    render_kpi("Wind Speed", f"{obs['wind_speed_ms']} m/s", f"Humidity: {obs['humidity_pct']}%", accent="#0F172A")
with k4:
    render_kpi("Data / Model Source", obs["data_source"], model_src, accent="#D97706")

if risk.get("reasons"):
    st.subheader("Risk Factors")
    for r in risk["reasons"]:
        st.markdown(f"- {r}")

if model_src == "ML_JOBLIB_MODEL":
    st.success(
        f"Loaded trained Scikit-learn model from `{risk.get('model_path', 'ml/models/cold_risk_model.joblib')}` "
        "(10-year New Delhi Open-Meteo ERA5 dataset, next-24h minimum wind-chill severity)."
    )
else:
    st.info(f"Using rule-based baseline engine (`{risk.get('fallback_reason', 'model unavailable')}`).")

st.write("")
st.subheader("Multi-Zone Risk Summary")
locations = [
    {"name": name, "latitude": coords[0], "longitude": coords[1]}
    for name, coords in LOCATION_PRESETS.items()
]
summary = get_geographical_risk_summary(locations, allow_simulated_fallback=allow_fallback)
if summary:
    st.dataframe(pd.DataFrame(summary), use_container_width=True, hide_index=True)

render_footer()
