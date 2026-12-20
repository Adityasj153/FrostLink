"""Shared UI components, theme CSS, and sidebar helpers for FrostLink."""

from __future__ import annotations

import html
import streamlit as st

ROLE_OPTIONS = ["Citizen", "Volunteer", "Admin / NGO"]

FROSTLINK_CSS = """
<style>
    /* Global layout polish */
    .block-container {
        padding-top: 1.4rem;
        padding-bottom: 2.5rem;
        max-width: 1280px;
    }

    /* Sidebar polish */
    section[data-testid="stSidebar"] {
        background: linear-gradient(180deg, #0B192C 0%, #102A43 60%, #143652 100%);
        color: #E2E8F0;
    }
    section[data-testid="stSidebar"] * {
        color: #E2E8F0;
    }
    section[data-testid="stSidebar"] .stSelectbox div[data-baseweb="select"] > div {
        background-color: rgba(255, 255, 255, 0.10);
        border: 1px solid rgba(148, 163, 184, 0.35);
        color: #FFFFFF;
    }
    section[data-testid="stSidebar"] hr {
        border-color: rgba(148, 163, 184, 0.25);
    }
    section[data-testid="stSidebar"] button {
        background-color: rgba(255, 255, 255, 0.12) !important;
        border: 1px solid rgba(148, 163, 184, 0.40) !important;
        color: #FFFFFF !important;
    }
    section[data-testid="stSidebar"] button:hover {
        background-color: rgba(56, 189, 248, 0.25) !important;
        border-color: #38BDF8 !important;
    }
    section[data-testid="stSidebar"] code {
        background-color: rgba(255, 255, 255, 0.14) !important;
        color: #BAE6FD !important;
    }

    /* Brand mark in sidebar */
    .fl-brand {
        display: flex;
        align-items: center;
        gap: 0.6rem;
        padding: 0.4rem 0 0.9rem 0;
        border-bottom: 1px solid rgba(148, 163, 184, 0.22);
        margin-bottom: 0.85rem;
    }
    .fl-brand-icon {
        font-size: 1.7rem;
        line-height: 1;
        background: rgba(56, 189, 248, 0.20);
        border: 1px solid rgba(56, 189, 248, 0.45);
        border-radius: 12px;
        padding: 0.42rem 0.5rem;
    }
    .fl-brand-title {
        font-size: 1.2rem;
        font-weight: 800;
        letter-spacing: -0.02em;
        color: #FFFFFF !important;
        line-height: 1.1;
    }
    .fl-brand-sub {
        font-size: 0.72rem;
        color: #93C5FD !important;
        margin-top: 0.12rem;
    }

    /* Hero header */
    .fl-hero {
        background: linear-gradient(125deg, #0C2340 0%, #0369A1 62%, #0EA5E9 100%);
        color: #FFFFFF;
        padding: 1.75rem 2rem;
        border-radius: 16px;
        margin-bottom: 1.25rem;
        box-shadow: 0 10px 28px rgba(12, 35, 64, 0.16);
        position: relative;
        overflow: hidden;
    }
    .fl-hero h1 {
        color: #FFFFFF;
        font-size: 2rem;
        font-weight: 800;
        margin: 0 0 0.35rem 0;
        letter-spacing: -0.025em;
    }
    .fl-hero p {
        color: #E0F2FE;
        font-size: 0.98rem;
        margin: 0;
        max-width: 780px;
        line-height: 1.5;
    }
    .fl-hero-tag {
        display: inline-block;
        background: rgba(255, 255, 255, 0.16);
        border: 1px solid rgba(255, 255, 255, 0.30);
        color: #F0F9FF;
        font-size: 0.73rem;
        font-weight: 600;
        padding: 0.22rem 0.65rem;
        border-radius: 999px;
        margin-bottom: 0.65rem;
        letter-spacing: 0.04em;
        text-transform: uppercase;
    }

    /* Compact page header */
    .fl-page-header {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-left: 5px solid #0284C7;
        border-radius: 12px;
        padding: 1.05rem 1.35rem;
        margin-bottom: 1.1rem;
        box-shadow: 0 2px 8px rgba(15, 23, 42, 0.04);
    }
    .fl-page-header h2 {
        margin: 0 0 0.2rem 0;
        font-size: 1.45rem;
        font-weight: 800;
        color: #0F172A;
    }
    .fl-page-header p {
        margin: 0;
        font-size: 0.92rem;
        color: #475569;
    }

    /* KPI Card */
    .fl-kpi {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 14px;
        padding: 1rem 1.15rem;
        box-shadow: 0 2px 10px rgba(15, 23, 42, 0.04);
        height: 100%;
    }
    .fl-kpi-label {
        font-size: 0.78rem;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.04em;
        color: #64748B;
        margin-bottom: 0.35rem;
    }
    .fl-kpi-value {
        font-size: 1.75rem;
        font-weight: 800;
        color: #0F172A;
        line-height: 1.15;
    }
    .fl-kpi-sub {
        font-size: 0.8rem;
        color: #475569;
        margin-top: 0.25rem;
    }

    /* Generic white card */
    .fl-card {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 14px;
        padding: 1.1rem 1.25rem;
        box-shadow: 0 2px 10px rgba(15, 23, 42, 0.04);
        margin-bottom: 0.85rem;
    }
    .fl-card-title {
        font-size: 1rem;
        font-weight: 700;
        color: #0F172A;
        margin-bottom: 0.25rem;
    }
    .fl-card-meta {
        font-size: 0.83rem;
        color: #64748B;
        margin-bottom: 0.45rem;
    }

    /* Role cards */
    .fl-role-card {
        background: #FFFFFF;
        border: 1px solid #CBD5E1;
        border-radius: 14px;
        padding: 1.15rem 1.25rem;
        box-shadow: 0 3px 12px rgba(15, 23, 42, 0.05);
        margin-bottom: 0.6rem;
        min-height: 145px;
    }
    .fl-role-card h4 {
        margin: 0.35rem 0 0.35rem 0;
        color: #0F172A;
        font-size: 1.08rem;
    }
    .fl-role-card p {
        margin: 0;
        color: #475569;
        font-size: 0.87rem;
        line-height: 1.45;
    }

    /* Status pills */
    .fl-pill {
        display: inline-block;
        padding: 0.16rem 0.6rem;
        border-radius: 999px;
        font-size: 0.74rem;
        font-weight: 700;
        letter-spacing: 0.02em;
        margin-right: 0.25rem;
        vertical-align: middle;
    }
    .fl-pill-red { background: #FEE2E2; color: #B91C1C; border: 1px solid #FECACA; }
    .fl-pill-orange { background: #FFEDD5; color: #C2410C; border: 1px solid #FED7AA; }
    .fl-pill-amber { background: #FEF3C7; color: #B45309; border: 1px solid #FDE68A; }
    .fl-pill-blue { background: #E0F2FE; color: #0369A1; border: 1px solid #BAE6FD; }
    .fl-pill-green { background: #DCFCE7; color: #15803D; border: 1px solid #BBF7D0; }
    .fl-pill-slate { background: #F1F5F9; color: #475569; border: 1px solid #CBD5E1; }

    /* Mode banner */
    .fl-mode-banner {
        background: #EFF6FF;
        border: 1px solid #BFDBFE;
        color: #1E40AF;
        border-radius: 10px;
        padding: 0.55rem 0.9rem;
        font-size: 0.84rem;
        margin-bottom: 1rem;
    }

    /* Emergency helpline box in sidebar */
    .fl-helpline {
        background: rgba(239, 68, 68, 0.18);
        border: 1px solid rgba(248, 113, 113, 0.45);
        border-radius: 12px;
        padding: 0.75rem 0.85rem;
        margin-top: 0.9rem;
        font-size: 0.8rem;
        line-height: 1.45;
    }
    .fl-helpline strong {
        color: #FECACA !important;
    }

    /* Risk banner */
    .fl-risk-banner {
        border-radius: 14px;
        padding: 1.15rem 1.35rem;
        margin-bottom: 1rem;
        border: 1px solid transparent;
    }
    .fl-risk-severe { background: #FEF2F2; border-color: #FCA5A5; color: #7F1D1D; }
    .fl-risk-high { background: #FFF7ED; border-color: #FDBA74; color: #7C2D12; }
    .fl-risk-moderate { background: #FFFBEB; border-color: #FCD34D; color: #78350F; }
    .fl-risk-low { background: #F0FDF4; border-color: #86EFAC; color: #14532D; }

    /* Footer */
    .fl-footer {
        margin-top: 2rem;
        padding-top: 0.9rem;
        border-top: 1px solid #E2E8F0;
        font-size: 0.8rem;
        color: #64748B;
        text-align: center;
    }
</style>
"""


