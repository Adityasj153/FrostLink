"""Volunteer Hub — Wired directly to backend volunteer & emergency services."""

from __future__ import annotations

import streamlit as st

from utils.backend_client import (
    DEFAULT_CENTER,
    LOCATION_PRESETS,
    emergencies_for_map,
    get_session_actor,
    get_shelters,
    get_volunteer_profile_for_user,
    get_volunteer_tasks,
    list_all_volunteers,
    priority_label_from_score,
    register_volunteer,
    shelters_for_map,
    update_emergency_status,
    update_volunteer_availability,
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
    page_title="Volunteer Hub • FrostLink",
    page_icon="🤝",
    layout="wide",
)

user = render_sidebar()
actor = get_session_actor()

render_page_header(
    "Volunteer Coordination Hub",
    "Manage availability, view assigned cold-wave missions, and update task status in the database.",
    badge="Connected to Backend",
)

if not user or not actor:
    st.info("Please **Sign In** on the **Home** page (`app.py`) with a **VOLUNTEER** or **ADMIN** account.")
    render_footer()
    st.stop()

if user["role"] == "CITIZEN":
    st.warning("This workspace is for Volunteers and Admins.")
    st.caption("Want to join as a volunteer? Register your volunteer profile below:")
    with st.form("upgrade_volunteer_form"):
        preset = st.selectbox("Base Area", list(LOCATION_PRESETS.keys()))
        skills_text = st.text_input("Skills (comma-separated)", value="first_aid, blanket_distribution")
        if st.form_submit_button("Register as Volunteer", type="primary"):
            lat, lon = LOCATION_PRESETS[preset]
            try:
                skills = [s.strip() for s in skills_text.split(",") if s.strip()]
                register_volunteer(user["id"], lat, lon, skills=skills, actor=actor)
                st.toast("Volunteer profile registered! Reloading...", icon="🎉")
                st.rerun()
            except (ValueError, LookupError, PermissionError) as exc:
                st.error(str(exc))
    render_footer()
    st.stop()

# Resolve volunteer profile (Admin can inspect any volunteer)
if user["role"] == "ADMIN":
    vols = list_all_volunteers()
    if not vols:
        st.warning("No volunteer profiles exist yet.")
        render_footer()
        st.stop()
    vol_map = {f"{v['full_name']} ({v['id']}) [{v['availability_status']}]": v for v in vols}
    pick = st.selectbox("Inspect Volunteer Profile (Admin View)", list(vol_map.keys()))
    vol = vol_map[pick]
else:
    vol = get_volunteer_profile_for_user(user["id"])
    if vol is None:
        st.info("No volunteer profile linked to your account yet. Complete onboarding below:")
        with st.form("onboard_vol_form"):
            preset = st.selectbox("Base Area", list(LOCATION_PRESETS.keys()))
            skills_text = st.text_input("Skills (comma-separated)", value="first_aid, blanket_distribution")
            if st.form_submit_button("Create Volunteer Profile", type="primary"):
                lat, lon = LOCATION_PRESETS[preset]
                try:
                    register_volunteer(
                        user["id"],
                        lat,
                        lon,
                        skills=[s.strip() for s in skills_text.split(",") if s.strip()],
                        actor=actor,
                    )
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))
        render_footer()
        st.stop()

# Availability control
c_a, c_b = st.columns([1.2, 1.0])
with c_a:
    st.markdown(f"**Volunteer ID:** `{vol['id']}` &nbsp;|&nbsp; **Skills:** {', '.join(vol['skills']) or 'General'}")
with c_b:
    avail_opts = ["AVAILABLE", "BUSY", "OFFLINE"]
    curr = vol["availability_status"]
    new_avail = st.radio(
        "Availability Status",
        avail_opts,
        index=avail_opts.index(curr) if curr in avail_opts else 0,
        horizontal=True,
        key=f"vol_av_{vol['id']}",
    )
    if new_avail != curr:
        try:
            update_volunteer_availability(vol["id"], new_avail, actor=actor)
            st.toast(f"Updated availability to {new_avail}.", icon="✅")
            st.rerun()
        except Exception as exc:
            st.error(str(exc))

include_resolved = st.checkbox("Include resolved / cancelled tasks", value=False)
tasks = get_volunteer_tasks(vol["id"], actor=actor, include_resolved=include_resolved)
active_tasks = [t for t in tasks if t["status"] in {"ASSIGNED", "IN_PROGRESS"}]

k1, k2, k3 = st.columns(3)
with k1:
    render_kpi("Availability", vol["availability_status"], f"ID: {vol['id']}", accent="#16A34A")
with k2:
    render_kpi("Active Tasks", len(active_tasks), "Assigned / In Progress", accent="#0284C7")
with k3:
    render_kpi("DB Task Counter", vol["active_task_count"], "Tracked atomically", accent="#64748B")

tab_tasks, tab_map = st.tabs(["📋 My Assigned Missions", "🗺️ Mission Map"])

with tab_tasks:
    if not tasks:
        st.info("No assigned missions found.")
    else:
        for req in tasks:
            p_lbl = priority_label_from_score(int(req["priority_score"]))
            st_lbl = req["status"].replace("_", " ").title()
            with st.container(border=True):
                left, right = st.columns([2.2, 1.0])
                with left:
                    st.markdown(
                        f"**{req['id']}** {status_pill(p_lbl)} {status_pill(st_lbl)} "
                        f"— Score **{req['priority_score']}/100**",
                        unsafe_allow_html=True,
                    )
                    st.caption(
                        f"Severity: {req['severity']}/5 • People: {req['people_count']} • "
                        f"Coords: ({req['latitude']:.4f}, {req['longitude']:.4f})"
                    )
                    st.write(req["description"])
                with right:
                    allowed = (
                        ["IN_PROGRESS", "RESOLVED"]
                        if req["status"] == "ASSIGNED"
                        else ["RESOLVED"]
                        if req["status"] == "IN_PROGRESS"
                        else []
                    )
                    if allowed:
                        next_st = st.selectbox("Transition To", allowed, key=f"v_st_{req['id']}")
                        note = st.text_input("Progress Note", placeholder="Optional note", key=f"v_note_{req['id']}")
                        if st.button("Update Status", type="primary", use_container_width=True, key=f"v_btn_{req['id']}"):
                            try:
                                update_emergency_status(req["id"], next_st, actor=actor, note=note)
                                st.toast(f"Task {req['id']} updated to {next_st}.", icon="✅")
                                st.rerun()
                            except Exception as exc:
                                st.error(str(exc))
                    else:
                        st.caption("No further transitions available.")

with tab_map:
    render_leaflet_map(
        shelters=shelters_for_map(get_shelters(active_only=True)),
        requests=emergencies_for_map(active_tasks),
        center=(float(vol["latitude"]), float(vol["longitude"])) if vol.get("latitude") is not None else DEFAULT_CENTER,
        user_location=(float(vol["latitude"]), float(vol["longitude"])) if vol.get("latitude") is not None else None,
        user_label=f"Volunteer {vol['id']}",
        height=440,
    )

render_footer()
