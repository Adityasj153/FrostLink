"""Frontend data store and backend service adapter for FrostLink.

All Streamlit pages call functions in this module rather than accessing a database
or hard-coded dictionaries directly. When the backend teammate implements
functions inside `services/*.py`, only this adapter needs to be wired up.
"""

from __future__ import annotations

import math
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import streamlit as st

# Reference city center for demo data: New Delhi (common severe cold-wave region)
DEFAULT_CITY = "New Delhi"
DEFAULT_CENTER = (28.6139, 77.2090)

REQUEST_CATEGORIES = [
    "Shelter Needed",
    "Blankets / Clothing",
    "Medical Aid",
    "Food & Hot Water",
    "Evacuation",
]

REQUEST_STATUSES = ["Pending", "Assigned", "In Progress", "Resolved", "Cancelled"]
PRIORITY_LEVELS = ["Critical", "High", "Medium", "Low"]
ASSIGNMENT_STATUSES = ["Assigned", "Accepted", "En Route", "Completed"]
AVAILABILITY_OPTIONS = ["Available", "On Mission", "Offline"]
RESOURCE_TYPES = [
    "Blankets",
    "Winter Jackets",
    "Thermal Mats",
    "Hot Meals",
    "First-Aid Kits",
    "Portable Heaters",
    "Drinking Water",
]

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


def _now_iso() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def _ago_iso(minutes: int) -> str:
    return (datetime.now() - timedelta(minutes=minutes)).strftime("%Y-%m-%d %H:%M")


def _initial_shelters() -> list[dict[str, Any]]:
    return [
        {
            "shelter_id": 1,
            "name": "Kashmere Gate Night Shelter",
            "address": "Near Gate 3, ISBT Kashmere Gate, New Delhi",
            "latitude": 28.6682,
            "longitude": 77.2281,
            "capacity": 120,
            "available_beds": 26,
            "contact_name": "Rajesh Sharma",
            "contact_phone": "+91-98100-11201",
            "status": "Open",
            "amenities": ["Heated", "Meals", "Blankets", "Restrooms"],
        },
        {
            "shelter_id": 2,
            "name": "Yamuna Pushta Relief Hall",
            "address": "Ring Road Service Lane, Yamuna Pushta, Delhi",
            "latitude": 28.6521,
            "longitude": 77.2528,
            "capacity": 90,
            "available_beds": 9,
            "contact_name": "Meera Nair",
            "contact_phone": "+91-98100-11202",
            "status": "Nearly Full",
            "amenities": ["Blankets", "Hot Water", "Meals"],
        },
        {
            "shelter_id": 3,
            "name": "AIIMS Community Warmth Center",
            "address": "Safdarjung Enclave Footbridge, New Delhi",
            "latitude": 28.5688,
            "longitude": 77.2072,
            "capacity": 75,
            "available_beds": 31,
            "contact_name": "Dr. Amit Verma",
            "contact_phone": "+91-98100-11203",
            "status": "Open",
            "amenities": ["Heated", "Medical", "Meals", "Blankets"],
        },
        {
            "shelter_id": 4,
            "name": "Anand Vihar Transit Shelter",
            "address": "Plot 4, Anand Vihar Terminal Rd, East Delhi",
            "latitude": 28.6476,
            "longitude": 77.3145,
            "capacity": 100,
            "available_beds": 0,
            "contact_name": "Suresh Yadav",
            "contact_phone": "+91-98100-11204",
            "status": "Full",
            "amenities": ["Heated", "Blankets", "Restrooms"],
        },
        {
            "shelter_id": 5,
            "name": "Rohini Civic Night Shelter",
            "address": "Community Hall, Sector 16, Rohini, Delhi",
            "latitude": 28.7318,
            "longitude": 77.1182,
            "capacity": 65,
            "available_beds": 22,
            "contact_name": "Kavita Joshi",
            "contact_phone": "+91-98100-11205",
            "status": "Open",
            "amenities": ["Heated", "Blankets", "Hot Water", "Medical"],
        },
        {
            "shelter_id": 6,
            "name": "Dwarka Red Cross Warming Hub",
            "address": "Sector 10 Park Pavilion, Dwarka, New Delhi",
            "latitude": 28.5831,
            "longitude": 77.0528,
            "capacity": 80,
            "available_beds": 44,
            "contact_name": "Harpreet Singh",
            "contact_phone": "+91-98100-11206",
            "status": "Open",
            "amenities": ["Heated", "Meals", "Medical", "Blankets", "Child Care"],
        },
        {
            "shelter_id": 7,
            "name": "Lajpat Nagar Winter Aid Camp",
            "address": "Central Market Outer Ring, New Delhi",
            "latitude": 28.5689,
            "longitude": 77.2421,
            "capacity": 50,
            "available_beds": 5,
            "contact_name": "Neha Kapoor",
            "contact_phone": "+91-98100-11207",
            "status": "Nearly Full",
            "amenities": ["Blankets", "Meals", "Hot Water"],
        },
    ]


