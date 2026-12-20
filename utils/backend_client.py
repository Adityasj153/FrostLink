"""Clean integration adapter connecting FrostLink Streamlit UI to backend services.

All pages import from this module so database initialization, Argon2id session
authentication, RBAC actor lookup, and backend dict mapping stay in one place.
"""

from __future__ import annotations

import os
from typing import Any

import streamlit as st
from sqlalchemy import select

from backend.authentication.auth_service import (
    AuthenticationError,
    authenticate_user,
    get_current_user,
    register_user,
)
from backend.authentication.permissions import ensure_role
from backend.config.settings import get_settings
from backend.database.connection import check_db_health, init_db, session_scope
from backend.database.models import InventoryItemType, User, UserRole, Volunteer
from backend.database.seed import seed_database
from backend.services.analytics_service import get_dashboard_analytics
from backend.services.emergency_service import (
    assign_volunteer,
    create_emergency,
    get_activity_history,
    get_emergency,
    list_emergencies,
    update_emergency_status,
)
from backend.services.inventory_service import (
    get_shelter_inventory,
    identify_resource_shortages,
    upsert_inventory,
)
from backend.services.notification_service import (
    get_unread_notification_count,
    list_notifications_for_user,
    mark_all_notifications_read,
    mark_notification_read,
)
from backend.services.shelter_service import (
    create_shelter,
    find_nearby_shelters,
    get_shelters,
    update_shelter,
)
from backend.services.volunteer_service import (
    get_volunteer_tasks,
    recommend_volunteers,
    register_volunteer,
    update_volunteer_availability,
    update_volunteer_profile,
)
from backend.services.weather_service import (
    get_geographical_risk_summary,
    get_weather_risk,
)
from backend.utils.helpers import serialize_user, serialize_volunteer

DEFAULT_CENTER = (28.6139, 77.2090)

LOCATION_PRESETS: dict[str, tuple[float, float]] = {
    "Connaught Place": (28.6315, 77.2167),
    "ISBT Kashmere Gate": (28.6675, 77.2285),
    "Old Delhi Railway Station": (28.6619, 77.2279),
    "AIIMS Crossing": (28.5672, 77.2100),
    "Anand Vihar ISBT": (28.6469, 77.3160),
    "Yamuna Pushta": (28.6524, 77.2512),
    "Rohini Sector 16": (28.7327, 77.1160),
    "Dwarka Sector 10": (28.5823, 77.0500),
    "Lajpat Nagar": (28.5677, 77.2433),
}

INVENTORY_TYPES: list[str] = [item.value for item in InventoryItemType]


@st.cache_resource(show_spinner=False)
def bootstrap_database() -> dict[str, Any]:
    """Initialize schema and optionally seed synthetic dev data when explicitly enabled."""
    init_db()
    settings = get_settings()
    auto_seed = os.getenv("FROSTLINK_AUTO_SEED", "false").strip().lower() in {"1", "true", "yes"}
    seed_counts: dict[str, int] | None = None
    if settings.is_development and auto_seed:
        seed_counts = seed_database()
    health = check_db_health()
    return {"health": health, "seed_counts": seed_counts}


def db_health() -> dict[str, Any]:
    bootstrap_database()
    return check_db_health()


# ---------- Authentication & Session ----------

def login_user(email: str, password: str) -> dict[str, Any]:
    bootstrap_database()
    result = authenticate_user(email=email, password=password)
    st.session_state["auth_token"] = result["token"]
    st.session_state["auth_user"] = result["user"]
    return result["user"]


def signup_user(
    full_name: str,
    email: str,
    password: str,
    role: str = "CITIZEN",
    phone: str | None = None,
) -> dict[str, Any]:
    bootstrap_database()
    register_user(
        full_name=full_name,
        email=email,
        password=password,
        role=role,
        phone=phone or None,
    )
    return login_user(email=email, password=password)


def logout_user() -> None:
    st.session_state.pop("auth_token", None)
    st.session_state.pop("auth_user", None)


def get_session_user_dict() -> dict[str, Any] | None:
    token = st.session_state.get("auth_token")
    if not token:
        return None
    try:
        actor = get_current_user(token)
        user_dict = serialize_user(actor)
        st.session_state["auth_user"] = user_dict
        return user_dict
    except AuthenticationError:
        logout_user()
        return None


def get_session_actor() -> User | None:
    token = st.session_state.get("auth_token")
    if not token:
        return None
    try:
        return get_current_user(token)
    except AuthenticationError:
        logout_user()
        return None


