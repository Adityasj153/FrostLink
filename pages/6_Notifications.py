"""In-App Notifications Inbox — Persistent alerts visible inside FrostLink UI."""

from __future__ import annotations

import html

import streamlit as st

from utils.backend_client import (
    get_unread_notification_count,
    list_notifications_for_user,
    mark_all_notifications_read,
    mark_notification_read,
)
from utils.ui import (
    render_footer,
    render_kpi,
    render_page_header,
    render_sidebar,
    status_pill,
)

user = render_sidebar()

render_page_header(
    "In-App Notifications",
    "Real-time alerts saved in the FrostLink database for emergency submissions, assignments, and status updates.",
    badge="Inbox",
)

if not user:
    st.info("Please sign in on the **Home** page to view your notifications.")
    render_footer()
    st.stop()

unread_count = get_unread_notification_count(user["id"])
all_items = list_notifications_for_user(user["id"], unread_only=False, limit=100)

k1, k2 = st.columns(2)
with k1:
    render_kpi("Unread Alerts", unread_count, "Needs your attention", accent="#DC2626" if unread_count else "#16A34A")
with k2:
    render_kpi("Total Alerts", len(all_items), "Latest 100 saved in database", accent="#0284C7")

st.write("")
c_filter, c_mark = st.columns([1.4, 1.0])
with c_filter:
    unread_only = st.toggle("Show unread only", value=False, key="notif_unread_only")
with c_mark:
    if st.button(
        "Mark All as Read",
        type="primary",
        use_container_width=True,
        disabled=(unread_count == 0),
        key="notif_mark_all",
    ):
        updated = mark_all_notifications_read(user["id"])
        st.toast(f"Marked {updated} notification(s) as read.", icon="✅")
        st.rerun()

visible = [n for n in all_items if (not unread_only or not n["is_read"])]

if not visible:
    st.success("No unread notifications — you're all caught up!" if unread_only else "No notifications yet.")
else:
    for item in visible:
        lvl = item["level"].upper()
        tone = "red" if lvl == "CRITICAL" else "amber" if lvl == "WARNING" else "blue"
        border_color = "#DC2626" if lvl == "CRITICAL" else "#D97706" if lvl == "WARNING" else "#0284C7"
        bg_color = "#FFFFFF" if item["is_read"] else "#F0F9FF"
        read_badge = status_pill("Read", "slate") if item["is_read"] else status_pill("Unread", "green")
        req_txt = f" • Request: `{item['request_id']}`" if item.get("request_id") else ""
        ts = str(item.get("created_at", ""))[:19].replace("T", " ")

        with st.container(border=True):
            col_l, col_r = st.columns([3.0, 0.85])
            with col_l:
                st.markdown(
                    f"""
                    <div style="border-left:4px solid {border_color};background:{bg_color};padding:0.35rem 0.75rem;border-radius:6px;">
                        <div style="font-weight:700;color:#0F172A;font-size:0.98rem;">
                            {html.escape(item['title'])} {status_pill(lvl, tone)} {read_badge}
                        </div>
                        <div style="font-size:0.88rem;color:#334155;margin:0.25rem 0;">
                            {html.escape(item['message'])}
                        </div>
                        <div style="font-size:0.78rem;color:#64748B;">
                            {html.escape(ts)} UTC{html.escape(req_txt).replace('`', '')}
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            with col_r:
                if not item["is_read"]:
                    if st.button("Mark Read", key=f"read_{item['id']}", use_container_width=True):
                        mark_notification_read(item["id"], user["id"])
                        st.rerun()

render_footer()