def _initial_volunteers() -> list[dict[str, Any]]:
    return [
        {
            "volunteer_id": 1,
            "user_id": 201,
            "name": "Aarav Mehta",
            "phone": "+91-98200-40101",
            "skills": ["First Aid", "Field Rescue", "Driving"],
            "availability": "Available",
            "service_area": "Central & North Delhi",
            "active_tasks": 1,
        },
        {
            "volunteer_id": 2,
            "user_id": 202,
            "name": "Priya Deshmukh",
            "phone": "+91-98200-40102",
            "skills": ["Medical Aid", "Triage", "Translation"],
            "availability": "On Mission",
            "service_area": "South Delhi / AIIMS",
            "active_tasks": 1,
        },
        {
            "volunteer_id": 3,
            "user_id": 203,
            "name": "Rohan Kulkarni",
            "phone": "+91-98200-40103",
            "skills": ["Blanket Distribution", "Vehicle Support"],
            "availability": "Available",
            "service_area": "East Delhi / Anand Vihar",
            "active_tasks": 0,
        },
        {
            "volunteer_id": 4,
            "user_id": 204,
            "name": "Sana Siddiqui",
            "phone": "+91-98200-40104",
            "skills": ["Counseling", "Meals Coordination", "Shelter Intake"],
            "availability": "Available",
            "service_area": "Old Delhi / Yamuna Pushta",
            "active_tasks": 0,
        },
        {
            "volunteer_id": 5,
            "user_id": 205,
            "name": "Vikram Gill",
            "phone": "+91-98200-40105",
            "skills": ["Driving", "Cold-Weather Logistics"],
            "availability": "Offline",
            "service_area": "West Delhi / Dwarka",
            "active_tasks": 0,
        },
    ]


