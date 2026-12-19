"""Shelter Directory, Interactive Leaflet Map, and Bed Capacity Management."""

from __future__ import annotations

import html

import streamlit as st

from utils.frontend_data import (
    DEFAULT_CENTER,
    LOCATION_PRESETS,
    create_shelter,
    ensure_data_initialized,
    find_nearby_shelters,
    get_shelters,
    update_shelter_beds,
)
from utils.maps import render_leaflet_map
from utils.ui import (
    render_demo_banner,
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

ensure_data_initialized()
render_sidebar()
render_page_header(
    "Shelter Directory & Capacity",
    "Explore heated night shelters on an interactive OpenStreetMap view, filter by amenities, and update bed counts.",
    badge="Live Map",
)
render_demo_banner()

shelters = get_shelters()
total_cap = sum(s["capacity"] for s in shelters)
total_open = sum(s["available_beds"] for s in shelters)
open_count = sum(1 for s in shelters if s["status"] == "Open")
full_count = sum(1 for s in shelters if s["status"] == "Full")

k1, k2, k3, k4 = st.columns(4)
with k1:
    render_kpi("Total Shelters", len(shelters), f"{open_count} open • {full_count} full", accent="#0284C7")
with k2:
    render_kpi("Available Beds", total_open, f"Out of {total_cap} total capacity", accent="#16A34A")
with k3:
    occ_pct = round(((total_cap - total_open) / max(total_cap, 1)) * 100)
    render_kpi("Occupancy Rate", f"{occ_pct}%", "City-wide shelter utilization", accent="#D97706")
with k4:
    heated = sum(1 for s in shelters if "Heated" in s["amenities"])
    render_kpi("Heated Centers", heated, "Equipped with indoor heating", accent="#0F172A")

st.write("")
tab_dir, tab_manage = st.tabs(["🗺️ Map & Directory", "⚙️ Update Beds / Add Shelter"])

with tab_dir:
    all_amenities = sorted({a for s in shelters for a in s["amenities"]})
    fc1, fc2, fc3, fc4 = st.columns([1.15, 1.0, 1.15, 0.9])
    with fc1:
        origin_choice = st.selectbox("Reference Area (Proximity)", ["All Delhi"] + list(LOCATION_PRESETS.keys()))
    with fc2:
        status_filter = st.multiselect("Status", ["Open", "Nearly Full", "Full", "Closed"], default=["Open", "Nearly Full", "Full"])
    with fc3:
        amenity_filter = st.multiselect("Required Amenities", all_amenities)
    with fc4:
        min_beds = st.number_input("Min Beds Open", min_value=0, max_value=100, value=0)

    if origin_choice == "All Delhi":
        filtered = list(shelters)
        user_pin = None
        map_center = DEFAULT_CENTER
        radius = None
    else:
        lat, lon = LOCATION_PRESETS[origin_choice]
        radius = st.slider("Proximity Radius (km)", 2, 25, 12, key="sh_radius")
        filtered = find_nearby_shelters(lat, lon, max_km=float(radius))
        user_pin = (lat, lon)
        map_center = (lat, lon)

    filtered = [
        s
        for s in filtered
        if s["status"] in status_filter
        and s["available_beds"] >= min_beds
        and all(a in s["amenities"] for a in amenity_filter)
    ]

    mc, lc = st.columns([1.45, 1.05])
    with mc:
        render_leaflet_map(
            shelters=filtered,
            center=map_center,
            user_location=user_pin,
            user_label=origin_choice if origin_choice != "All Delhi" else "",
            radius_km=float(radius) if radius else None,
            height=480,
        )
        st.caption("Map tiles © OpenStreetMap contributors via Leaflet 1.9.4.")

    with lc:
        st.subheader(f"Matching Shelters ({len(filtered)})")
        if not filtered:
            st.warning("No shelters match your filter criteria.")
        else:
            for s in filtered:
                occ = max(0, min(1.0, (s["capacity"] - s["available_beds"]) / max(s["capacity"], 1)))
                dist_txt = f" • 📍 {s['distance_km']} km" if "distance_km" in s else ""
                with st.container(border=True):
                    st.markdown(
                        f"**{html.escape(s['name'])}** {status_pill(s['status'])}",
                        unsafe_allow_html=True,
                    )
                    st.caption(f"{s['address']}{dist_txt}")
                    st.progress(occ, text=f"{s['available_beds']} beds open / {s['capacity']} capacity")
                    st.caption(
                        f"Contact: {s['contact_name']} ({s['contact_phone']}) • "
                        f"Amenities: {', '.join(s['amenities'])}"
                    )

with tab_manage:
    mc1, mc2 = st.columns(2)
    with mc1:
        st.subheader("Quick Bed Availability Update")
        with st.form("shelter_bed_update_form"):
            s_map = {f"{s['name']} ({s['available_beds']}/{s['capacity']} open)": s for s in shelters}
            chosen = st.selectbox("Select Shelter", list(s_map.keys()))
            target = s_map[chosen]
            new_beds = st.number_input(
                "Available Beds",
                min_value=0,
                max_value=target["capacity"],
                value=target["available_beds"],
            )
            if st.form_submit_button("Update Available Beds", type="primary", use_container_width=True):
                update_shelter_beds(target["shelter_id"], int(new_beds))
                st.toast(f"Updated {target['name']} to {new_beds} available beds.", icon="✅")
                st.rerun()

    with mc2:
        st.subheader("Register a New Shelter")
        with st.form("add_shelter_form"):
            name = st.text_input("Shelter Name *", placeholder="e.g., Nehru Place Warming Center")
            address = st.text_input("Address *", placeholder="Full street address or landmark")
            c1, c2 = st.columns(2)
            with c1:
                lat = st.number_input("Latitude", value=28.5494, format="%.5f")
                capacity = st.number_input("Total Capacity", min_value=5, max_value=1000, value=60)
                contact_name = st.text_input("Contact Person", placeholder="Coordinator name")
            with c2:
                lon = st.number_input("Longitude", value=77.2519, format="%.5f")
                avail = st.number_input("Initial Available Beds", min_value=0, max_value=1000, value=45)
                contact_phone = st.text_input("Contact Phone", placeholder="+91-98XXXXXXXX")
            amenities = st.multiselect(
                "Amenities",
                ["Heated", "Meals", "Blankets", "Hot Water", "Medical", "Restrooms", "Child Care"],
                default=["Heated", "Blankets", "Restrooms"],
            )
            if st.form_submit_button("Add Shelter to Directory", use_container_width=True):
                if len(name.strip()) < 3 or len(address.strip()) < 5:
                    st.error("Please enter both a shelter name and address.")
                else:
                    create_shelter(
                        name=name,
                        address=address,
                        latitude=float(lat),
                        longitude=float(lon),
                        capacity=int(capacity),
                        available_beds=int(avail),
                        contact_name=contact_name or "Shelter Desk",
                        contact_phone=contact_phone or "N/A",
                        amenities=amenities,
                    )
                    st.toast(f"Added shelter '{name}'.", icon="🏠")
                    st.rerun()

render_footer()
