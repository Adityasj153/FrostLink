"""Weather Observations & Transparent Rule-Based Cold-Wave Risk Indicator."""

from __future__ import annotations

import html

import altair as alt
import pandas as pd
import streamlit as st

from utils.frontend_data import (
    LOCATION_PRESETS,
    compute_cold_wave_risk,
    ensure_data_initialized,
    get_weather_for_location,
)
from utils.ui import (
    render_demo_banner,
    render_footer,
    render_kpi,
    render_page_header,
    render_sidebar,
    status_pill,
)

st.set_page_config(
    page_title="Weather & Risk • FrostLink",
    page_icon="🌡️",
    layout="wide",
)

ensure_data_initialized()
render_sidebar()
render_page_header(
    "Weather & Cold-Wave Risk Indicator",
    "Monitor temperature, wind chill, fog visibility, and transparent rule-based risk readiness across zones.",
    badge="Decision Support",
)
render_demo_banner()

st.warning(
    "**Important Advisory:** The cold-wave risk indicator below uses a **transparent rule-based prototype formula** "
    "with simulated weather observations (ready for OpenWeather API swap). It is **not** an official meteorological warning. "
    "Always consult official government weather advisories during emergencies."
)

selected_loc = st.selectbox("Select Monitoring Zone", list(LOCATION_PRESETS.keys()), index=0)
weather = get_weather_for_location(selected_loc)
risk = compute_cold_wave_risk(
    weather["temperature_c"],
    weather["wind_kmh"],
    weather["visibility_km"],
)

# Risk banner
st.markdown(
    f"""
    <div class="fl-risk-banner fl-risk-{risk['tone']}">
        <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:0.5rem;">
            <div>
                <div style="font-size:0.78rem; font-weight:700; text-transform:uppercase; letter-spacing:0.05em;">
                    Rule-Based Cold-Wave Risk • {html.escape(selected_loc)}
                </div>
                <div style="font-size:1.65rem; font-weight:800; margin-top:0.15rem;">
                    {html.escape(risk['level'])} Risk &nbsp;({risk['score']} / 100)
                </div>
            </div>
            <div style="font-size:0.88rem; max-width:520px; line-height:1.45;">
                <strong>Recommended Readiness:</strong> {html.escape(risk['action'])}
            </div>
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

# Weather KPI cards
k1, k2, k3, k4 = st.columns(4)
with k1:
    render_kpi("Temperature", f"{weather['temperature_c']}°C", weather["condition"], accent="#0284C7")
with k2:
    render_kpi("Feels Like (Wind Chill)", f"{weather['feels_like_c']}°C", "Adjusted for wind speed", accent="#DC2626")
with k3:
    render_kpi("Wind Speed", f"{weather['wind_kmh']} km/h", f"Humidity: {weather['humidity_pct']}%", accent="#0F172A")
with k4:
    render_kpi("Visibility", f"{weather['visibility_km']} km", f"Source: {weather['source']}", accent="#D97706")

st.write("")
chart_col, rule_col = st.columns([1.55, 1.0])

with chart_col:
    st.subheader("24-Hour Temperature & Wind-Chill Trend")
    fc_df = pd.DataFrame(weather["forecast_24h"])
    melted = fc_df.melt(
        id_vars=["time"],
        value_vars=["temp_c", "feels_like_c"],
        var_name="Metric",
        value_name="Celsius",
    )
    melted["Metric"] = melted["Metric"].map(
        {"temp_c": "Ambient Temp (°C)", "feels_like_c": "Feels Like (°C)"}
    )
    line = (
        alt.Chart(melted)
        .mark_line(point=True, strokeWidth=3)
        .encode(
            x=alt.X("time:N", title="Local Time", sort=None),
            y=alt.Y("Celsius:Q", title="Temperature (°C)"),
            color=alt.Color(
                "Metric:N",
                scale=alt.Scale(
                    domain=["Ambient Temp (°C)", "Feels Like (°C)"],
                    range=["#0284C7", "#DC2626"],
                ),
            ),
            tooltip=["time:N", "Metric:N", "Celsius:Q"],
        )
        .properties(height=300)
    )
    st.altair_chart(line, use_container_width=True)

with rule_col:
    st.subheader("Risk Score Breakdown")
    st.markdown("**Triggered Factors:**")
    for reason in risk["reasons"]:
        st.markdown(f"- {reason}")

    with st.expander("How this prototype rule works", expanded=True):
        st.markdown(
            """
            - **Wind-chill temperature** (max **50 pts**): ≤ 1°C (+50), ≤ 4°C (+35), ≤ 8°C (+20)
            - **Wind speed** (max **25 pts**): ≥ 18 km/h (+25), ≥ 12 km/h (+15)
            - **Fog / low visibility** (max **25 pts**): ≤ 0.8 km (+25), ≤ 1.5 km (+15)
            - **Bands**: Severe (75+), High (50–74), Moderate (30–49), Low (< 30)
            - Future ML model (Scikit-learn) can replace this only after labelled data evaluation.
            """
        )

st.write("")
st.subheader("Interactive Scenario Simulator (What-If Testing)")
sc1, sc2, sc3 = st.columns(3)
with sc1:
    sim_temp = st.slider("Simulated Ambient Temp (°C)", -5.0, 20.0, float(weather["temperature_c"]), 0.5)
with sc2:
    sim_wind = st.slider("Simulated Wind Speed (km/h)", 0.0, 45.0, float(weather["wind_kmh"]), 0.5)
with sc3:
    sim_vis = st.slider("Simulated Visibility (km)", 0.1, 10.0, float(weather["visibility_km"]), 0.1)

sim_risk = compute_cold_wave_risk(sim_temp, sim_wind, sim_vis)
st.markdown(
    f"Scenario Output: {status_pill(sim_risk['level'])} "
    f"**Score {sim_risk['score']}/100** • Feels like **{sim_risk['feels_like_c']}°C** — {html.escape(sim_risk['action'])}",
    unsafe_allow_html=True,
)

st.write("")
st.subheader("City-Wide Zone Comparison")
rows = []
for zone in LOCATION_PRESETS:
    w = get_weather_for_location(zone)
    r = compute_cold_wave_risk(w["temperature_c"], w["wind_kmh"], w["visibility_km"])
    rows.append(
        {
            "Zone": zone,
            "Condition": w["condition"],
            "Temp (°C)": w["temperature_c"],
            "Feels Like (°C)": w["feels_like_c"],
            "Wind (km/h)": w["wind_kmh"],
            "Visibility (km)": w["visibility_km"],
            "Risk Score": r["score"],
            "Risk Level": r["level"],
        }
    )
zone_df = pd.DataFrame(rows).sort_values("Risk Score", ascending=False)
st.dataframe(zone_df, use_container_width=True, hide_index=True)

render_footer()
