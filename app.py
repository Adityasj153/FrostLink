"""FrostLink — Integrated Streamlit Entrypoint (Backend Services + ML + Leaflet)."""

from __future__ import annotations

import streamlit as st

from utils.backend_client import (
    AuthenticationError,
    bootstrap_database,
    db_health,
    emergencies_for_map,
    get_dashboard_analytics,
    get_session_actor,
    get_shelters,
    get_weather_risk,
    list_emergencies,
    login_user,
    shelters_for_map,
    signup_user,
)
from utils.maps import render_leaflet_map
from utils.ui import (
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


def render_home() -> None:
    bootstrap_database()
    user = render_sidebar()
    health = db_health()

    render_hero(
        title="FrostLink Emergency Response Platform",
        subtitle=(
            "Full-stack cold-wave response connected to the SQLAlchemy/PostgreSQL backend, "
            "Argon2id role-based authentication, Leaflet/OpenStreetMap mapping, and trained ML risk inference."
        ),
        tag=(
            f"Live Backend ({str(health.get('dialect', 'db')).upper()}) • "
            f"{'Signed in: ' + user['role'] if user else 'Sign in below'}"
        ),
    )

    analytics = get_dashboard_analytics()
    em_stats = analytics["emergencies"]
    vol_stats = analytics["volunteers"]
    sh_stats = analytics["shelters"]
    shortages = analytics["shortages"]

    weather_res = get_weather_risk(28.6139, 77.2090, allow_simulated_fallback=True)
    obs = weather_res["observation"]
    risk = weather_res["risk"]

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        render_kpi(
            "Available Shelter Beds",
            sh_stats["available_capacity"],
            f"{sh_stats['available_capacity']} / {sh_stats['total_capacity']} open ({sh_stats['active_shelters']} shelters)",
            accent="#16A34A",
        )
    with k2:
        active_count = em_stats["pending"] + em_stats["assigned"] + em_stats["in_progress"]
        render_kpi(
            "Active Emergencies",
            active_count,
            f"{em_stats['pending']} pending • {em_stats['in_progress']} in progress",
            accent="#DC2626",
        )
    with k3:
        render_kpi(
            "Available Volunteers",
            f"{vol_stats['available']} / {vol_stats['total']}",
            f"{vol_stats['active_tasks']} active task(s) assigned",
            accent="#0284C7",
        )
    with k4:
        conf_txt = f" • conf {risk['confidence']:.0%}" if risk.get("confidence") is not None else ""
        render_kpi(
            "Cold-Wave Risk",
            risk["risk_level"],
            f"{obs['temperature_c']}°C ({obs['data_source']}){conf_txt}",
            accent="#D97706",
        )

    st.write("")

    auth_col, map_col = st.columns([1.05, 1.55])

    with auth_col:
        if user:
            st.subheader("Your Workspace")
            st.success(f"Signed in as **{user['full_name']}** (`{user['role']}`)")
            if st.button("🆘 Open Citizen Portal", use_container_width=True, key="go_cit"):
                st.switch_page(citizen_page)
            if st.button("🤝 Open Volunteer Hub", use_container_width=True, key="go_vol"):
                st.switch_page(volunteer_page)
            if st.button("🛡️ Open Admin Command", use_container_width=True, key="go_adm"):
                st.switch_page(admin_page)
            if st.button("🛏️ Shelter Directory & Map", use_container_width=True, key="go_sh"):
                st.switch_page(shelters_page)
            if st.button("🌡️ Weather & ML Risk", use_container_width=True, key="go_wx"):
                st.switch_page(weather_page)
            if st.button("🔔 Notifications Inbox", use_container_width=True, key="go_ntf"):
                st.switch_page(notifications_page)
        else:
            st.subheader("Sign In or Create Account")
            tab_login, tab_reg = st.tabs(["Sign In", "Register"])
            with tab_login:
                with st.form("login_form"):
                    email = st.text_input("Email", placeholder="admin@frostlink.local")
                    password = st.text_input("Password", type="password", placeholder="Enter password")
                    if st.form_submit_button("Sign In", type="primary", use_container_width=True):
                        try:
                            logged = login_user(email, password)
                            st.toast(f"Welcome back, {logged['full_name']}!", icon="✅")
                            st.rerun()
                        except (AuthenticationError, ValueError) as exc:
                            st.error(str(exc))

            with tab_reg:
                with st.form("register_form"):
                    full_name = st.text_input("Full Name", placeholder="e.g., Arjun Verma")
                    reg_email = st.text_input("Email", key="reg_email", placeholder="you@example.com")
                    reg_phone = st.text_input("Phone (optional)", placeholder="+9198XXXXXXXX")
                    reg_role = st.selectbox("Account Role", ["CITIZEN", "VOLUNTEER"])
                    reg_password = st.text_input("Password (8+ chars, mixed case & digit/symbol)", type="password", key="reg_pw")
                    if st.form_submit_button("Create Account", type="primary", use_container_width=True):
                        try:
                            created = signup_user(full_name, reg_email, reg_password, role=reg_role, phone=reg_phone)
                            st.toast(f"Account created for {created['full_name']}!", icon="🎉")
                            st.rerun()
                        except (AuthenticationError, ValueError) as exc:
                            st.error(str(exc))

        if shortages:
            st.warning(f"**{len(shortages)} inventory shortage(s)** below threshold.")

    with map_col:
        st.subheader("Live Operations Map (Leaflet + OpenStreetMap)")
        actor = get_session_actor()
        show_s = st.toggle("Show Shelters", value=True, key="home_s")
        show_e = st.toggle("Show Active Emergencies", value=bool(actor), key="home_e", disabled=(actor is None))
        if actor is None:
            st.caption("Sign in to view role-scoped emergency locations on the map.")
        shelters = get_shelters(active_only=True) if show_s else []
        active_em = (
            [
                e
                for e in list_emergencies(actor=actor, recalculate_waiting_time=True, limit=100)
                if e["status"] in {"PENDING", "ASSIGNED", "IN_PROGRESS"}
            ]
            if (show_e and actor is not None)
            else []
        )
        render_leaflet_map(
            shelters=shelters_for_map(shelters),
            requests=emergencies_for_map(active_em),
            height=430,
        )

    render_footer()


home_page = st.Page(render_home, title="Home", icon="🏠", default=True)
citizen_page = st.Page("pages/1_Citizen.py", title="Citizen", icon="🆘")
volunteer_page = st.Page("pages/2_Volunteer.py", title="Volunteer", icon="🤝")
admin_page = st.Page("pages/3_Admin.py", title="Admin", icon="🛡️")
shelters_page = st.Page("pages/4_Shelters.py", title="Shelters", icon="🛏️")
weather_page = st.Page("pages/5_Weather_Risk.py", title="Weather Risk", icon="🌡️")
notifications_page = st.Page("pages/6_Notifications.py", title="Notifications", icon="🔔")

pg = st.navigation(
    [
        home_page,
        citizen_page,
        volunteer_page,
        admin_page,
        shelters_page,
        weather_page,
        notifications_page,
    ]
)
pg.run()