# ---------- Volunteers Helper (Supplements volunteer_service) ----------

def list_all_volunteers(actor: User | None = None) -> list[dict[str, Any]]:
    """Return all volunteer profiles enriched with user name, email, and phone (requires ADMIN or VOLUNTEER)."""
    ensure_role(actor, {UserRole.ADMIN, UserRole.VOLUNTEER})
    bootstrap_database()
    with session_scope() as db:
        rows = db.execute(
            select(Volunteer, User).join(User, Volunteer.user_id == User.id).order_by(User.full_name.asc())
        ).all()
        enriched: list[dict[str, Any]] = []
        for vol, user in rows:
            item = serialize_volunteer(vol)
            item["full_name"] = user.full_name
            item["email"] = user.email
            item["phone"] = user.phone
            enriched.append(item)
        return enriched


def get_volunteer_profile_for_user(user_id: str) -> dict[str, Any] | None:
    bootstrap_database()
    with session_scope() as db:
        vol = db.scalar(select(Volunteer).where(Volunteer.user_id == user_id))
        if vol is None:
            return None
        return serialize_volunteer(vol)


# ---------- Map Serialization Helpers ----------

def priority_label_from_score(score: int) -> str:
    if score >= 80:
        return "Critical"
    if score >= 60:
        return "High"
    if score >= 35:
        return "Medium"
    return "Low"


def shelter_status_label(shelter: dict[str, Any]) -> str:
    if not shelter.get("is_active", True):
        return "Closed"
    avail = int(shelter.get("available_capacity", 0))
    total = max(1, int(shelter.get("total_capacity", 1)))
    if avail <= 0:
        return "Full"
    if (avail / total) <= 0.15:
        return "Nearly Full"
    return "Open"


def shelters_for_map(shelters: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Convert backend shelter dicts into utils.maps.render_leaflet_map schema."""
    mapped: list[dict[str, Any]] = []
    for s in shelters:
        item = {
            "name": s.get("name", "Shelter"),
            "status": shelter_status_label(s),
            "available_beds": s.get("available_capacity", 0),
            "capacity": s.get("total_capacity", 0),
            "address": s.get("address", "N/A"),
            "contact_phone": s.get("contact_number") or "N/A",
            "latitude": s.get("latitude"),
            "longitude": s.get("longitude"),
            "amenities": [s.get("shelter_type", "SHELTER").replace("_", " ").title()],
        }
        if "distance_km" in s:
            item["distance_km"] = s["distance_km"]
        mapped.append(item)
    return mapped


def emergencies_for_map(emergencies: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Convert backend emergency dicts into utils.maps.render_leaflet_map schema."""
    mapped: list[dict[str, Any]] = []
    for r in emergencies:
        score = int(r.get("priority_score", 0))
        status_raw = str(r.get("status", "PENDING")).replace("_", " ").title()
        mapped.append(
            {
                "request_id": r.get("id", ""),
                "category": f"Severity {r.get('severity', 3)}/5",
                "priority": priority_label_from_score(score),
                "status": status_raw,
                "people_count": r.get("people_count", 1),
                "location_label": f"({r.get('latitude', 0):.4f}, {r.get('longitude', 0):.4f})",
                "description": r.get("description", ""),
                "latitude": r.get("latitude"),
                "longitude": r.get("longitude"),
            }
        )
    return mapped


__all__ = [
    "AuthenticationError",
    "DEFAULT_CENTER",
    "INVENTORY_TYPES",
    "LOCATION_PRESETS",
    "assign_volunteer",
    "bootstrap_database",
    "create_emergency",
    "create_shelter",
    "db_health",
    "emergencies_for_map",
    "find_nearby_shelters",
    "get_activity_history",
    "get_dashboard_analytics",
    "get_emergency",
    "get_geographical_risk_summary",
    "get_session_actor",
    "get_session_user_dict",
    "get_shelter_inventory",
    "get_shelters",
    "get_unread_notification_count",
    "get_volunteer_profile_for_user",
    "get_volunteer_tasks",
    "get_weather_risk",
    "identify_resource_shortages",
    "list_all_volunteers",
    "list_emergencies",
    "list_notifications_for_user",
    "login_user",
    "logout_user",
    "mark_all_notifications_read",
    "mark_notification_read",
    "priority_label_from_score",
    "recommend_volunteers",
    "register_volunteer",
    "shelter_status_label",
    "shelters_for_map",
    "signup_user",
    "update_emergency_status",
    "update_shelter",
    "update_volunteer_availability",
    "update_volunteer_profile",
    "upsert_inventory",
]
