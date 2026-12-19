"""Admin / NGO Command Center — Triage, dispatch, relief inventory, logs, and analytics."""

from __future__ import annotations

import html

import altair as alt
import pandas as pd
import streamlit as st

from utils.frontend_data import (
    PRIORITY_LEVELS,
    REQUEST_STATUSES,
    RESOURCE_TYPES,
    add_resource,
    assign_volunteer_to_request,
    ensure_data_initialized,
    get_backend_integration_status,
    get_notification_logs,
    get_requests,
    get_resources,
    get_shelters,
    get_volunteer_name,
    get_volunteers,
    log_notification,
    update_request_status,
    update_resource_quantity,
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
    page_title="Admin Command • FrostLink",
    page_icon="🛡️",
    layout="wide",
)

ensure_data_initialized()
active_role = render_sidebar()
render_page_header(
    "Admin & NGO Command Center",
    "Triage incoming emergencies, dispatch volunteers, track relief inventory, and review notification logs.",
    badge="Coordinator View",
)
render_demo_banner()

if active_role != "Admin / NGO":
    st.info(
        "Tip: You are currently viewing as **"
        + active_role
        + "**. In production, Admin/NGO routes will enforce backend role-based access control."
    )

requests = get_requests()
volunteers = get_volunteers()
shelters = get_shelters()
resources = get_resources()
notifications = get_notification_logs()

shelter_name_map = {s["shelter_id"]: s["name"] for s in shelters}

pending_count = sum(1 for r in requests if r["status"] == "Pending")
critical_open = sum(1 for r in requests if r["priority"] == "Critical" and r["status"] != "Resolved" and r["status"] != "Cancelled")
low_stock = [r for r in resources if r["quantity"] <= r["threshold"]]
avail_vols = sum(1 for v in volunteers if v["availability"] == "Available")

k1, k2, k3, k4 = st.columns(4)
with k1:
    render_kpi("Pending Triage", pending_count, "Awaiting assignment", accent="#D97706")
with k2:
    render_kpi("Critical Active", critical_open, "Urgent cold-wave incidents", accent="#DC2626")
with k3:
    render_kpi("Volunteers Available", f"{avail_vols} / {len(volunteers)}", "On standby right now", accent="#16A34A")
with k4:
    render_kpi("Low-Stock Alerts", len(low_stock), "Items at or below threshold", accent="#0284C7")

st.write("")
tab_triage, tab_resources, tab_logs, tab_analytics = st.tabs(
    ["🚨 Triage & Dispatch", "📦 Relief Inventory", "📩 Notification Logs", "📊 Analytics & Status"]
)