def inject_theme() -> None:
    """Apply shared FrostLink CSS styles."""
    st.markdown(FROSTLINK_CSS, unsafe_allow_html=True)


def render_sidebar() -> dict | None:
    """Render shared FrostLink sidebar wired to real backend auth & unread alerts."""
    from utils.backend_client import (
        bootstrap_database,
        get_session_user_dict,
        get_unread_notification_count,
        logout_user,
    )

    inject_theme()
    bootstrap_database()
    user = get_session_user_dict()

    with st.sidebar:
        st.markdown(
            """
            <div class="fl-brand">
                <div class="fl-brand-icon">❄️</div>
                <div>
                    <div class="fl-brand-title">FrostLink</div>
                    <div class="fl-brand-sub">Cold-Wave Emergency Response</div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        if user:
            unread = get_unread_notification_count(user["id"])
            badge_html = (
                f'<div style="background:rgba(239,68,68,0.24);border:1px solid rgba(248,113,113,0.55);'
                f'color:#FEE2E2 !important;border-radius:8px;padding:0.32rem 0.65rem;font-size:0.8rem;'
                f'font-weight:700;margin:0.45rem 0 0.55rem 0;">🔔 {unread} unread notification(s)</div>'
                if unread > 0
                else '<div style="color:#93C5FD !important;font-size:0.78rem;margin:0.35rem 0 0.5rem 0;">🔔 All caught up</div>'
            )
            st.markdown(f"**{html.escape(user['full_name'])}**")
            st.caption(f"{user['email']} • `{user['role']}`")
            st.markdown(badge_html, unsafe_allow_html=True)
            if st.button("Sign Out", use_container_width=True, key="sidebar_logout_btn"):
                logout_user()
                st.toast("Signed out.", icon="👋")
                st.rerun()
        else:
            st.markdown(
                """
                <div style="
                    background: rgba(56, 189, 248, 0.16);
                    border: 1px solid rgba(125, 211, 252, 0.55);
                    border-left: 4px solid #38BDF8;
                    border-radius: 10px;
                    padding: 0.7rem 0.85rem;
                    font-size: 0.84rem;
                    line-height: 1.45;
                    color: #F0F9FF !important;
                    margin-bottom: 0.65rem;
                ">
                    Not signed in yet.<br/>
                    Open <strong style="color:#FFFFFF !important;">Home</strong> to sign in or register.
                </div>
                """,
                unsafe_allow_html=True,
            )

        st.markdown(
            """
            <div class="fl-helpline">
                <strong>Emergency Helpline</strong><br/>
                National Emergency: <strong>112</strong><br/>
                Medical Ambulance: <strong>108 / 102</strong><br/>
                Night Shelter Desk: <strong>14461</strong>
            </div>
            """,
            unsafe_allow_html=True,
        )

    return user


def render_hero(title: str, subtitle: str, tag: str = "Intelligent Cold-Wave Response") -> None:
    """Render the main landing hero banner."""
    st.markdown(
        f"""
        <div class="fl-hero">
            <div class="fl-hero-tag">{html.escape(tag)}</div>
            <h1>{html.escape(title)}</h1>
            <p>{html.escape(subtitle)}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_page_header(title: str, subtitle: str, badge: str | None = None) -> None:
    """Render a consistent header block for sub-pages."""
    badge_html = f" {status_pill(badge, 'blue')}" if badge else ""
    st.markdown(
        f"""
        <div class="fl-page-header">
            <h2>{html.escape(title)}{badge_html}</h2>
            <p>{html.escape(subtitle)}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_demo_banner() -> None:
    """Display a subtle banner reminding users the UI is in mock-data mode."""
    st.markdown(
        """
        <div class="fl-mode-banner">
            <strong>Demo Mode Active:</strong> Showing simulated records structured to match the FrostLink PostgreSQL schema
            (<code>users</code>, <code>shelters</code>, <code>emergency_requests</code>, <code>volunteer_profiles</code>,
            <code>volunteer_assignments</code>, <code>resources</code>, <code>notification_logs</code>).
            Changes persist for your current session and swap cleanly into the backend once <code>services/</code> is ready.
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_kpi(label: str, value: str | int, subtitle: str = "", accent: str = "#0284C7") -> None:
    """Render a single styled KPI card."""
    st.markdown(
        f"""
        <div class="fl-kpi" style="border-top: 4px solid {accent};">
            <div class="fl-kpi-label">{html.escape(str(label))}</div>
            <div class="fl-kpi-value">{html.escape(str(value))}</div>
            <div class="fl-kpi-sub">{html.escape(str(subtitle))}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def status_pill(label: str, tone: str | None = None) -> str:
    """Return HTML span for a colored status/priority pill."""
    if tone is None:
        normalized = label.lower()
        if normalized in {"critical", "severe", "full", "failed", "cancelled"}:
            tone = "red"
        elif normalized in {"high", "nearly full", "evacuation"}:
            tone = "orange"
        elif normalized in {"pending", "medium", "moderate", "assigned"}:
            tone = "amber"
        elif normalized in {"open", "available", "resolved", "completed", "delivered", "low", "sent"}:
            tone = "green"
        elif normalized in {"in progress", "en route", "accepted", "on mission", "simulated", "queued"}:
            tone = "blue"
        else:
            tone = "slate"
    return f'<span class="fl-pill fl-pill-{tone}">{html.escape(str(label))}</span>'


def render_footer() -> None:
    """Render consistent footer disclaimer."""
    st.markdown(
        """
        <div class="fl-footer">
            FrostLink Prototype • Cold-wave risk indicators are for <strong>decision support only</strong>.
            Always follow official meteorological and emergency authority guidance during severe weather events.
        </div>
        """,
        unsafe_allow_html=True,
    )
