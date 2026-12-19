"""Shelter management and geospatial proximity service."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.authentication.permissions import ensure_role
from backend.database.connection import session_scope
from backend.database.models import Shelter, User, UserRole
from backend.utils.geo_utils import haversine_distance_km, validate_coordinates
from backend.utils.helpers import serialize_shelter


def _validate_capacities(total_capacity: int, occupied_capacity: int) -> None:
    if total_capacity < 0 or occupied_capacity < 0:
        raise ValueError("Shelter capacities cannot be negative.")
    if occupied_capacity > total_capacity:
        raise ValueError(
            f"occupied_capacity ({occupied_capacity}) cannot exceed total_capacity ({total_capacity})."
        )


def create_shelter(
    name: str,
    latitude: float,
    longitude: float,
    address: str,
    total_capacity: int,
    occupied_capacity: int = 0,
    shelter_type: str = "NIGHT_SHELTER",
    contact_number: str | None = None,
    is_active: bool = True,
    actor: User | None = None,
    session: Session | None = None,
) -> dict[str, Any]:
    """Create a new shelter record. Requires ADMIN role when actor is supplied."""
    if actor is not None:
        ensure_role(actor, {UserRole.ADMIN})
    lat, lon = validate_coordinates(latitude, longitude)
    _validate_capacities(total_capacity, occupied_capacity)

    if not name or len(name.strip()) < 2:
        raise ValueError("Shelter name must be at least 2 characters.")
    if not address or len(address.strip()) < 4:
        raise ValueError("Shelter address must be at least 4 characters.")

    with session_scope(session) as db:
        shelter = Shelter(
            name=name.strip(),
            shelter_type=shelter_type.strip().upper(),
            latitude=lat,
            longitude=lon,
            address=address.strip(),
            contact_number=contact_number.strip() if contact_number else None,
            total_capacity=total_capacity,
            occupied_capacity=occupied_capacity,
            is_active=is_active,
        )
        db.add(shelter)
        db.flush()
        return serialize_shelter(shelter)


def update_shelter(
    shelter_id: str,
    actor: User | None = None,
    total_capacity: int | None = None,
    occupied_capacity: int | None = None,
    is_active: bool | None = None,
    name: str | None = None,
    contact_number: str | None = None,
    address: str | None = None,
    session: Session | None = None,
) -> dict[str, Any]:
    """Update shelter attributes or capacity with strict bounds validation."""
    if actor is not None:
        ensure_role(actor, {UserRole.ADMIN})

    with session_scope(session) as db:
        shelter = db.get(Shelter, shelter_id)
        if shelter is None:
            raise LookupError(f"Shelter '{shelter_id}' not found.")

        new_total = shelter.total_capacity if total_capacity is None else total_capacity
        new_occupied = shelter.occupied_capacity if occupied_capacity is None else occupied_capacity
        _validate_capacities(new_total, new_occupied)

        shelter.total_capacity = new_total
        shelter.occupied_capacity = new_occupied
        if is_active is not None:
            shelter.is_active = is_active
        if name is not None:
            shelter.name = name.strip()
        if contact_number is not None:
            shelter.contact_number = contact_number.strip() or None
        if address is not None:
            shelter.address = address.strip()

        db.flush()
        return serialize_shelter(shelter)


def get_shelters(
    active_only: bool = True,
    session: Session | None = None,
) -> list[dict[str, Any]]:
    """List shelters ordered by name."""
    with session_scope(session) as db:
        stmt = select(Shelter)
        if active_only:
            stmt = stmt.where(Shelter.is_active.is_(True))
        stmt = stmt.order_by(Shelter.name.asc())
        shelters = db.scalars(stmt).all()
        return [serialize_shelter(s) for s in shelters]


def find_nearby_shelters(
    latitude: float,
    longitude: float,
    max_distance_km: float = 15.0,
    only_with_capacity: bool = True,
    limit: int = 10,
    session: Session | None = None,
) -> list[dict[str, Any]]:
    """Find active shelters near a coordinate, sorted by Haversine distance."""
    lat, lon = validate_coordinates(latitude, longitude)
    if max_distance_km <= 0:
        raise ValueError("max_distance_km must be positive.")

    with session_scope(session) as db:
        shelters = db.scalars(select(Shelter).where(Shelter.is_active.is_(True))).all()
        results: list[tuple[float, dict[str, Any]]] = []
        for s in shelters:
            if only_with_capacity and s.available_capacity <= 0:
                continue
            dist = haversine_distance_km(lat, lon, s.latitude, s.longitude)
            if dist <= max_distance_km:
                results.append((dist, serialize_shelter(s, distance_km=dist)))

        results.sort(key=lambda item: (item[0], -item[1]["available_capacity"]))
        return [item[1] for item in results[: max(1, limit)]]


def has_nearby_available_shelter(
    latitude: float,
    longitude: float,
    radius_km: float = 5.0,
    session: Session | None = None,
) -> bool:
    """Return True if at least one active shelter with free capacity exists within radius."""
    nearby = find_nearby_shelters(
        latitude=latitude,
        longitude=longitude,
        max_distance_km=radius_km,
        only_with_capacity=True,
        limit=1,
        session=session,
    )
    return len(nearby) > 0