# ---------------- Tab 1: Triage & Dispatch ----------------
with tab_triage:
    fc1, fc2 = st.columns(2)
    with fc1:
        status_filter = st.multiselect("Filter Status", REQUEST_STATUSES, default=["Pending", "Assigned", "In Progress"])
    with fc2:
        priority_filter = st.multiselect("Filter Priority", PRIORITY_LEVELS, default=PRIORITY_LEVELS)

    filtered_reqs = [
        r for r in requests if r["status"] in status_filter and r["priority"] in priority_filter
    ]

    if not filtered_reqs:
        st.info("No emergency requests match the current filters.")
    else:
        vol_options = {
            f"{v['name']} [{v['availability']}] — {v['service_area']}": v["volunteer_id"]
            for v in volunteers
        }
        for r in filtered_reqs:
            with st.container(border=True):
                c_left, c_mid, c_right = st.columns([2.0, 1.35, 1.0])
                with c_left:
                    st.markdown(
                        f"**#{r['request_id']} — {html.escape(r['category'])}** "
                        f"{status_pill(r['priority'])} {status_pill(r['status'])}",
                        unsafe_allow_html=True,
                    )
                    st.caption(
                        f"{r['requester_name']} ({r['requester_phone']}) • "
                        f"{r['location_label']} • People: {r['people_count']} • {r['created_at']}"
                    )
                    st.write(r["description"])
                    st.caption(f"Current Assignee: **{get_volunteer_name(r['assigned_volunteer_id'])}**")

                with c_mid:
                    sel_vol_label = st.selectbox(
                        "Assign Volunteer",
                        list(vol_options.keys()),
                        key=f"adm_vol_{r['request_id']}",
                    )
                    channel = st.radio(
                        "Alert Channel",
                        ["SMS", "WhatsApp"],
                        horizontal=True,
                        key=f"adm_ch_{r['request_id']}",
                        help="WhatsApp requires approved Twilio sender & recipient consent in production.",
                    )
                    if st.button("Dispatch & Notify", key=f"adm_assign_{r['request_id']}", use_container_width=True):
                        assign_volunteer_to_request(r["request_id"], vol_options[sel_vol_label], channel=channel)
                        st.toast(f"Assigned request #{r['request_id']} and logged {channel} alert.", icon="🚀")
                        st.rerun()

                with c_right:
                    curr_idx = REQUEST_STATUSES.index(r["status"]) if r["status"] in REQUEST_STATUSES else 0
                    new_status = st.selectbox(
                        "Override Status",
                        REQUEST_STATUSES,
                        index=curr_idx,
                        key=f"adm_st_{r['request_id']}",
                    )
                    if st.button(
                        "Update Status",
                        key=f"adm_save_st_{r['request_id']}",
                        use_container_width=True,
                        disabled=(new_status == r["status"]),
                    ):
                        update_request_status(r["request_id"], new_status)
                        st.toast(f"Request #{r['request_id']} marked {new_status}.", icon="✅")
                        st.rerun()

# ---------------- Tab 2: Relief Inventory ----------------
with tab_resources:
    if low_stock:
        st.warning(
            f"**{len(low_stock)} item(s) at or below restock threshold:** "
            + ", ".join(
                f"{item['resource_type']} ({shelter_name_map.get(item['shelter_id'], 'Shelter #' + str(item['shelter_id']))})"
                for item in low_stock
            )
        )

    res_df = pd.DataFrame(
        [
            {
                "ID": item["resource_id"],
                "Shelter": shelter_name_map.get(item["shelter_id"], f"Shelter #{item['shelter_id']}"),
                "Organization": item["organization"],
                "Type": item["resource_type"],
                "Quantity": item["quantity"],
                "Unit": item["unit"],
                "Threshold": item["threshold"],
                "State": "Low Stock" if item["quantity"] <= item["threshold"] else "Healthy",
                "Last Updated": item["last_updated"],
            }
            for item in resources
        ]
    )
    st.dataframe(res_df, use_container_width=True, hide_index=True)

    ec1, ec2 = st.columns(2)
    with ec1:
        st.subheader("Update Stock Quantity")
        with st.form("update_resource_form"):
            item_labels = {
                f"#{r['resource_id']} {r['resource_type']} — {shelter_name_map.get(r['shelter_id'], '')} ({r['quantity']} {r['unit']})": r["resource_id"]
                for r in resources
            }
            picked = st.selectbox("Select Inventory Record", list(item_labels.keys()))
            new_qty = st.number_input("New Quantity", min_value=0, max_value=10000, value=50, step=5)
            if st.form_submit_button("Save Quantity", type="primary", use_container_width=True):
                update_resource_quantity(item_labels[picked], int(new_qty))
                st.toast("Inventory quantity updated.", icon="📦")
                st.rerun()

    with ec2:
        st.subheader("Add Relief Supply Entry")
        with st.form("add_resource_form"):
            shelter_opts = {s["name"]: s["shelter_id"] for s in shelters}
            s_pick = st.selectbox("Shelter", list(shelter_opts.keys()))
            org_name = st.text_input("Organization / NGO", value="FrostLink Relief Desk")
            rc1, rc2 = st.columns(2)
            with rc1:
                r_type = st.selectbox("Resource Type", RESOURCE_TYPES)
                qty = st.number_input("Initial Quantity", min_value=0, max_value=5000, value=40)
            with rc2:
                unit = st.text_input("Unit", value="pcs")
                thresh = st.number_input("Low-Stock Threshold", min_value=1, max_value=1000, value=20)
            if st.form_submit_button("Add Resource Record", use_container_width=True):
                add_resource(shelter_opts[s_pick], org_name, r_type, int(qty), unit, int(thresh))
                st.toast(f"Added {r_type} at {s_pick}.", icon="✅")
                st.rerun()

