# FrostLink Service Interface & Frontend Integration Contract

The Streamlit frontend (`pages/`) consumes the backend directly through these Python service functions.

## Authentication (`backend.authentication.auth_service`)

- `register_user(full_name, email, password, role="CITIZEN", phone=None) -> dict`
- `authenticate_user(email, password) -> {"user": dict, "token": str}`
- `get_current_user(token) -> User`

## Emergency Management (`backend.services.emergency_service`)

- `create_emergency(citizen_id, latitude, longitude, description, people_count=1, severity=3, vulnerable_person=False, image_url=None, idempotency_key=None, notify_admin=True) -> dict`
- `get_emergency(request_id, actor=None, recalculate_priority=True) -> dict`
- `list_emergencies(actor=None, status=None, recalculate_waiting_time=True, limit=100) -> list[dict]`
- `assign_volunteer(request_id, volunteer_id, actor=None, notify_volunteer=True) -> dict`
- `update_emergency_status(request_id, new_status, actor=None, note="") -> dict`
- `get_activity_history(request_id, actor=None) -> list[dict]`

Example `create_emergency()` output:

```json
{
  "id": "ER-A1B2C3D4E5",
  "citizen_id": "USR-CIT001",
  "latitude": 28.6139,
  "longitude": 77.209,
  "description": "Elderly citizen needing blankets",
  "people_count": 2,
  "severity": 5,
  "vulnerable_person": true,
  "priority_score": 90,
  "status": "PENDING",
  "assigned_volunteer_id": null,
  "duplicate": false
}
```

## Volunteers (`backend.services.volunteer_service`)

- `register_volunteer(user_id, latitude, longitude, skills=None, availability_status="AVAILABLE", actor=None) -> dict`
- `update_volunteer_availability(volunteer_id, availability_status, actor=None) -> dict`
- `get_volunteer_tasks(volunteer_id, actor=None, include_resolved=False) -> list[dict]`
- `recommend_volunteers(request_id, actor=None, required_skills=None, top_k=5, max_distance_km=50.0) -> dict`

## Shelters & Inventory (`backend.services.shelter_service`, `inventory_service`)

- `create_shelter(name, latitude, longitude, address, total_capacity, occupied_capacity=0, ...) -> dict`
- `get_shelters(active_only=True) -> list[dict]`
- `update_shelter(shelter_id, actor=None, total_capacity=None, occupied_capacity=None, is_active=None, ...) -> dict`
- `find_nearby_shelters(latitude, longitude, max_distance_km=15.0, only_with_capacity=True, limit=10) -> list[dict]`
- `upsert_inventory(shelter_id, item_type, quantity, actor=None) -> dict`
- `get_shelter_inventory(shelter_id) -> dict`
- `identify_resource_shortages(thresholds=None) -> list[dict]`

## Weather & Cold-Wave Risk (`backend.services.weather_service`)

- `get_weather_risk(latitude, longitude, allow_simulated_fallback=False) -> {"observation": dict, "risk": dict}`
- `get_geographical_risk_summary(locations, allow_simulated_fallback=False) -> list[dict]`

## Analytics (`backend.services.analytics_service`)

- `get_dashboard_analytics() -> {"emergencies": dict, "volunteers": dict, "shelters": dict, "shortages": list}`

## Consistent Error Handling

| Exception | Meaning |
| --- | --- |
| `ValueError` | Invalid input, capacity violation, bad status transition, or duplicate assignment |
| `LookupError` | Referenced entity (user, emergency, volunteer, shelter) not found |
| `AuthenticationError` | Invalid credentials or expired/malformed session token |
| `AuthorizationError` / `PermissionError` | Caller lacks role or record-level ownership |
| `RuntimeError` | External service failure (OpenWeather API, S3 upload) |
