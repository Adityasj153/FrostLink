# FrostLink Frontend ↔ Backend Integration Contract

This document keeps **frontend (`feat/frontend-streamlit`)** and **backend** development decoupled so both teammates can work simultaneously without merge conflicts.

## Git Workflow (Simultaneous Collaboration)
- **Do not commit directly to `main`.**
- Frontend lives on branch `feat/frontend-streamlit` and only touches:
  - `app.py`
  - `pages/1_Citizen.py` … `pages/5_Weather_Risk.py`
  - `utils/maps.py`, `utils/ui.py`, `utils/frontend_data.py`
  - `.streamlit/config.toml`
  - `requirements-frontend.txt`
  - `FRONTEND_BACKEND_CONTRACT.md`
- Backend teammate stays on their branch (e.g., `feat/backend-db`) and owns:
  - `database/` (`connection.py`, `models.py`, `schema.sql`)
  - `services/` (`emergency_service.py`, `shelter_service.py`, `volunteer_service.py`, `weather_service.py`, `notification_services.py`)
  - `ml/`, `notebooks/`, `utils/helpers.py`, `utils/priority.py`, `.env.example`, `requirements.txt`
- When both branches are ready, merge via Pull Request into `main`.

## How the Frontend Plugs Into the Backend
All Streamlit pages call functions inside `utils/frontend_data.py`.
Currently it runs in **Demo Data Mode** backed by `st.session_state` using the exact schema below.

Once a backend service function is implemented in `services/*.py`, update only the corresponding adapter call in `utils/frontend_data.py` (no page edits needed).

## Expected Data Shapes (Aligned with PostgreSQL Schema)

### 1. `users`
```python
{
    "user_id": int,
    "name": str,
    "phone": str,
    "email": str,
    "role": "Citizen" | "Volunteer" | "Admin",
    "account_status": "Active" | "Inactive",
}
```
> Password hashes are handled strictly in the backend (`database/models.py` / auth service). Never pass plain-text passwords to logs or commit secrets.

### 2. `shelters` (`services/shelter_service.py`)
```python
{
    "shelter_id": int,
    "name": str,
    "address": str,
    "latitude": float,
    "longitude": float,
    "capacity": int,
    "available_beds": int,
    "contact_phone": str,
    "contact_name": str,
    "status": "Open" | "Nearly Full" | "Full" | "Closed",
    "amenities": list[str],  # e.g. ["Heated", "Meals", "Medical", "Blankets"]
}
```
Suggested service functions:
- `get_all_shelters() -> list[dict]`
- `update_shelter_beds(shelter_id: int, available_beds: int) -> dict`
- `create_shelter(payload: dict) -> dict`

### 3. `emergency_requests` (`services/emergency_service.py`)
```python
{
    "request_id": int,
    "requester_name": str,
    "requester_phone": str,
    "category": "Shelter Needed" | "Blankets / Clothing" | "Medical Aid" | "Food & Hot Water" | "Evacuation",
    "description": str,
    "people_count": int,
    "location_label": str,
    "latitude": float,
    "longitude": float,
    "priority": "Critical" | "High" | "Medium" | "Low",
    "status": "Pending" | "Assigned" | "In Progress" | "Resolved" | "Cancelled",
    "assigned_volunteer_id": int | None,
    "created_at": str,  # ISO-8601 timestamp
}
```
Suggested service functions:
- `list_requests(status: str | None = None) -> list[dict]`
- `create_request(payload: dict) -> dict`
- `update_request_status(request_id: int, status: str) -> dict`

### 4. `volunteer_profiles` & `volunteer_assignments` (`services/volunteer_service.py`)
```python
# volunteer_profiles
{
    "volunteer_id": int,
    "user_id": int,
    "name": str,
    "phone": str,
    "skills": list[str],
    "availability": "Available" | "On Mission" | "Offline",
    "service_area": str,
    "active_tasks": int,
}

# volunteer_assignments
{
    "assignment_id": int,
    "request_id": int,
    "volunteer_id": int,
    "assignment_status": "Assigned" | "Accepted" | "En Route" | "Completed",
    "assigned_at": str,
    "updated_at": str,
}
```
Suggested service functions:
- `list_volunteers() -> list[dict]`
- `update_volunteer_availability(volunteer_id: int, availability: str) -> dict`
- `assign_volunteer(request_id: int, volunteer_id: int) -> dict`
- `update_assignment_status(assignment_id: int, status: str) -> dict`

### 5. `resources`
```python
{
    "resource_id": int,
    "shelter_id": int,
    "organization": str,
    "resource_type": "Blankets" | "Winter Jackets" | "Thermal Mats" | "Hot Meals" | "First-Aid Kits" | "Portable Heaters" | "Drinking Water",
    "quantity": int,
    "unit": str,
    "threshold": int,
    "last_updated": str,
}
```

### 6. `notification_logs` (`services/notification_services.py`)
```python
{
    "notification_id": int,
    "recipient": str,
    "channel": "SMS" | "WhatsApp",
    "purpose": str,
    "message_preview": str,
    "provider_status": "Simulated" | "Queued" | "Sent" | "Delivered" | "Failed",
    "created_at": str,
}
```
Suggested service function:
- `send_notification(recipient: str, channel: str, purpose: str, message: str) -> dict`
- `list_notification_logs() -> list[dict]`

### 7. Weather Observations (`services/weather_service.py`)
```python
{
    "location": str,
    "latitude": float,
    "longitude": float,
    "temperature_c": float,
    "feels_like_c": float,
    "wind_kmh": float,
    "humidity_pct": int,
    "condition": str,
    "visibility_km": float,
    "observed_at": str,
    "source": "OpenWeather API" | "Simulated Demo",
    "forecast_24h": list[{"hour": str, "temp_c": float, "feels_like_c": float, "wind_kmh": float}],
}
```
> Note: Cold-wave risk indicator displayed in `pages/5_Weather_Risk.py` is **rule-based decision support only**, never presented as an official meteorological warning.

## Environment Variables Needed Later (Backend / Production)
Do **not** commit `.env` or `.streamlit/secrets.toml`:
- `DATABASE_URL`
- `OPENWEATHER_API_KEY`
- `TWILIO_ACCOUNT_SID`
- `TWILIO_AUTH_TOKEN`
- `TWILIO_FROM_NUMBER`
- `TWILIO_WHATSAPP_FROM` (optional, only after sender setup & consent)