def _initial_requests() -> list[dict[str, Any]]:
    return [
        {
            "request_id": 1001,
            "requester_name": "Imran Khan",
            "requester_phone": "+91-99100-55001",
            "category": "Medical Aid",
            "description": "Elderly man showing shivering and mild confusion near subway entrance.",
            "people_count": 1,
            "location_label": "Old Delhi Railway Station",
            "latitude": 28.6615,
            "longitude": 77.2268,
            "priority": "Critical",
            "status": "In Progress",
            "assigned_volunteer_id": 2,
            "created_at": _ago_iso(48),
        },
        {
            "request_id": 1002,
            "requester_name": "Sunita Devi",
            "requester_phone": "+91-99100-55002",
            "category": "Shelter Needed",
            "description": "Family with two young children needs heated overnight shelter immediately.",
            "people_count": 4,
            "location_label": "Anand Vihar ISBT",
            "latitude": 28.6458,
            "longitude": 77.3175,
            "priority": "High",
            "status": "Pending",
            "assigned_volunteer_id": None,
            "created_at": _ago_iso(27),
        },
        {
            "request_id": 1003,
            "requester_name": "Deepak Rawat",
            "requester_phone": "+91-99100-55003",
            "category": "Blankets / Clothing",
            "description": "Group of 6 daily-wage workers camped near overpass requesting heavy blankets.",
            "people_count": 6,
            "location_label": "Yamuna Pushta",
            "latitude": 28.6533,
            "longitude": 77.2504,
            "priority": "High",
            "status": "Assigned",
            "assigned_volunteer_id": 1,
            "created_at": _ago_iso(64),
        },
        {
            "request_id": 1004,
            "requester_name": "Ramesh Gupta",
            "requester_phone": "+91-99100-55004",
            "category": "Food & Hot Water",
            "description": "Night patrol noticed 3 people near park gate without warm meals.",
            "people_count": 3,
            "location_label": "Connaught Place",
            "latitude": 28.6328,
            "longitude": 77.2191,
            "priority": "Medium",
            "status": "Pending",
            "assigned_volunteer_id": None,
            "created_at": _ago_iso(15),
        },
        {
            "request_id": 1005,
            "requester_name": "Kiran Bala",
            "requester_phone": "+91-99100-55005",
            "category": "Evacuation",
            "description": "Senior citizen stranded at closed bus stop during dense fog.",
            "people_count": 1,
            "location_label": "AIIMS Crossing",
            "latitude": 28.5665,
            "longitude": 77.2116,
            "priority": "Critical",
            "status": "Pending",
            "assigned_volunteer_id": None,
            "created_at": _ago_iso(9),
        },
        {
            "request_id": 1006,
            "requester_name": "Manoj Tiwari",
            "requester_phone": "+91-99100-55006",
            "category": "Blankets / Clothing",
            "description": "Thermal mats and woollen caps delivered successfully by outreach team.",
            "people_count": 2,
            "location_label": "Rohini Sector 16",
            "latitude": 28.7332,
            "longitude": 77.1154,
            "priority": "Low",
            "status": "Resolved",
            "assigned_volunteer_id": 4,
            "created_at": _ago_iso(185),
        },
    ]


def _initial_assignments() -> list[dict[str, Any]]:
    return [
        {
            "assignment_id": 501,
            "request_id": 1001,
            "volunteer_id": 2,
            "assignment_status": "En Route",
            "assigned_at": _ago_iso(40),
            "updated_at": _ago_iso(18),
        },
        {
            "assignment_id": 502,
            "request_id": 1003,
            "volunteer_id": 1,
            "assignment_status": "Accepted",
            "assigned_at": _ago_iso(52),
            "updated_at": _ago_iso(35),
        },
        {
            "assignment_id": 503,
            "request_id": 1006,
            "volunteer_id": 4,
            "assignment_status": "Completed",
            "assigned_at": _ago_iso(165),
            "updated_at": _ago_iso(120),
        },
    ]


def _initial_resources() -> list[dict[str, Any]]:
    return [
        {"resource_id": 1, "shelter_id": 1, "organization": "Delhi Night Care NGO", "resource_type": "Blankets", "quantity": 85, "unit": "pcs", "threshold": 40, "last_updated": _ago_iso(30)},
        {"resource_id": 2, "shelter_id": 1, "organization": "Delhi Night Care NGO", "resource_type": "Hot Meals", "quantity": 64, "unit": "packs", "threshold": 50, "last_updated": _ago_iso(20)},
        {"resource_id": 3, "shelter_id": 2, "organization": "Yamuna Relief Trust", "resource_type": "Blankets", "quantity": 18, "unit": "pcs", "threshold": 30, "last_updated": _ago_iso(55)},
        {"resource_id": 4, "shelter_id": 2, "organization": "Yamuna Relief Trust", "resource_type": "Drinking Water", "quantity": 45, "unit": "liters", "threshold": 60, "last_updated": _ago_iso(50)},
        {"resource_id": 5, "shelter_id": 3, "organization": "MedAid Collective", "resource_type": "First-Aid Kits", "quantity": 22, "unit": "kits", "threshold": 15, "last_updated": _ago_iso(40)},
        {"resource_id": 6, "shelter_id": 3, "organization": "MedAid Collective", "resource_type": "Portable Heaters", "quantity": 6, "unit": "units", "threshold": 5, "last_updated": _ago_iso(90)},
        {"resource_id": 7, "shelter_id": 4, "organization": "Transit Hope NGO", "resource_type": "Thermal Mats", "quantity": 12, "unit": "pcs", "threshold": 25, "last_updated": _ago_iso(42)},
        {"resource_id": 8, "shelter_id": 5, "organization": "North Civic Relief", "resource_type": "Winter Jackets", "quantity": 39, "unit": "pcs", "threshold": 20, "last_updated": _ago_iso(110)},
        {"resource_id": 9, "shelter_id": 6, "organization": "Red Cross Dwarka", "resource_type": "Blankets", "quantity": 110, "unit": "pcs", "threshold": 40, "last_updated": _ago_iso(60)},
        {"resource_id": 10, "shelter_id": 7, "organization": "South Warmth Foundation", "resource_type": "Hot Meals", "quantity": 14, "unit": "packs", "threshold": 30, "last_updated": _ago_iso(25)},
    ]


