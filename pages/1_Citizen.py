"""Citizen / Community Portal — Emergency requests, shelter discovery, and tracking."""

from __future__ import annotations

import html
import re

import streamlit as st

from utils.frontend_data import (
    DEFAULT_CENTER,
    LOCATION_PRESETS,
    PRIORITY_LEVELS,
    REQUEST_CATEGORIES,
    create_request,
    ensure_data_initialized,
    find_nearby_shelters,
    get_requests,
    get_volunteer_name,
)
from utils.maps import render_leaflet_map
from utils.ui import (
    render_demo_banner,
    render_footer,
    render_page_header,
    render_sidebar,
    status_pill,
)

st.set_page_config(
    page_title="Citizen Portal • FrostLink",
    page_icon="🆘",
    layout="wide",
)

ensure_data_initialized()
render_sidebar()
render_page_header(
    "Citizen & Community Assistance",
    "Request urgent cold-wave help, locate the nearest heated shelter, and track submitted requests.",
    badge="Community View",
)
render_demo_banner()

tab_request, tab_shelters, tab_track = st.tabs(
    ["🆘 Submit Emergency Request", "🏠 Find Nearby Shelters", "🔎 Track Request Status"]
)

# ---------------- Tab 1: Submit Emergency Request ----------------
with tab_request:
    left, right = st.columns([1.35, 1.0])

    with left:
        st.subheader("New Assistance Request")
        with st.form("citizen_request_form", clear_on_submit=False):
            c1, c2 = st.columns(2)
            with c1:
                requester_name = st.text_input(
                    "Your Name / Reporter Name *",
                    value="" if st.session_state.get("user_name") == "Guest User" else st.session_state.get("user_name", ""),
                    placeholder="e.g., Arjun Verma",
                )
            with c2:
                requester_phone = st.text_input(
                    "Contact Phone *",
                    placeholder="+91-98XXXXXXXX",
                )

            c3, c4, c5 = st.columns([1.3, 1.0, 0.8])
            with c3:
                category = st.selectbox("Assistance Category *", REQUEST_CATEGORIES)
            with c4:
                priority = st.selectbox(
                    "Urgency Level *",
                    PRIORITY_LEVELS,
                    index=1,
                    help="Select Critical for medical emergencies, severe hypothermia signs, or stranded children/elderly.",
                )
            with c5:
                people_count = st.number_input("People", min_value=1, max_value=50, value=1)

            location_mode = st.radio(
                "Location Input Method",
                ["Choose Area Preset", "Enter Custom Coordinates"],
                horizontal=True,
            )
            if location_mode == "Choose Area Preset":
                preset_name = st.selectbox("Nearest Area / Landmark *", list(LOCATION_PRESETS.keys()))
                lat, lon = LOCATION_PRESETS[preset_name]
                landmark_detail = st.text_input(
                    "Specific Landmark (optional)",
                    placeholder="e.g., Near Gate 2 Metro exit",
                )
                location_label = f"{preset_name} ({landmark_detail.strip()})" if landmark_detail.strip() else preset_name
            else:
                lc1, lc2, lc3 = st.columns(3)
                with lc1:
                    location_label = st.text_input("Area / Landmark *", placeholder="e.g., Kashmere Gate")
                with lc2:
                    lat = st.number_input("Latitude", value=DEFAULT_CENTER[0], format="%.5f")
                with lc3:
                    lon = st.number_input("Longitude", value=DEFAULT_CENTER[1], format="%.5f")

            description = st.text_area(
                "Situation Description *",
                height=105,
                placeholder="Briefly describe who needs help, exact spot, clothing/medical condition, and hazards.",
            )

            consent = st.checkbox(
                "I understand this prototype stores data in demo mode and sends simulated SMS confirmations."
            )
            submitted = st.form_submit_button("Submit Emergency Request", type="primary", use_container_width=True)

            if submitted:
                errors = []
                if len(requester_name.strip()) < 2:
                    errors.append("Please enter a valid name.")
                digits = re.sub(r"\D", "", requester_phone)
                if len(digits) < 8:
                    errors.append("Please enter a valid contact phone number (at least 8 digits).")
                if len(location_label.strip()) < 3:
                    errors.append("Please provide a location or landmark.")
                if len(description.strip()) < 10:
                    errors.append("Please provide a brief description (at least 10 characters).")
                if not consent:
                    errors.append("Please confirm the demo submission checkbox.")

                # Basic duplicate check against recent identical pending request
                recent_dupes = [
                    r
                    for r in get_requests()
                    if r["status"] == "Pending"
                    and re.sub(r"\D", "", r["requester_phone"]) == digits
                    and r["category"] == category
                ]
                if recent_dupes and not errors:
                    errors.append(
                        f"A pending {category} request (#{recent_dupes[0]['request_id']}) already exists for this phone number. "
                        "Check the 'Track Request Status' tab."
                    )

                if errors:
                    for err in errors:
                        st.error(err)
                else:
                    new_req = create_request(
                        requester_name=requester_name,
                        requester_phone=requester_phone,
                        category=category,
                        description=description,
                        people_count=int(people_count),
                        location_label=location_label,
                        latitude=float(lat),
                        longitude=float(lon),
                        priority=priority,
                    )
                    st.session_state["last_submitted_request_id"] = new_req["request_id"]
                    st.success(
                        f"Request **#{new_req['request_id']}** submitted successfully! "
                        f"A simulated SMS confirmation was logged for **{new_req['requester_phone']}**."
                    )

    with right:
        st.subheader("When to Call 112 Directly")
        st.error(
            "**Life-threatening cold emergencies** (unconsciousness, severe shivering stopping, frostbite, "
            "breathing difficulty) require immediate emergency dispatch via **112** or **108**."
        )
        st.markdown(
            """
            <div class="fl-card">
                <div class="fl-card-title">Tips While Waiting for Help</div>
                <ul style="font-size:0.88rem; color:#334155; padding-left:1.15rem; margin:0.4rem 0 0 0; line-height:1.6;">
                    <li>Move out of wind and damp ground if possible.</li>
                    <li>Cover head, neck, hands, and feet first to reduce heat loss.</li>
                    <li>Offer warm (not scalding) water or food if alert.</li>
                    <li>Share your exact landmark or shelter name with responders.</li>
                </ul>
            </div>
            """,
            unsafe_allow_html=True,
        )
        last_id = st.session_state.get("last_submitted_request_id")
        if last_id:
            st.info(f"Your latest submitted request ID is **#{last_id}**.")

