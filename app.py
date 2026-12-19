"""FrostLink — Intelligent Cold-Wave Emergency Response System (Streamlit Entrypoint)."""

from __future__ import annotations

import streamlit as st

from utils.frontend_data import (
    DEFAULT_CITY,
    compute_cold_wave_risk,
    ensure_data_initialized,
    get_backend_integration_status,
    get_requests,
    get_resources,
    get_shelters,
    get_volunteers,
    get_weather_for_location,
)
from utils.maps import render_leaflet_map
from utils.ui import (
    render_demo_banner,
    render_footer,
    render_hero,
    render_kpi,
    render_sidebar,
)

st.set_page_config(
    page_title="FrostLink • Cold-Wave Emergency Response",
    page_icon="❄️",
    layout="wide",
    initial_sidebar_state="expanded",
)

ensure_data_initialized()
active_role = render_sidebar()

render_hero(
    title="FrostLink Emergency Response Platform",
    subtitle=(
        "Connecting vulnerable communities, night shelters, NGOs, and field volunteers "
        "during severe cold-wave conditions with live mapping, triage, and weather-informed readiness."
    ),
    tag=f"{DEFAULT_CITY} Prototype • Active Role: {active_role}",
)

render_demo_banner()

shelters = get_shelters()
requests = get_requests()
volunteers = get_volunteers()
resources = get_resources()

total_beds_open = sum(s["available_beds"] for s in shelters if s["status"] != "Closed")
total_capacity = sum(s["capacity"] for s in shelters if s["status"] != "Closed")
active_reqs = [r for r in requests if r["status"] in {"Pending", "Assigned", "In Progress"}]
critical_reqs = [r for r in active_reqs if r["priority"] == "Critical"]
available_vols = [v for v in volunteers if v["availability"] == "Available"]
low_stock_items = [r for r in resources if r["quantity"] <= r["threshold"]]

weather = get_weather_for_location("Connaught Place")
risk = compute_cold_wave_risk(
    weather["temperature_c"], weather["wind_kmh"], weather["visibility_km"]
)

# Top KPI row
k1, k2, k3, k4 = st.columns(4)
with k1:
    render_kpi(
        "Available Shelter Beds",
        total_beds_open,
        f"{total_beds_open} of {total_capacity} beds open across {len(shelters)} shelters",
        accent="#16A34A",
    )
with k2:
    render_kpi(
        "Active Requests",
        len(active_reqs),
        f"{len(critical_reqs)} critical requiring urgent dispatch",
        accent="#DC2626",
    )
with k3:
    render_kpi(
        "Available Volunteers",
        f"{len(available_vols)} / {len(volunteers)}",
        "Ready for rapid dispatch & outreach",
        accent="#0284C7",
    )
with k4:
    render_kpi(
        "Cold-Wave Risk (Demo)",
        f"{risk['level']} ({risk['score']}/100)",
        f"{weather['temperature_c']}°C • Feels like {risk['feels_like_c']}°C",
        accent="#D97706",
    )

st.write("")

# Role selection / quick navigation
st.subheader("Choose Your Workspace")
rc1, rc2, rc3 = st.columns(3)

with rc1:
    st.markdown(
        """
        <div class="fl-role-card" style="border-top: 4px solid #0284C7;">
            <div style="font-size:1.5rem;">🆘</div>
            <h4>Citizen / Community</h4>
            <p>Submit emergency help requests, discover nearby heated night shelters, and track request status.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if st.button("Open Citizen Portal", use_container_width=True, key="go_citizen"):
        st.session_state["user_role"] = "Citizen"
        st.switch_page("pages/1_Citizen.py")

with rc2:
    st.markdown(
        """
        <div class="fl-role-card" style="border-top: 4px solid #16A34A;">
            <div style="font-size:1.5rem;">🤝</div>
            <h4>Field Volunteer</h4>
            <p>Toggle availability, accept assigned emergencies, update mission progress, and view alerts.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if st.button("Open Volunteer Hub", use_container_width=True, key="go_volunteer"):
        st.session_state["user_role"] = "Volunteer"
        st.switch_page("pages/2_Volunteer.py")

with rc3:
    st.markdown(
        """
        <div class="fl-role-card" style="border-top: 4px solid #0F172A;">
            <div style="font-size:1.5rem;">🛡️</div>
            <h4>Admin / NGO Command</h4>
            <p>Triage requests, dispatch volunteers, manage relief stock, and review notification logs.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if st.button("Open Admin Command", use_container_width=True, key="go_admin"):
        st.session_state["user_role"] = "Admin / NGO"
        st.switch_page("pages/3_Admin.py")

st.write("")

# Overview Map + Quick Status panel
map_col, side_col = st.columns([1.65, 1.0])

with map_col:
    st.subheader("Live Operations Map (Leaflet + OpenStreetMap)")
    show_shelters = st.toggle("Show Shelters", value=True, key="home_show_shelters")
    show_requests = st.toggle("Show Active Requests", value=True, key="home_show_requests")
    render_leaflet_map(
        shelters=shelters if show_shelters else [],
        requests=active_reqs if show_requests else [],
        height=420,
    )

with side_col:
    st.subheader("Operational Alerts")
    if critical_reqs:
        st.error(f"**{len(critical_reqs)} Critical Request(s)** waiting or active right now.")
        for req in critical_reqs[:3]:
            st.markdown(
                f"- **#{req['request_id']} ({req['category']})** — {req['location_label']} "
                f"• `{req['status']}`"
            )
    else:
        st.success("No critical unassigned requests at the moment.")

    if low_stock_items:
        st.warning(f"**{len(low_stock_items)} Low-Stock Relief Item(s)** below threshold.")
        for item in low_stock_items[:3]:
            st.markdown(
                f"- **{item['resource_type']}** at Shelter #{item['shelter_id']}: "
                f"{item['quantity']} {item['unit']} (min {item['threshold']})"
            )

    st.write("")
    st.markdown("#### Quick Sign-In (Demo Profile)")
    with st.form("quick_signin_form"):
        name_input = st.text_input("Display Name", value=st.session_state.get("user_name", "Guest User"))
        role_input = st.selectbox(
            "Role",
            ["Citizen", "Volunteer", "Admin / NGO"],
            index=["Citizen", "Volunteer", "Admin / NGO"].index(active_role),
        )
        if st.form_submit_button("Apply Profile", use_container_width=True):
            st.session_state["user_name"] = name_input.strip() or "Guest User"
            st.session_state["user_role"] = role_input
            st.toast(f"Switched profile to {st.session_state['user_name']} ({role_input}).", icon="✅")
            st.rerun()

# Backend collaboration readiness panel
with st.expander("Backend Integration Readiness (For Simultaneous Team Development)", expanded=False):
    st.caption(
        "Automatically detects when files in `database/` and `services/` are populated by your teammate. "
        "See `FRONTEND_BACKEND_CONTRACT.md` for expected schemas and function signatures."
    )
    status_map = get_backend_integration_status()
    cols = st.columns(2)
    for idx, (filename, ready) in enumerate(status_map.items()):
        with cols[idx % 2]:
            icon = "🟢 Connected / Implemented" if ready else "🟡 Pending (Using Demo Adapter)"
            st.markdown(f"- `{filename}` — {icon}")

render_footer()