def _initial_notifications() -> list[dict[str, Any]]:
    return [
        {
            "notification_id": 901,
            "recipient": "+91-98200-40102 (Priya Deshmukh)",
            "channel": "SMS",
            "purpose": "Volunteer Assignment",
            "message_preview": "FrostLink Alert: Assigned Critical Medical Aid request #1001 near Old Delhi Railway Station.",
            "provider_status": "Simulated",
            "created_at": _ago_iso(40),
        },
        {
            "notification_id": 902,
            "recipient": "+91-98200-40101 (Aarav Mehta)",
            "channel": "SMS",
            "purpose": "Volunteer Assignment",
            "message_preview": "FrostLink Alert: Assigned Blanket Request #1003 near Yamuna Pushta (6 people).",
            "provider_status": "Simulated",
            "created_at": _ago_iso(52),
        },
        {
            "notification_id": 903,
            "recipient": "+91-99100-55006 (Manoj Tiwari)",
            "channel": "SMS",
            "purpose": "Status Update",
            "message_preview": "FrostLink Update: Your request #1006 has been marked Resolved. Stay safe!",
            "provider_status": "Simulated",
            "created_at": _ago_iso(120),
        },
    ]


def ensure_data_initialized() -> None:
    """Initialize demo tables in Streamlit session_state once per session."""
    if "fl_initialized" in st.session_state:
        return
    st.session_state["fl_shelters"] = _initial_shelters()
    st.session_state["fl_volunteers"] = _initial_volunteers()
    st.session_state["fl_requests"] = _initial_requests()
    st.session_state["fl_assignments"] = _initial_assignments()
    st.session_state["fl_resources"] = _initial_resources()
    st.session_state["fl_notifications"] = _initial_notifications()
    st.session_state["fl_next_request_id"] = 1007
    st.session_state["fl_next_shelter_id"] = 8
    st.session_state["fl_next_assignment_id"] = 504
    st.session_state["fl_next_resource_id"] = 11
    st.session_state["fl_next_notification_id"] = 904
    st.session_state["fl_initialized"] = True


def reset_demo_data() -> None:
    """Restore all in-memory demo tables to initial seed values."""
    st.session_state.pop("fl_initialized", None)
    ensure_data_initialized()


def get_backend_integration_status() -> dict[str, bool]:
    """Check whether teammate's backend placeholder files have code yet."""
    root = Path(__file__).resolve().parent.parent
    files = {
        "database/connection.py": root / "database" / "connection.py",
        "database/models.py": root / "database" / "models.py",
        "services/emergency_service.py": root / "services" / "emergency_service.py",
        "services/shelter_service.py": root / "services" / "shelter_service.py",
        "services/volunteer_service.py": root / "services" / "volunteer_service.py",
        "services/weather_service.py": root / "services" / "weather_service.py",
        "services/notification_services.py": root / "services" / "notification_services.py",
    }
    return {
        name: path.exists() and path.stat().st_size > 10
        for name, path in files.items()
    }


# ---------- Utility ----------