# ---------------- Tab 2: Nearby Shelters ----------------
with tab_shelters:
    st.subheader("Discover Nearby Heated Shelters")
    fc1, fc2, fc3 = st.columns([1.2, 1.0, 0.9])
    with fc1:
        selected_zone = st.selectbox("Your Area", list(LOCATION_PRESETS.keys()), key="cit_zone")
    with fc2:
        radius_km = st.slider("Search Radius (km)", min_value=2, max_value=25, value=10, step=1)
    with fc3:
        only_open = st.checkbox("Only show beds available", value=True)

    user_lat, user_lon = LOCATION_PRESETS[selected_zone]
    nearby = find_nearby_shelters(user_lat, user_lon, max_km=float(radius_km))
    if only_open:
        nearby = [s for s in nearby if s["available_beds"] > 0 and s["status"] != "Closed"]

    st.caption(f"Showing **{len(nearby)}** shelter(s) within **{radius_km} km** of **{selected_zone}**.")

    mc1, mc2 = st.columns([1.45, 1.0])
    with mc1:
        render_leaflet_map(
            shelters=nearby,
            center=(user_lat, user_lon),
            user_location=(user_lat, user_lon),
            user_label=selected_zone,
            radius_km=float(radius_km),
            height=410,
        )
    with mc2:
        if not nearby:
            st.warning("No matching shelters within this radius. Try expanding the search radius.")
        else:
            for s in nearby:
                amenities = " • ".join(html.escape(a) for a in s["amenities"])
                st.markdown(
                    f"""
                    <div class="fl-card" style="padding:0.85rem 1rem;">
                        <div class="fl-card-title">{html.escape(s['name'])} {status_pill(s['status'])}</div>
                        <div class="fl-card-meta">📍 {s['distance_km']} km away • {html.escape(s['address'])}</div>
                        <div style="font-size:0.85rem; color:#1E293B;">
                            <strong>{s['available_beds']} / {s['capacity']}</strong> beds open &nbsp;|&nbsp;
                            📞 {html.escape(s['contact_phone'])}
                        </div>
                        <div style="font-size:0.78rem; color:#475569; margin-top:0.25rem;">{amenities}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

# ---------------- Tab 3: Track Request Status ----------------
with tab_track:
    st.subheader("Track an Existing Request")
    query = st.text_input(
        "Search by Request ID or Phone Number",
        placeholder="e.g., 1001 or 55002",
        value=str(st.session_state.get("last_submitted_request_id", "")),
    ).strip()

    all_reqs = get_requests()
    if query:
        clean_q = query.lstrip("#").lower()
        matches = [
            r
            for r in all_reqs
            if clean_q in str(r["request_id"]).lower()
            or clean_q in r["requester_phone"].lower()
            or clean_q in r["requester_name"].lower()
        ]
    else:
        matches = all_reqs[:5]
        st.caption("Showing the 5 most recent demo requests. Enter an ID or phone number to filter.")

    if not matches:
        st.info("No matching request found.")
    else:
        for r in matches:
            vol_name = get_volunteer_name(r["assigned_volunteer_id"])
            st.markdown(
                f"""
                <div class="fl-card">
                    <div class="fl-card-title">
                        Request #{r['request_id']} — {html.escape(r['category'])}
                        {status_pill(r['priority'])} {status_pill(r['status'])}
                    </div>
                    <div class="fl-card-meta">
                        Submitted: {html.escape(r['created_at'])} • Area: {html.escape(r['location_label'])} •
                        People: {r['people_count']}
                    </div>
                    <div style="font-size:0.88rem; color:#334155; margin-bottom:0.3rem;">
                        {html.escape(r['description'])}
                    </div>
                    <div style="font-size:0.82rem; color:#0369A1;">
                        <strong>Assigned Volunteer:</strong> {html.escape(vol_name)}
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

render_footer()