# ---------------- Tab 3: Notification Logs ----------------
with tab_logs:
    nl_col, send_col = st.columns([1.65, 1.0])
    with nl_col:
        st.subheader("Recent Twilio Notification Logs (Simulated)")
        log_df = pd.DataFrame(notifications)
        if not log_df.empty:
            st.dataframe(
                log_df[["notification_id", "created_at", "channel", "purpose", "recipient", "provider_status", "message_preview"]],
                use_container_width=True,
                hide_index=True,
            )
    with send_col:
        st.subheader("Send Test Alert (Simulated)")
        with st.form("manual_alert_form"):
            recipient = st.text_input("Recipient Phone / Name", placeholder="+91-98200-40101 (Aarav)")
            channel = st.selectbox("Channel", ["SMS", "WhatsApp"])
            purpose = st.selectbox("Purpose", ["Weather Advisory", "Volunteer Assignment", "Shelter Update", "Test Ping"])
            message = st.text_area(
                "Message Content",
                value="FrostLink Cold-Wave Advisory: Night temperatures dropping sharply. Please verify shelter readiness.",
                height=100,
            )
            if st.form_submit_button("Queue Simulated Notification", type="primary", use_container_width=True):
                if len(recipient.strip()) < 3 or len(message.strip()) < 5:
                    st.error("Provide both a recipient and message content.")
                else:
                    log_notification(recipient.strip(), channel, purpose, message.strip(), provider_status="Simulated")
                    st.toast(f"Simulated {channel} logged.", icon="📩")
                    st.rerun()

# ---------------- Tab 4: Analytics & Backend Status ----------------
with tab_analytics:
    req_df = pd.DataFrame(requests)
    ac1, ac2 = st.columns(2)
    with ac1:
        st.subheader("Requests by Category")
        if not req_df.empty:
            cat_chart = (
                alt.Chart(req_df)
                .mark_bar(cornerRadiusTopLeft=6, cornerRadiusTopRight=6, color="#0284C7")
                .encode(
                    x=alt.X("category:N", title="Category", sort="-y", axis=alt.Axis(labelAngle=-20)),
                    y=alt.Y("count():Q", title="Requests"),
                    tooltip=["category:N", "count():Q"],
                )
                .properties(height=280)
            )
            st.altair_chart(cat_chart, use_container_width=True)

    with ac2:
        st.subheader("Requests by Priority & Status")
        if not req_df.empty:
            pr_chart = (
                alt.Chart(req_df)
                .mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
                .encode(
                    x=alt.X("priority:N", title="Priority", sort=PRIORITY_LEVELS),
                    y=alt.Y("count():Q", title="Requests"),
                    color=alt.Color("status:N", title="Status"),
                    tooltip=["priority:N", "status:N", "count():Q"],
                )
                .properties(height=280)
            )
            st.altair_chart(pr_chart, use_container_width=True)

    st.subheader("Volunteer Roster & Workload")
    vol_df = pd.DataFrame(
        [
            {
                "Name": v["name"],
                "Area": v["service_area"],
                "Availability": v["availability"],
                "Active Tasks": v["active_tasks"],
                "Skills": ", ".join(v["skills"]),
                "Phone": v["phone"],
            }
            for v in volunteers
        ]
    )
    st.dataframe(vol_df, use_container_width=True, hide_index=True)

    st.subheader("Backend Service Readiness")
    status_map = get_backend_integration_status()
    st.dataframe(
        pd.DataFrame(
            [
                {"Module": k, "Status": "Implemented" if v else "Pending (Demo Adapter Active)"}
                for k, v in status_map.items()
            ]
        ),
        use_container_width=True,
        hide_index=True,
    )

render_footer()
