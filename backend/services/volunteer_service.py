"""Volunteer profile, availability, task retrieval, and recommendation service."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.authentication.permissions import ensure_role
from backend.database.connection import session_scope
from backend.database.models import (
    AvailabilityStatus,
    EmergencyRequest,
    EmergencyStatus,
    User,
    UserRole,
    Volunteer,
)
from backend.intelligence.volunteer_matching import rank_volunteers_for_request
from backend.utils.geo_utils import validate_coordinates
from backend.utils.helpers import serialize_emergency, serialize_volunteer


def _parse_availability(status: AvailabilityStatus | str) -> AvailabilityStatus:
    if isinstance(status, AvailabilityStatus):
        return status
    return AvailabilityStatus(str(status).strip().upper())


def register_volunteer(
    user_id: str,
    latitude: float,
    longitude: float,
    skills: list[str] | None = None,
    availability_status: AvailabilityStatus | str = AvailabilityStatus.AVAILABLE,
    actor: User | None = None,
    session: Session | None = None,
) -> dict[str, Any]:
    """Create a volunteer profile linked to an existing User."""
    if actor is not None and actor.role != UserRole.ADMIN and actor.id != user_id:
        raise PermissionError("You may only register a volunteer profile for yourself.")

    lat, lon = validate_coordinates(latitude, longitude)
    avail = _parse_availability(availability_status)
    clean_skills = sorted({str(s).strip().lower() for s in (skills or []) if str(s).strip()})

    with session_scope(session) as db:
        user = db.get(User, user_id)
        if user is None:
            raise LookupError(f"User '{user_id}' not found.")

        existing = db.scalar(select(Volunteer).where(Volunteer.user_id == user_id))
        if existing is not None:
            raise ValueError(f"User '{user_id}' is already registered as a volunteer.")

        if user.role == UserRole.CITIZEN:
            user.role = UserRole.VOLUNTEER

        vol = Volunteer(
            user_id=user_id,
            skills=clean_skills,
            latitude=lat,
            longitude=lon,
            availability_status=avail,
            active_task_count=0,
        )
        db.add(vol)
        db.flush()
        return serialize_volunteer(vol)


def update_volunteer_profile(
    volunteer_id: str,
    actor: User | None = None,
    skills: list[str] | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
    availability_status: AvailabilityStatus | str | None = None,
    session: Session | None = None,
) -> dict[str, Any]:
    """Update a volunteer's skills, location, or availability status."""
    with session_scope(session) as db:
        vol = db.get(Volunteer, volunteer_id)
        if vol is None:
            raise LookupError(f"Volunteer '{volunteer_id}' not found.")

        if actor is not None and actor.role != UserRole.ADMIN and actor.id != vol.user_id:
            raise PermissionError("You may only update your own volunteer profile.")

        if skills is not None:
            vol.skills = sorted({str(s).strip().lower() for s in skills if str(s).strip()})
        if latitude is not None and longitude is not None:
            vol.latitude, vol.longitude = validate_coordinates(latitude, longitude)
        if availability_status is not None:
            vol.availability_status = _parse_availability(availability_status)

        db.flush()
        return serialize_volunteer(vol)


def update_volunteer_availability(
    volunteer_id: str,
    availability_status: AvailabilityStatus | str,
    actor: User | None = None,
    session: Session | None = None,
) -> dict[str, Any]:
    """Convenience wrapper to toggle a volunteer's availability status."""
    return update_volunteer_profile(
        volunteer_id=volunteer_id,
        actor=actor,
        availability_status=availability_status,
        session=session,
    )


def get_volunteer_tasks(
    volunteer_id: str,
    actor: User | None = None,
    include_resolved: bool = False,
    session: Session | None = None,
) -> list[dict[str, Any]]:
    """Retrieve emergency requests assigned to a volunteer."""
    with session_scope(session) as db:
        vol = db.get(Volunteer, volunteer_id)
        if vol is None:
            raise LookupError(f"Volunteer '{volunteer_id}' not found.")

        if actor is not None and actor.role != UserRole.ADMIN and actor.id != vol.user_id:
            raise PermissionError("Volunteers may only view their own assigned tasks.")

        stmt = select(EmergencyRequest).where(EmergencyRequest.assigned_volunteer_id == volunteer_id)
        if not include_resolved:
            stmt = stmt.where(
                EmergencyRequest.status.in_([EmergencyStatus.ASSIGNED, EmergencyStatus.IN_PROGRESS])
            )
        stmt = stmt.order_by(EmergencyRequest.priority_score.desc(), EmergencyRequest.created_at.asc())
        return [serialize_emergency(req) for req in db.scalars(stmt).all()]


def recommend_volunteers(
    request_id: str,
    actor: User | None = None,
    required_skills: list[str] | None = None,
    top_k: int = 5,
    max_distance_km: float = 50.0,
    session: Session | None = None,
) -> dict[str, Any]:
    """Return ranked volunteer recommendations for an emergency request.

    Requires ADMIN role when actor is supplied.
    """
    if actor is not None:
        ensure_role(actor, {UserRole.ADMIN})

    with session_scope(session) as db:
        req = db.get(EmergencyRequest, request_id)
        if req is None:
            raise LookupError(f"Emergency request '{request_id}' not found.")

        volunteers = db.scalars(select(Volunteer)).all()
        return rank_volunteers_for_request(
            request=req,
            volunteers=volunteers,
            required_skills=required_skills,
            top_k=top_k,
            max_distance_km=max_distance_km,
        )
