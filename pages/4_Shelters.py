"""Shelter Directory & Management — Wired directly to backend shelter_service."""

from __future__ import annotations

import html

import streamlit as st

from utils.backend_client import (
    DEFAULT_CENTER,
    LOCATION_PRESETS,
    create_shelter,
    find_nearby_shelters,
    get_session_actor,
    get_shelters,
    shelter_status_label,
    shelters_for_map,
    update_shelter,
)
from utils.maps import render_leaflet_map
from utils.ui import (
    render_footer,
    render_kpi,
    render_page_header,
    render_sidebar,
    status_pill,
)

st.set_page_config(
    page_title="Shelters • FrostLink",
    page_icon="🏠",
    layout="wide",
)

user = render_sidebar()
actor = get_session_actor()

render_page_header(
    "Shelter Directory & Capacity",
    "Explore live night shelter availability on Leaflet + OpenStreetMap and manage capacities (Admin only).",
    badge="Connected to Backend",
)

shelters = get_shelters(active_only=False)
active_shelters = [s for s in shelters if s.get("is_active", True)]
total_cap = sum(s["total_capacity"] for s in active_shelters)
total_open = sum(s["available_capacity"] for s in active_shelters)
occ_pct = round(((total_cap - total_open) / max(total_cap, 1)) * 100)

k1, k2, k3 = st.columns(3)
with k1:
    render_kpi("Active Shelters", len(active_shelters), f"{len(shelters)} total in DB", accent="#0284C7")
with k2:
    render_kpi("Available Beds", total_open, f"Out of {total_cap} total capacity", accent="#16A34A")
with k3:
    render_kpi("Occupancy Rate", f"{occ_pct}%", "Live database calculation", accent="#D97706")

st.write("")
tab_dir, tab_manage = st.tabs(["🗺️ Map & Directory", "⚙️ Admin Capacity Management"])

with tab_dir:
    fc1, fc2, fc3 = st.columns([1.2, 1.0, 0.9])
    with fc1:
        origin = st.selectbox("Reference Area (Proximity)", ["All Locations"] + list(LOCATION_PRESETS.keys()))
    with fc2:
        only_open = st.checkbox("Only shelters with free beds", value=False)
    with fc3:
        min_beds = st.number_input("Min Free Beds", min_value=0, max_value=500, value=0)

    if origin == "All Locations":
        filtered = list(active_shelters)
        user_pin = None
        map_center = DEFAULT_CENTER
        radius = None
    else:
        lat, lon = LOCATION_PRESETS[origin]
        radius = st.slider("Proximity Radius (km)", 2, 40, 15)
        filtered = find_nearby_shelters(lat, lon, max_distance_km=float(radius), only_with_capacity=only_open, limit=50)
        user_pin = (lat, lon)
        map_center = (lat, lon)

    filtered = [
        s
        for s in filtered
        if s["available_capacity"] >= min_beds and (not only_open or s["available_capacity"] > 0)
    ]

    mc, lc = st.columns([1.45, 1.05])
    with mc:
        render_leaflet_map(
            shelters=shelters_for_map(filtered),
            center=map_center,
            user_location=user_pin,
            user_label=origin if origin != "All Locations" else "",
            radius_km=float(radius) if radius else None,
            height=460,
        )
    with lc:
        st.subheader(f"Shelters ({len(filtered)})")
        if not filtered:
            st.warning("No shelters match your filter.")
        else:
            for s in filtered:
                st_lbl = shelter_status_label(s)
                occ_ratio = max(0.0, min(1.0, s["occupied_capacity"] / max(s["total_capacity"], 1)))
                dist = f" • 📍 {s['distance_km']} km" if "distance_km" in s else ""
                with st.container(border=True):
                    st.markdown(
                        f"**{html.escape(s['name'])}** {status_pill(st_lbl)}",
                        unsafe_allow_html=True,
                    )
                    st.caption(f"{s['address']}{dist}")
                    st.progress(occ_ratio, text=f"{s['available_capacity']} open / {s['total_capacity']} total")
                    st.caption(f"Type: `{s['shelter_type']}` • Contact: {s.get('contact_number') or 'N/A'}")

with tab_manage:
    if not user or not actor or user["role"] != "ADMIN":
        st.info("Sign in with an **ADMIN** account on **Home** (`app.py`) to add or update shelters.")
    else:
        c1, c2 = st.columns(2)
        with c1:
            st.subheader("Update Shelter Occupancy")
            with st.form("upd_shelter_form"):
                s_map = {f"{s['name']} ({s['id']})": s for s in shelters}
                picked = st.selectbox("Select Shelter", list(s_map.keys()))
                target = s_map[picked]
                new_total = st.number_input("Total Capacity", min_value=0, max_value=5000, value=int(target["total_capacity"]))
                new_occ = st.number_input("Occupied Beds", min_value=0, max_value=5000, value=int(target["occupied_capacity"]))
                is_active = st.checkbox("Active / Open", value=bool(target.get("is_active", True)))
                if st.form_submit_button("Save Changes", type="primary", use_container_width=True):
                    try:
                        update_shelter(
                            target["id"],
                            actor=actor,
                            total_capacity=int(new_total),
                            occupied_capacity=int(new_occ),
                            is_active=bool(is_active),
                        )
                        st.toast(f"Updated {target['name']}.", icon="✅")
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))

        with c2:
            st.subheader("Add New Shelter")
            with st.form("new_shelter_form"):
                name = st.text_input("Shelter Name *", placeholder="e.g., Nehru Place Warming Center")
                address = st.text_input("Address *", placeholder="Street address / landmark")
                sc1, sc2 = st.columns(2)
                with sc1:
                    lat = st.number_input("Latitude", value=28.5494, format="%.5f")
                    total = st.number_input("Total Capacity", min_value=1, max_value=5000, value=60)
                    sh_type = st.selectbox("Type", ["NIGHT_SHELTER", "EMERGENCY_CAMP", "COMMUNITY_HALL"])
                with sc2:
                    lon = st.number_input("Longitude", value=77.2519, format="%.5f")
                    occ = st.number_input("Occupied Beds", min_value=0, max_value=5000, value=0)
                    contact = st.text_input("Contact Phone", placeholder="+91-98XXXXXXXX")
                if st.form_submit_button("Create Shelter", use_container_width=True):
                    try:
                        create_shelter(
                            name=name,
                            latitude=float(lat),
                            longitude=float(lon),
                            address=address,
                            total_capacity=int(total),
                            occupied_capacity=int(occ),
                            shelter_type=sh_type,
                            contact_number=contact or None,
                            actor=actor,
                        )
                        st.toast(f"Shelter '{name}' added!", icon="🏠")
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))

render_footer()