def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate great-circle distance in kilometers between two coordinates."""
    radius = 6371.0
    d_lat = math.radians(lat2 - lat1)
    d_lon = math.radians(lon2 - lon1)
    a = (
        math.sin(d_lat / 2) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(d_lon / 2) ** 2
    )
    return round(radius * (2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))), 2)


def _derive_shelter_status(capacity: int, available_beds: int) -> str:
    if available_beds <= 0:
        return "Full"
    ratio = available_beds / max(capacity, 1)
    if ratio <= 0.15:
        return "Nearly Full"
    return "Open"


# ---------- Shelters ----------

def get_shelters() -> list[dict[str, Any]]:
    ensure_data_initialized()
    return list(st.session_state["fl_shelters"])


def find_nearby_shelters(lat: float, lon: float, max_km: float = 15.0) -> list[dict[str, Any]]:
    shelters = []
    for s in get_shelters():
        dist = haversine_km(lat, lon, s["latitude"], s["longitude"])
        if dist <= max_km:
            item = dict(s)
            item["distance_km"] = dist
            shelters.append(item)
    return sorted(shelters, key=lambda x: x["distance_km"])


def update_shelter_beds(shelter_id: int, available_beds: int) -> dict[str, Any] | None:
    ensure_data_initialized()
    for s in st.session_state["fl_shelters"]:
        if s["shelter_id"] == shelter_id:
            clamped = max(0, min(int(available_beds), int(s["capacity"])))
            s["available_beds"] = clamped
            if s["status"] != "Closed":
                s["status"] = _derive_shelter_status(s["capacity"], clamped)
            return dict(s)
    return None


def create_shelter(
    name: str,
    address: str,
    latitude: float,
    longitude: float,
    capacity: int,
    available_beds: int,
    contact_name: str,
    contact_phone: str,
    amenities: list[str],
) -> dict[str, Any]:
    ensure_data_initialized()
    sid = st.session_state["fl_next_shelter_id"]
    st.session_state["fl_next_shelter_id"] = sid + 1
    cap = max(1, int(capacity))
    beds = max(0, min(int(available_beds), cap))
    new_shelter = {
        "shelter_id": sid,
        "name": name.strip(),
        "address": address.strip(),
        "latitude": float(latitude),
        "longitude": float(longitude),
        "capacity": cap,
        "available_beds": beds,
        "contact_name": contact_name.strip(),
        "contact_phone": contact_phone.strip(),
        "status": _derive_shelter_status(cap, beds),
        "amenities": amenities,
    }
    st.session_state["fl_shelters"].append(new_shelter)
    return new_shelter


# ---------- Emergency Requests ----------

def get_requests() -> list[dict[str, Any]]:
    ensure_data_initialized()
    return sorted(
        st.session_state["fl_requests"],
        key=lambda r: r["request_id"],
        reverse=True,
    )


def create_request(
    requester_name: str,
    requester_phone: str,
    category: str,
    description: str,
    people_count: int,
    location_label: str,
    latitude: float,
    longitude: float,
    priority: str,
) -> dict[str, Any]:
    ensure_data_initialized()
    rid = st.session_state["fl_next_request_id"]
    st.session_state["fl_next_request_id"] = rid + 1
    req = {
        "request_id": rid,
        "requester_name": requester_name.strip(),
        "requester_phone": requester_phone.strip(),
        "category": category,
        "description": description.strip(),
        "people_count": max(1, int(people_count)),
        "location_label": location_label.strip(),
        "latitude": float(latitude),
        "longitude": float(longitude),
        "priority": priority,
        "status": "Pending",
        "assigned_volunteer_id": None,
        "created_at": _now_iso(),
    }
    st.session_state["fl_requests"].append(req)
    log_notification(
        recipient=f"{req['requester_phone']} ({req['requester_name']})",
        channel="SMS",
        purpose="Request Confirmation",
        message=f"FrostLink received request #{rid} ({category}) at {location_label}. Status: Pending.",
    )
    return req


def update_request_status(request_id: int, status: str) -> dict[str, Any] | None:
    ensure_data_initialized()
    for r in st.session_state["fl_requests"]:
        if r["request_id"] == request_id:
            r["status"] = status
            log_notification(
                recipient=f"{r['requester_phone']} ({r['requester_name']})",
                channel="SMS",
                purpose="Status Update",
                message=f"FrostLink Update: Your request #{request_id} status changed to {status}.",
            )
            return dict(r)
    return None


# ---------- Volunteers & Assignments ----------

def get_volunteers() -> list[dict[str, Any]]:
    ensure_data_initialized()
    return list(st.session_state["fl_volunteers"])


def get_volunteer_name(volunteer_id: int | None) -> str:
    if volunteer_id is None:
        return "Unassigned"
    for v in get_volunteers():
        if v["volunteer_id"] == volunteer_id:
            return v["name"]
    return f"Volunteer #{volunteer_id}"


def update_volunteer_availability(volunteer_id: int, availability: str) -> dict[str, Any] | None:
    ensure_data_initialized()
    for v in st.session_state["fl_volunteers"]:
        if v["volunteer_id"] == volunteer_id:
            v["availability"] = availability
            return dict(v)
    return None


def get_assignments() -> list[dict[str, Any]]:
    ensure_data_initialized()
    return sorted(
        st.session_state["fl_assignments"],
        key=lambda a: a["assignment_id"],
        reverse=True,
    )


def assign_volunteer_to_request(
    request_id: int,
    volunteer_id: int,
    channel: str = "SMS",
) -> dict[str, Any] | None:
    ensure_data_initialized()
    target_req = next(
        (r for r in st.session_state["fl_requests"] if r["request_id"] == request_id),
        None,
    )
    target_vol = next(
        (v for v in st.session_state["fl_volunteers"] if v["volunteer_id"] == volunteer_id),
        None,
    )
    if target_req is None or target_vol is None:
        return None

    target_req["assigned_volunteer_id"] = volunteer_id
    if target_req["status"] == "Pending":
        target_req["status"] = "Assigned"

    aid = st.session_state["fl_next_assignment_id"]
    st.session_state["fl_next_assignment_id"] = aid + 1
    assignment = {
        "assignment_id": aid,
        "request_id": request_id,
        "volunteer_id": volunteer_id,
        "assignment_status": "Assigned",
        "assigned_at": _now_iso(),
        "updated_at": _now_iso(),
    }
    st.session_state["fl_assignments"].append(assignment)
    target_vol["active_tasks"] = int(target_vol.get("active_tasks", 0)) + 1
    if target_vol["availability"] == "Available":
        target_vol["availability"] = "On Mission"

    log_notification(
        recipient=f"{target_vol['phone']} ({target_vol['name']})",
        channel=channel,
        purpose="Volunteer Assignment",
        message=(
            f"FrostLink Alert: Assigned {target_req['priority']} request #{request_id} "
            f"({target_req['category']}) near {target_req['location_label']}."
        ),
    )
    return assignment


def update_assignment_status(assignment_id: int, new_status: str) -> dict[str, Any] | None:
    ensure_data_initialized()
    for a in st.session_state["fl_assignments"]:
        if a["assignment_id"] == assignment_id:
            old_status = a["assignment_status"]
            a["assignment_status"] = new_status
            a["updated_at"] = _now_iso()

            req = next(
                (r for r in st.session_state["fl_requests"] if r["request_id"] == a["request_id"]),
                None,
            )
            vol = next(
                (v for v in st.session_state["fl_volunteers"] if v["volunteer_id"] == a["volunteer_id"]),
                None,
            )
            if req is not None:
                if new_status == "Completed":
                    req["status"] = "Resolved"
                elif new_status in {"Accepted", "En Route"}:
                    req["status"] = "In Progress"

            if vol is not None and new_status == "Completed" and old_status != "Completed":
                vol["active_tasks"] = max(0, int(vol.get("active_tasks", 1)) - 1)
                if vol["active_tasks"] == 0:
                    vol["availability"] = "Available"

            if req is not None:
                log_notification(
                    recipient=f"{req['requester_phone']} ({req['requester_name']})",
                    channel="SMS",
                    purpose="Responder Progress",
                    message=f"FrostLink Update: Request #{req['request_id']} responder is now {new_status}.",
                )
            return dict(a)
    return None


# ---------- Resources ----------

def get_resources() -> list[dict[str, Any]]:
    ensure_data_initialized()
    return list(st.session_state["fl_resources"])


def update_resource_quantity(resource_id: int, new_quantity: int) -> dict[str, Any] | None:
    ensure_data_initialized()
    for res in st.session_state["fl_resources"]:
        if res["resource_id"] == resource_id:
            res["quantity"] = max(0, int(new_quantity))
            res["last_updated"] = _now_iso()
            return dict(res)
    return None


def add_resource(
    shelter_id: int,
    organization: str,
    resource_type: str,
    quantity: int,
    unit: str,
    threshold: int,
) -> dict[str, Any]:
    ensure_data_initialized()
    rid = st.session_state["fl_next_resource_id"]
    st.session_state["fl_next_resource_id"] = rid + 1
    item = {
        "resource_id": rid,
        "shelter_id": int(shelter_id),
        "organization": organization.strip(),
        "resource_type": resource_type,
        "quantity": max(0, int(quantity)),
        "unit": unit.strip() or "units",
        "threshold": max(1, int(threshold)),
        "last_updated": _now_iso(),
    }
    st.session_state["fl_resources"].append(item)
    return item


# ---------- Notifications ----------

def get_notification_logs() -> list[dict[str, Any]]:
    ensure_data_initialized()
    return sorted(
        st.session_state["fl_notifications"],
        key=lambda n: n["notification_id"],
        reverse=True,
    )


def log_notification(
    recipient: str,
    channel: str,
    purpose: str,
    message: str,
    provider_status: str = "Simulated",
) -> dict[str, Any]:
    ensure_data_initialized()
    nid = st.session_state["fl_next_notification_id"]
    st.session_state["fl_next_notification_id"] = nid + 1
    entry = {
        "notification_id": nid,
        "recipient": recipient,
        "channel": channel,
        "purpose": purpose,
        "message_preview": message,
        "provider_status": provider_status,
        "created_at": _now_iso(),
    }
    st.session_state["fl_notifications"].append(entry)
    return entry


# ---------- Weather & Transparent Rule-Based Risk Indicator ----------

_SIMULATED_WEATHER_BY_ZONE: dict[str, dict[str, Any]] = {
    "Connaught Place": {"temp": 4.2, "wind": 14.5, "humidity": 82, "vis": 1.2, "cond": "Dense Fog"},
    "ISBT Kashmere Gate": {"temp": 3.4, "wind": 16.0, "humidity": 86, "vis": 0.9, "cond": "Freezing Mist"},
    "Old Delhi Railway Station": {"temp": 3.1, "wind": 17.5, "humidity": 88, "vis": 0.8, "cond": "Dense Fog"},
    "AIIMS Crossing": {"temp": 4.8, "wind": 11.2, "humidity": 78, "vis": 1.8, "cond": "Cold & Hazy"},
    "Anand Vihar ISBT": {"temp": 3.0, "wind": 18.0, "humidity": 85, "vis": 0.7, "cond": "Cold Wave Mist"},
    "Yamuna Pushta": {"temp": 2.3, "wind": 20.5, "humidity": 91, "vis": 0.5, "cond": "Severe Fog & Chill"},
    "Rohini Sector 16": {"temp": 3.8, "wind": 13.0, "humidity": 81, "vis": 1.4, "cond": "Misty & Cold"},
    "Dwarka Sector 10": {"temp": 5.5, "wind": 10.5, "humidity": 72, "vis": 2.6, "cond": "Clear & Chilly"},
    "Lajpat Nagar": {"temp": 5.1, "wind": 9.8, "humidity": 75, "vis": 2.2, "cond": "Hazy Night"},
}


def compute_wind_chill_c(temp_c: float, wind_kmh: float) -> float:
    """Standard wind-chill approximation (falls back to ambient temp when mild/calm)."""
    if temp_c <= 10.0 and wind_kmh > 4.8:
        v = wind_kmh ** 0.16
        wc = 13.12 + 0.6215 * temp_c - 11.37 * v + 0.3965 * temp_c * v
        return round(wc, 1)
    return round(temp_c, 1)


def compute_cold_wave_risk(temp_c: float, wind_kmh: float, visibility_km: float) -> dict[str, Any]:
    """Transparent, rule-based cold-wave risk indicator (decision support only)."""
    feels_like = compute_wind_chill_c(temp_c, wind_kmh)
    score = 0
    reasons: list[str] = []

    if feels_like <= 1.0:
        score += 50
        reasons.append(f"Very low wind-chill ({feels_like}°C)")
    elif feels_like <= 4.0:
        score += 35
        reasons.append(f"Low wind-chill ({feels_like}°C)")
    elif feels_like <= 8.0:
        score += 20
        reasons.append(f"Chilly feels-like temperature ({feels_like}°C)")
    else:
        score += 5

    if wind_kmh >= 18.0:
        score += 25
        reasons.append(f"Strong cold wind ({wind_kmh:.1f} km/h)")
    elif wind_kmh >= 12.0:
        score += 15
        reasons.append(f"Moderate wind chill factor ({wind_kmh:.1f} km/h)")

    if visibility_km <= 0.8:
        score += 25
        reasons.append(f"Severe fog / low visibility ({visibility_km:.1f} km)")
    elif visibility_km <= 1.5:
        score += 15
        reasons.append(f"Reduced visibility ({visibility_km:.1f} km)")

    score = min(100, score)

    if score >= 75:
        level = "Severe"
        tone = "severe"
        action = "Prioritize overnight shelter outreach, medical checks, and rapid blanket distribution."
    elif score >= 50:
        level = "High"
        tone = "high"
        action = "Increase volunteer patrol frequency and pre-position warm meals and thermal mats."
    elif score >= 30:
        level = "Moderate"
        tone = "moderate"
        action = "Keep shelters stocked and monitor elderly or exposed commuters closely."
    else:
        level = "Low"
        tone = "low"
        action = "Maintain routine readiness and continue checking hourly forecasts."

    return {
        "score": score,
        "level": level,
        "tone": tone,
        "feels_like_c": feels_like,
        "reasons": reasons or ["Conditions within normal winter range"],
        "action": action,
    }


def get_weather_for_location(location_name: str) -> dict[str, Any]:
    """Return simulated weather observation & 24h forecast (ready for OpenWeather swap)."""
    base = _SIMULATED_WEATHER_BY_ZONE.get(location_name, _SIMULATED_WEATHER_BY_ZONE["Connaught Place"])
    lat, lon = LOCATION_PRESETS.get(location_name, DEFAULT_CENTER)
    temp_c = float(base["temp"])
    wind_kmh = float(base["wind"])
    vis_km = float(base["vis"])
    feels_like = compute_wind_chill_c(temp_c, wind_kmh)

    forecast = []
    now = datetime.now()
    for step in range(0, 25, 3):
        t = now + timedelta(hours=step)
        hour_of_day = t.hour
        diurnal = -1.6 if 2 <= hour_of_day <= 6 else (3.8 if 12 <= hour_of_day <= 16 else 0.4)
        f_temp = round(temp_c + diurnal, 1)
        f_wind = round(max(4.0, wind_kmh + (-3.0 if 11 <= hour_of_day <= 16 else 1.5)), 1)
        forecast.append(
            {
                "time": t.strftime("%H:%M"),
                "temp_c": f_temp,
                "feels_like_c": compute_wind_chill_c(f_temp, f_wind),
                "wind_kmh": f_wind,
            }
        )

    return {
        "location": location_name,
        "latitude": lat,
        "longitude": lon,
        "temperature_c": temp_c,
        "feels_like_c": feels_like,
        "wind_kmh": wind_kmh,
        "humidity_pct": int(base["humidity"]),
        "condition": base["cond"],
        "visibility_km": vis_km,
        "observed_at": _now_iso(),
        "source": "Simulated Demo (OpenWeather ready)",
        "forecast_24h": forecast,
    }
