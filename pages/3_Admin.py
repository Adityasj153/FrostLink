"""Admin Command Center — Wired to backend triage, dispatch, inventory, and analytics."""

from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st

from utils.backend_client import (
    INVENTORY_TYPES,
    assign_volunteer,
    get_activity_history,
    get_dashboard_analytics,
    get_session_actor,
    get_shelter_inventory,
    get_shelters,
    identify_resource_shortages,
    list_all_volunteers,
    list_emergencies,
    priority_label_from_score,
    recommend_volunteers,
    update_emergency_status,
    upsert_inventory,
)
from utils.ui import (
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

user = render_sidebar()
actor = get_session_actor()

render_page_header(
    "Admin & NGO Command Center",
    "Triage emergencies, run volunteer matching, assign responders atomically, and monitor inventory shortages.",
    badge="Connected to Backend",
)

if not user or not actor:
    st.info("Please **Sign In** on the **Home** page (`app.py`) with an **ADMIN** account (`admin@frostlink.local`).")
    render_footer()
    st.stop()

if user["role"] != "ADMIN":
    st.error("Access denied — this page requires the **ADMIN** role (enforced by backend RBAC).")
    render_footer()
    st.stop()

analytics = get_dashboard_analytics()
em_stats = analytics["emergencies"]
vol_stats = analytics["volunteers"]
sh_stats = analytics["shelters"]
shortages = analytics["shortages"]

k1, k2, k3, k4 = st.columns(4)
with k1:
    render_kpi("Pending Triage", em_stats["pending"], f"{em_stats['total']} total requests", accent="#D97706")
with k2:
    render_kpi("In Progress", em_stats["in_progress"], f"{em_stats['assigned']} assigned", accent="#DC2626")
with k3:
    render_kpi("Available Volunteers", f"{vol_stats['available']} / {vol_stats['total']}", f"{vol_stats['active_tasks']} active tasks", accent="#16A34A")
with k4:
    render_kpi("Shortage Alerts", len(shortages), f"{sh_stats['occupancy_pct']}% shelter occupancy", accent="#0284C7")

tab_triage, tab_inv, tab_vols, tab_analytics = st.tabs(
    ["🚨 Triage & Dispatch", "📦 Relief Inventory", "🤝 Volunteer Roster", "📊 Analytics"]
)

# ---------------- Tab 1: Triage & Dispatch ----------------
with tab_triage:
    status_filter = st.selectbox(
        "Filter Status",
        ["ALL", "PENDING", "ASSIGNED", "IN_PROGRESS", "RESOLVED", "CANCELLED"],
        index=0,
    )
    emergencies = list_emergencies(
        actor=actor,
        status=None if status_filter == "ALL" else status_filter,
        recalculate_waiting_time=True,
        limit=100,
    )
    volunteers = list_all_volunteers()
    assignable_vols = [v for v in volunteers if v["availability_status"] != "OFFLINE"]

    if not emergencies:
        st.info("No emergency requests match the filter.")
    else:
        for req in emergencies:
            p_lbl = priority_label_from_score(int(req["priority_score"]))
            st_lbl = req["status"].replace("_", " ").title()
            with st.container(border=True):
                c_left, c_mid, c_right = st.columns([2.0, 1.35, 1.0])
                with c_left:
                    st.markdown(
                        f"**{req['id']}** {status_pill(p_lbl)} {status_pill(st_lbl)} "
                        f"— Score **{req['priority_score']}/100**",
                        unsafe_allow_html=True,
                    )
                    st.caption(
                        f"Severity: {req['severity']}/5 • People: {req['people_count']} • "
                        f"Vulnerable: {req['vulnerable_person']} • "
                        f"Coords: ({req['latitude']:.4f}, {req['longitude']:.4f})"
                    )
                    st.write(req["description"])
                    st.caption(f"Assigned Volunteer: `{req.get('assigned_volunteer_id') or 'Unassigned'}`")

                with c_mid:
                    if req["status"] == "PENDING" and assignable_vols:
                        if st.button("Suggest Best Match", key=f"rec_{req['id']}", use_container_width=True):
                            rec = recommend_volunteers(req["id"], actor=actor, top_k=3)
                            st.session_state[f"rec_out_{req['id']}"] = rec
                        if f"rec_out_{req['id']}" in st.session_state:
                            rec_list = st.session_state[f"rec_out_{req['id']}"].get("recommendations", [])
                            for rec_item in rec_list:
                                st.caption(
                                    f"• **{rec_item.get('volunteer_id')}** — "
                                    f"score {rec_item.get('match_score')}, {rec_item.get('distance_km')} km"
                                )
                        v_map = {
                            f"{v['full_name']} ({v['id']}) [{v['availability_status']}]": v["id"]
                            for v in assignable_vols
                        }
                        picked_vol = st.selectbox("Assign Volunteer", list(v_map.keys()), key=f"sel_v_{req['id']}")
                        if st.button("Assign & Notify (Twilio)", type="primary", key=f"asg_b_{req['id']}", use_container_width=True):
                            try:
                                assign_volunteer(req["id"], v_map[picked_vol], actor=actor, notify_volunteer=True)
                                st.toast(f"Assigned {v_map[picked_vol]} to {req['id']}.", icon="🚀")
                                st.rerun()
                            except Exception as exc:
                                st.error(str(exc))
                    elif req["status"] == "PENDING":
                        st.warning("No online volunteers available.")
                    else:
                        st.caption("Already assigned or closed.")

                with c_right:
                    transitions = {
                        "PENDING": ["CANCELLED"],
                        "ASSIGNED": ["IN_PROGRESS", "RESOLVED", "CANCELLED"],
                        "IN_PROGRESS": ["RESOLVED", "CANCELLED"],
                    }.get(req["status"], [])
                    if transitions:
                        next_st = st.selectbox("Change Status", transitions, key=f"adm_st_{req['id']}")
                        note = st.text_input("Note", placeholder="Audit note", key=f"adm_note_{req['id']}")
                        if st.button("Update Status", key=f"adm_up_{req['id']}", use_container_width=True):
                            try:
                                update_emergency_status(req["id"], next_st, actor=actor, note=note)
                                st.toast(f"{req['id']} → {next_st}", icon="✅")
                                st.rerun()
                            except Exception as exc:
                                st.error(str(exc))

                with st.expander("Audit History"):
                    for entry in get_activity_history(req["id"], actor=actor):
                        st.markdown(
                            f"- `{entry['created_at'][:19].replace('T', ' ')}` **{entry['action']}**: {entry['description']}"
                        )

# ---------------- Tab 2: Relief Inventory ----------------
with tab_inv:
    cur_shortages = identify_resource_shortages()
    if cur_shortages:
        st.warning(f"**{len(cur_shortages)} item(s) below threshold:**")
        st.dataframe(pd.DataFrame(cur_shortages), use_container_width=True, hide_index=True)
    else:
        st.success("All shelter inventory levels are healthy.")

    shelters = get_shelters(active_only=True)
    if shelters:
        sh_map = {f"{s['name']} ({s['id']})": s["id"] for s in shelters}
        chosen_sh = st.selectbox("Inspect Shelter Inventory", list(sh_map.keys()))
        inv_data = get_shelter_inventory(sh_map[chosen_sh])
        if inv_data["items"]:
            st.dataframe(pd.DataFrame(inv_data["items"]), use_container_width=True, hide_index=True)
        else:
            st.info("No inventory records yet for this shelter.")

        st.subheader("Add / Update Stock Quantity")
        with st.form("admin_upsert_inv"):
            ic1, ic2, ic3 = st.columns([1.4, 1.0, 0.8])
            with ic1:
                inv_sh = st.selectbox("Shelter", list(sh_map.keys()), key="inv_sh_pick")
            with ic2:
                item_type = st.selectbox("Item Type", INVENTORY_TYPES)
            with ic3:
                qty = st.number_input("Quantity", min_value=0, max_value=100000, value=50)
            if st.form_submit_button("Save Inventory", type="primary", use_container_width=True):
                try:
                    upsert_inventory(sh_map[inv_sh], item_type, int(qty), actor=actor)
                    st.toast("Inventory saved to database.", icon="📦")
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))

