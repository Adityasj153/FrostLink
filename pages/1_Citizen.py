"""Citizen Portal — Wired directly to backend emergency & shelter services."""

from __future__ import annotations

import html
import uuid

import streamlit as st

from utils.backend_client import (
    DEFAULT_CENTER,
    LOCATION_PRESETS,
    create_emergency,
    find_nearby_shelters,
    get_activity_history,
    get_session_actor,
    list_emergencies,
    priority_label_from_score,
    shelter_status_label,
    shelters_for_map,
)
from utils.maps import render_leaflet_map
from utils.ui import (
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

user = render_sidebar()
actor = get_session_actor()

render_page_header(
    "Citizen & Community Assistance",
    "Submit urgent cold-wave emergency requests, locate nearby heated shelters, and track real-time audit status.",
    badge="Connected to Backend",
)

tab_request, tab_shelters, tab_track = st.tabs(
    ["🆘 Submit Emergency Request", "🏠 Find Nearby Shelters", "🔎 My Requests & Audit Trail"]
)

# ---------------- Tab 1: Submit Emergency Request ----------------
with tab_request:
    if not user or not actor:
        st.info("Please **Sign In** or **Register** on the **Home** page (`app.py`) to submit a tracked emergency request.")
    else:
        left, right = st.columns([1.35, 1.0])
        with left:
            st.subheader("New Emergency Request")
            with st.form("citizen_emergency_form"):
                c1, c2, c3 = st.columns([1.1, 0.9, 1.0])
                with c1:
                    severity = st.select_slider(
                        "Severity (1 = Low, 5 = Critical)",
                        options=[1, 2, 3, 4, 5],
                        value=4,
                    )
                with c2:
                    people_count = st.number_input("People Affected", min_value=1, max_value=100, value=1)
                with c3:
                    vulnerable = st.checkbox("Elderly / Child / Medical Need", value=False)

                loc_mode = st.radio(
                    "Location Method",
                    ["Choose Area Preset", "Enter Coordinates"],
                    horizontal=True,
                )
                if loc_mode == "Choose Area Preset":
                    preset = st.selectbox("Nearest Landmark / Zone", list(LOCATION_PRESETS.keys()))
                    lat, lon = LOCATION_PRESETS[preset]
                else:
                    lc1, lc2 = st.columns(2)
                    with lc1:
                        lat = st.number_input("Latitude", value=DEFAULT_CENTER[0], format="%.5f")
                    with lc2:
                        lon = st.number_input("Longitude", value=DEFAULT_CENTER[1], format="%.5f")

                description = st.text_area(
                    "Situation Description *",
                    height=110,
                    placeholder="Describe who needs assistance, exact landmark, cold exposure or medical symptoms.",
                )

                # Reuse one idempotency key per draft form session to guard against accidental double-clicks
                if "cit_idem_key" not in st.session_state:
                    st.session_state["cit_idem_key"] = str(uuid.uuid4())

                if st.form_submit_button("Submit Emergency Request", type="primary", use_container_width=True):
                    try:
                        created = create_emergency(
                            citizen_id=user["id"],
                            latitude=float(lat),
                            longitude=float(lon),
                            description=description,
                            people_count=int(people_count),
                            severity=int(severity),
                            vulnerable_person=bool(vulnerable),
                            idempotency_key=st.session_state["cit_idem_key"],
                            notify_admin=True,
                        )
                        st.session_state.pop("cit_idem_key", None)
                        if created.get("duplicate"):
                            st.warning(f"Duplicate submission skipped — existing request **{created['id']}** returned.")
                        else:
                            st.success(
                                f"Emergency **{created['id']}** persisted! "
                                f"Priority Score: **{created['priority_score']}/100** "
                                f"({priority_label_from_score(int(created['priority_score']))})."
                            )
                            details = created.get("priority_details", {})
                            if details.get("reasons"):
                                st.caption("Priority factors: " + " • ".join(details["reasons"]))
                    except (ValueError, LookupError, RuntimeError) as exc:
                        st.error(str(exc))

        with right:
            st.error(
                "**Life-threatening cold emergencies** (unconsciousness, frostbite, stopped shivering) "
                "require immediate dispatch via **112** or **108**."
            )
            st.markdown(
                """
                <div class="fl-card">
                    <div class="fl-card-title">How Priority Scoring Works</div>
                    <p style="font-size:0.86rem; color:#475569; margin:0.35rem 0 0 0; line-height:1.5;">
                        The backend automatically ranks every request using severity, group size,
                        vulnerability status, elapsed waiting time, and whether an open shelter exists within 5 km.
                    </p>
                </div>
                """,
                unsafe_allow_html=True,
            )

# ---------------- Tab 2: Nearby Shelters ----------------
with tab_shelters:
    st.subheader("Discover Nearby Shelters")
    fc1, fc2, fc3 = st.columns([1.2, 1.0, 0.9])
    with fc1:
        zone = st.selectbox("Your Area", list(LOCATION_PRESETS.keys()), key="cit_sh_zone")
    with fc2:
        radius = st.slider("Radius (km)", 2, 30, 15)
    with fc3:
        only_open = st.checkbox("Only with free beds", value=True)

    u_lat, u_lon = LOCATION_PRESETS[zone]
    nearby = find_nearby_shelters(
        latitude=u_lat,
        longitude=u_lon,
        max_distance_km=float(radius),
        only_with_capacity=only_open,
        limit=20,
    )

    mc1, mc2 = st.columns([1.45, 1.0])
    with mc1:
        render_leaflet_map(
            shelters=shelters_for_map(nearby),
            center=(u_lat, u_lon),
            user_location=(u_lat, u_lon),
            user_label=zone,
            radius_km=float(radius),
            height=410,
        )
    with mc2:
        if not nearby:
            st.warning("No matching shelters within this radius.")
        else:
            for s in nearby:
                st_lbl = shelter_status_label(s)
                st.markdown(
                    f"""
                    <div class="fl-card" style="padding:0.85rem 1rem;">
                        <div class="fl-card-title">{html.escape(s['name'])} {status_pill(st_lbl)}</div>
                        <div class="fl-card-meta">📍 {s['distance_km']} km • {html.escape(s['address'])}</div>
                        <div style="font-size:0.85rem; color:#1E293B;">
                            <strong>{s['available_capacity']} / {s['total_capacity']}</strong> beds open &nbsp;|&nbsp;
                            📞 {html.escape(s.get('contact_number') or 'N/A')}
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

# ---------------- Tab 3: Track My Requests ----------------
with tab_track:
    if not user or not actor:
        st.info("Sign in on the **Home** page to view your submitted emergency requests.")
    else:
        st.subheader("Submitted Requests (Scoped by Role)")
        reqs = list_emergencies(actor=actor, recalculate_waiting_time=True, limit=50)
        if not reqs:
            st.info("No emergency requests found for your account yet.")
        else:
            for r in reqs:
                p_lbl = priority_label_from_score(int(r["priority_score"]))
                st_lbl = r["status"].replace("_", " ").title()
                with st.container(border=True):
                    st.markdown(
                        f"**{r['id']}** {status_pill(p_lbl)} {status_pill(st_lbl)} "
                        f"— Priority **{r['priority_score']}/100**",
                        unsafe_allow_html=True,
                    )
                    st.caption(
                        f"Severity: {r['severity']}/5 • People: {r['people_count']} • "
                        f"Coords: ({r['latitude']:.4f}, {r['longitude']:.4f}) • "
                        f"Assigned Volunteer: {r.get('assigned_volunteer_id') or 'Unassigned'}"
                    )
                    st.write(r["description"])
                    with st.expander("View Audit History"):
                        history = get_activity_history(r["id"], actor=actor)
                        for entry in history:
                            st.markdown(
                                f"- `{entry['created_at'][:19].replace('T', ' ')}` **{entry['action']}**: "
                                f"{entry['description']}"
                            )

render_footer()
