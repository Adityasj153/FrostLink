"""General helper utilities: timestamps, rate limiting, and serialization."""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timezone
from typing import Any

from backend.database.models import (
    EmergencyActivityLog,
    EmergencyRequest,
    Inventory,
    Shelter,
    User,
    Volunteer,
)


def utc_now() -> datetime:
    """Return timezone-aware current UTC datetime."""
    return datetime.now(timezone.utc)


def ensure_utc(dt: datetime) -> datetime:
    """Ensure a datetime is timezone-aware UTC (handles naive SQLite timestamps)."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def minutes_since(created_at: datetime, now: datetime | None = None) -> float:
    """Return non-negative elapsed minutes since ``created_at``."""
    ref = ensure_utc(now or utc_now())
    start = ensure_utc(created_at)
    return max(0.0, (ref - start).total_seconds() / 60.0)


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding-window rate limiter for single-node deployments."""

    def __init__(self, max_requests: int, window_seconds: int) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            bucket = self._hits[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= self.max_requests:
                return False
            bucket.append(now)
            return True

    def reset(self, key: str | None = None) -> None:
        with self._lock:
            if key is None:
                self._hits.clear()
            else:
                self._hits.pop(key, None)


def serialize_user(user: User) -> dict[str, Any]:
    return {
        "id": user.id,
        "full_name": user.full_name,
        "email": user.email,
        "phone": user.phone,
        "role": user.role.value,
        "is_active": user.is_active,
        "created_at": ensure_utc(user.created_at).isoformat(),
    }


def serialize_emergency(req: EmergencyRequest) -> dict[str, Any]:
    return {
        "id": req.id,
        "citizen_id": req.citizen_id,
        "latitude": req.latitude,
        "longitude": req.longitude,
        "description": req.description,
        "people_count": req.people_count,
        "severity": req.severity,
        "vulnerable_person": req.vulnerable_person,
        "image_url": req.image_url,
        "priority_score": req.priority_score,
        "status": req.status.value,
        "assigned_volunteer_id": req.assigned_volunteer_id,
        "created_at": ensure_utc(req.created_at).isoformat(),
        "updated_at": ensure_utc(req.updated_at).isoformat(),
        "resolved_at": ensure_utc(req.resolved_at).isoformat() if req.resolved_at else None,
    }


def serialize_volunteer(vol: Volunteer) -> dict[str, Any]:
    return {
        "id": vol.id,
        "user_id": vol.user_id,
        "skills": list(vol.skills or []),
        "latitude": vol.latitude,
        "longitude": vol.longitude,
        "availability_status": vol.availability_status.value,
        "active_task_count": vol.active_task_count,
        "created_at": ensure_utc(vol.created_at).isoformat(),
    }


def serialize_shelter(shelter: Shelter, distance_km: float | None = None) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "id": shelter.id,
        "name": shelter.name,
        "shelter_type": shelter.shelter_type,
        "latitude": shelter.latitude,
        "longitude": shelter.longitude,
        "address": shelter.address,
        "contact_number": shelter.contact_number,
        "total_capacity": shelter.total_capacity,
        "occupied_capacity": shelter.occupied_capacity,
        "available_capacity": shelter.available_capacity,
        "is_active": shelter.is_active,
    }
    if distance_km is not None:
        payload["distance_km"] = round(distance_km, 2)
    return payload


def serialize_inventory(item: Inventory) -> dict[str, Any]:
    return {
        "id": item.id,
        "shelter_id": item.shelter_id,
        "item_type": item.item_type.value,
        "quantity": item.quantity,
        "updated_at": ensure_utc(item.updated_at).isoformat(),
    }


def serialize_activity_log(entry: EmergencyActivityLog) -> dict[str, Any]:
    return {
        "id": entry.id,
        "request_id": entry.request_id,
        "actor_id": entry.actor_id,
        "action": entry.action,
        "previous_status": entry.previous_status,
        "new_status": entry.new_status,
        "description": entry.description,
        "created_at": ensure_utc(entry.created_at).isoformat(),
    }