# ---------------- Tab 3: Volunteer Roster ----------------
with tab_vols:
    all_vols = list_all_volunteers()
    if all_vols:
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "ID": v["id"],
                        "Name": v["full_name"],
                        "Email": v["email"],
                        "Phone": v["phone"],
                        "Status": v["availability_status"],
                        "Active Tasks": v["active_task_count"],
                        "Skills": ", ".join(v["skills"]),
                        "Lat": v["latitude"],
                        "Lon": v["longitude"],
                    }
                    for v in all_vols
                ]
            ),
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.info("No registered volunteers yet.")

# ---------------- Tab 4: Analytics ----------------
with tab_analytics:
    status_df = pd.DataFrame(
        [
            {"Status": "Pending", "Count": em_stats["pending"]},
            {"Status": "Assigned", "Count": em_stats["assigned"]},
            {"Status": "In Progress", "Count": em_stats["in_progress"]},
            {"Status": "Resolved", "Count": em_stats["resolved"]},
            {"Status": "Cancelled", "Count": em_stats["cancelled"]},
        ]
    )
    chart = (
        alt.Chart(status_df)
        .mark_bar(cornerRadiusTopLeft=6, cornerRadiusTopRight=6, color="#0284C7")
        .encode(
            x=alt.X("Status:N", sort=None),
            y=alt.Y("Count:Q"),
            tooltip=["Status:N", "Count:Q"],
        )
        .properties(height=300, title="Emergencies by Status (Live Database)")
    )
    st.altair_chart(chart, use_container_width=True)

    avg_res = em_stats.get("average_resolution_minutes")
    st.metric(
        "Average Resolution Time",
        f"{avg_res:.1f} min" if avg_res is not None else "No resolved requests yet",
    )

render_footer()
