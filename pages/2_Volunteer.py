"""Volunteer Dashboard — Availability, assigned missions, open requests, and alerts."""

from __future__ import annotations

import html

import streamlit as st

from utils.frontend_data import (
    ASSIGNMENT_STATUSES,
    AVAILABILITY_OPTIONS,
    assign_volunteer_to_request,
    ensure_data_initialized,
    get_assignments,
    get_notification_logs,
    get_requests,
    get_shelters,
    get_volunteers,
    update_assignment_status,
    update_volunteer_availability,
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
    page_title="Volunteer Hub • FrostLink",
    page_icon="🤝",
    layout="wide",
)

ensure_data_initialized()
render_sidebar()
render_page_header(
    "Volunteer Coordination Hub",
    "Manage your availability, execute assigned cold-wave missions, and pick up pending community requests.",
    badge="Responder View",
)
render_demo_banner()

volunteers = get_volunteers()
vol_labels = {f"{v['name']} ({v['service_area']})": v for v in volunteers}

top_l, top_r = st.columns([1.4, 1.0])
with top_l:
    selected_label = st.selectbox("Select Active Volunteer Profile (Demo)", list(vol_labels.keys()))
    vol = vol_labels[selected_label]
with top_r:
    curr_avail = vol["availability"]
    new_avail = st.radio(
        "My Availability Status",
        AVAILABILITY_OPTIONS,
        index=AVAILABILITY_OPTIONS.index(curr_avail) if curr_avail in AVAILABILITY_OPTIONS else 0,
        horizontal=True,
        key=f"vol_avail_{vol['volunteer_id']}",
    )
    if new_avail != curr_avail:
        update_volunteer_availability(vol["volunteer_id"], new_avail)
        st.toast(f"Availability updated to {new_avail}.", icon="✅")
        st.rerun()

assignments = get_assignments()
requests_by_id = {r["request_id"]: r for r in get_requests()}
my_assignments = [a for a in assignments if a["volunteer_id"] == vol["volunteer_id"]]
my_open = [a for a in my_assignments if a["assignment_status"] != "Completed"]
my_completed = [a for a in my_assignments if a["assignment_status"] == "Completed"]
unassigned_pending = [
    r for r in get_requests() if r["status"] == "Pending" and r["assigned_volunteer_id"] is None
]

k1, k2, k3, k4 = st.columns(4)
with k1:
    render_kpi("Availability", vol["availability"], vol["service_area"], accent="#16A34A")
with k2:
    render_kpi("Active Missions", len(my_open), "Assigned / Accepted / En Route", accent="#0284C7")
with k3:
    render_kpi("Completed Tasks", len(my_completed), "This session", accent="#64748B")
with k4:
    render_kpi("Unassigned Pool", len(unassigned_pending), "Pending requests needing help", accent="#EA580C")

st.write("")
tab_missions, tab_pool, tab_map, tab_alerts = st.tabs(
    ["📋 My Assigned Missions", "🆘 Open Pending Requests", "🗺️ Mission Map", "📩 My Alerts"]
)

with tab_missions:
    if not my_assignments:
        st.info("You have no assigned missions yet. Visit 'Open Pending Requests' to claim one.")
    else:
        for a in my_assignments:
            req = requests_by_id.get(a["request_id"])
            if not req:
                continue
            with st.container(border=True):
                c_info, c_action = st.columns([2.2, 1.0])
                with c_info:
                    st.markdown(
                        f"**Assignment #{a['assignment_id']} → Request #{req['request_id']} ({html.escape(req['category'])})** "
                        f"{status_pill(req['priority'])} {status_pill(a['assignment_status'])}",
                        unsafe_allow_html=True,
                    )
                    st.caption(
                        f"Requester: {req['requester_name']} ({req['requester_phone']}) • "
                        f"People: {req['people_count']} • Area: {req['location_label']}"
                    )
                    st.write(req["description"])
                    st.caption(f"Assigned: {a['assigned_at']} | Last updated: {a['updated_at']}")
                with c_action:
                    curr_idx = (
                        ASSIGNMENT_STATUSES.index(a["assignment_status"])
                        if a["assignment_status"] in ASSIGNMENT_STATUSES
                        else 0
                    )
                    next_status = st.selectbox(
                        "Update Progress",
                        ASSIGNMENT_STATUSES,
                        index=curr_idx,
                        key=f"asg_status_{a['assignment_id']}",
                    )
                    if st.button(
                        "Save Status",
                        key=f"save_asg_{a['assignment_id']}",
                        use_container_width=True,
                        disabled=(next_status == a["assignment_status"]),
                    ):
                        update_assignment_status(a["assignment_id"], next_status)
                        st.toast(
                            f"Mission #{a['assignment_id']} updated to {next_status} (SMS logged).",
                            icon="📩",
                        )
                        st.rerun()

with tab_pool:
    st.caption(
        "Unassigned pending community requests. Volunteers with skills matching the request can self-claim."
    )
    st.markdown(f"**Your skills:** {', '.join(vol['skills'])}")
    if not unassigned_pending:
        st.success("All pending requests are currently assigned!")
    else:
        for req in unassigned_pending:
            with st.container(border=True):
                left, right = st.columns([2.4, 0.9])
                with left:
                    st.markdown(
                        f"**Request #{req['request_id']} — {html.escape(req['category'])}** "
                        f"{status_pill(req['priority'])} {status_pill(req['status'])}",
                        unsafe_allow_html=True,
                    )
                    st.caption(
                        f"Area: {req['location_label']} • People: {req['people_count']} • Created: {req['created_at']}"
                    )
                    st.write(req["description"])
                with right:
                    if st.button(
                        "Accept Request",
                        key=f"claim_{req['request_id']}",
                        type="primary",
                        use_container_width=True,
                    ):
                        assign_volunteer_to_request(req["request_id"], vol["volunteer_id"], channel="SMS")
                        st.toast(
                            f"Accepted request #{req['request_id']}! Confirmation SMS logged.",
                            icon="🤝",
                        )
                        st.rerun()

with tab_map:
    mission_reqs = [requests_by_id[a["request_id"]] for a in my_open if a["request_id"] in requests_by_id]
    render_leaflet_map(
        shelters=get_shelters(),
        requests=mission_reqs or unassigned_pending,
        height=440,
    )
    st.caption(
        "Displays nearby shelters along with your active mission markers "
        "(or open pending requests if you have no active tasks)."
    )

with tab_alerts:
    st.caption("Simulated Twilio SMS / WhatsApp alerts addressed to this volunteer.")
    logs = [
        n
        for n in get_notification_logs()
        if vol["name"].lower() in n["recipient"].lower() or vol["phone"] in n["recipient"]
    ]
    if not logs:
        st.info("No alerts logged for this volunteer yet.")
    else:
        for log in logs:
            st.markdown(
                f"""
                <div class="fl-card" style="padding:0.85rem 1rem;">
                    <div class="fl-card-title">
                        {html.escape(log['purpose'])} {status_pill(log['channel'], 'blue')} {status_pill(log['provider_status'])}
                    </div>
                    <div class="fl-card-meta">To: {html.escape(log['recipient'])} • {html.escape(log['created_at'])}</div>
                    <div style="font-size:0.88rem; color:#1E293B;">{html.escape(log['message_preview'])}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

render_footer()
