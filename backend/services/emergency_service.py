"""Core emergency request lifecycle, assignment concurrency control, and audit logging."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from backend.authentication.permissions import (
    ensure_can_access_emergency,
    ensure_can_update_emergency_status,
    ensure_role,
)
from backend.config.logging_config import get_logger
from backend.database.connection import session_scope
from backend.database.models import (
    AvailabilityStatus,
    EmergencyActivityLog,
    EmergencyRequest,
    EmergencyStatus,
    User,
    UserRole,
    Volunteer,
)
from backend.intelligence.priority_engine import calculate_priority_score
from backend.services.notification_service import (
    create_in_app_notification,
    notify_administrator,
    notify_admins_in_app,
    notify_assigned_volunteer,
)
from backend.services.shelter_service import has_nearby_available_shelter
from backend.utils.geo_utils import validate_coordinates
from backend.utils.helpers import (
    minutes_since,
    serialize_activity_log,
    serialize_emergency,
    utc_now,
)
from backend.utils.validators import validate_status_transition

logger = get_logger("services.emergency_service")


def _get_volunteer_for_user(db: Session, user: User) -> Volunteer | None:
    if user.role != UserRole.VOLUNTEER:
        return None
    return db.scalar(select(Volunteer).where(Volunteer.user_id == user.id))


def _record_activity(
    db: Session,
    request_id: str,
    actor_id: str | None,
    action: str,
    previous_status: str | None,
    new_status: str | None,
    description: str,
) -> None:
    db.add(
        EmergencyActivityLog(
            request_id=request_id,
            actor_id=actor_id,
            action=action,
            previous_status=previous_status,
            new_status=new_status,
            description=description,
        )
    )


def create_emergency(
    citizen_id: str,
    latitude: float,
    longitude: float,
    description: str,
    people_count: int = 1,
    severity: int = 3,
    vulnerable_person: bool = False,
    image_url: str | None = None,
    idempotency_key: str | None = None,
    notify_admin: bool = True,
    session: Session | None = None,
) -> dict[str, Any]:
    """Validate, score, persist, and log a new emergency request.

    Supports idempotency via ``idempotency_key`` to prevent duplicate submissions.
    """
    lat, lon = validate_coordinates(latitude, longitude)
    cleaned_desc = (description or "").strip()
    if len(cleaned_desc) < 5:
        raise ValueError("Emergency description must be at least 5 characters.")

    with session_scope(session) as db:
        # Duplicate / idempotency protection
        if idempotency_key:
            existing = db.scalar(
                select(EmergencyRequest).where(EmergencyRequest.idempotency_key == idempotency_key)
            )
            if existing is not None:
                logger.info(
                    "Duplicate emergency submission returned existing record",
                    extra={"event": "emergency.duplicate_skipped", "request_id": existing.id},
                )
                result = serialize_emergency(existing)
                result["duplicate"] = True
                return result

        citizen = db.get(User, citizen_id)
        if citizen is None:
            raise LookupError(f"Citizen user '{citizen_id}' not found.")

        nearby_shelter = has_nearby_available_shelter(lat, lon, radius_km=5.0, session=db)
        priority = calculate_priority_score(
            severity=severity,
            people_count=people_count,
            vulnerable_person=vulnerable_person,
            waiting_time_minutes=0.0,
            nearby_shelter_available=nearby_shelter,
        )

        req = EmergencyRequest(
            citizen_id=citizen_id,
            latitude=lat,
            longitude=lon,
            description=cleaned_desc,
            people_count=people_count,
            severity=severity,
            vulnerable_person=vulnerable_person,
            image_url=image_url,
            priority_score=priority["priority_score"],
            status=EmergencyStatus.PENDING,
            idempotency_key=idempotency_key,
        )
        db.add(req)
        db.flush()

        _record_activity(
            db,
            request_id=req.id,
            actor_id=citizen_id,
            action="REQUEST_CREATED",
            previous_status=None,
            new_status=EmergencyStatus.PENDING.value,
            description=(
                f"Emergency request submitted (severity={severity}, people={people_count}, "
                f"vulnerable={vulnerable_person}, priority={priority['priority_score']})."
            ),
        )
        p_level = priority["priority_level"]
        in_app_level = "CRITICAL" if p_level == "CRITICAL" else "WARNING" if p_level == "HIGH" else "INFO"
        create_in_app_notification(
            user_id=citizen_id,
            request_id=req.id,
            title=f"Request Received ({req.id})",
            message=(
                f"Your emergency request was submitted with priority {priority['priority_score']}/100 "
                f"({p_level}). A coordinator will assign help shortly."
            ),
            level="INFO",
            session=db,
        )
        if notify_admin:
            notify_admins_in_app(
                request_id=req.id,
                title=f"New {p_level} Emergency ({req.id})",
                message=(
                    f"Priority {priority['priority_score']}/100 • {people_count} person(s) "
                    f"at ({lat:.4f}, {lon:.4f}). Open Admin Command to assign a volunteer."
                ),
                level=in_app_level,
                session=db,
            )
        db.flush()

        payload = serialize_emergency(req)
        payload["priority_details"] = priority
        payload["duplicate"] = False

    logger.info(
        "Emergency request created",
        extra={
            "event": "emergency.created",
            "request_id": payload["id"],
            "priority_score": payload["priority_score"],
            "priority_level": priority["priority_level"],
        },
    )

    if notify_admin:
        notify_administrator(
            request_id=payload["id"],
            priority_score=payload["priority_score"],
            priority_level=priority["priority_level"],
        )

    return payload


def get_emergency(
    request_id: str,
    actor: User | None = None,
    recalculate_priority: bool = True,
    session: Session | None = None,
) -> dict[str, Any]:
    """Retrieve a single emergency request with record-level RBAC enforcement."""
    with session_scope(session) as db:
        req = db.get(EmergencyRequest, request_id)
        if req is None:
            raise LookupError(f"Emergency request '{request_id}' not found.")

        if actor is not None:
            vol_profile = _get_volunteer_for_user(db, actor)
            ensure_can_access_emergency(actor, req, vol_profile)

        payload = serialize_emergency(req)
        if recalculate_priority and req.status in {EmergencyStatus.PENDING, EmergencyStatus.ASSIGNED, EmergencyStatus.IN_PROGRESS}:
            nearby = has_nearby_available_shelter(req.latitude, req.longitude, radius_km=5.0, session=db)
            wait_mins = minutes_since(req.created_at)
            details = calculate_priority_score(
                severity=req.severity,
                people_count=req.people_count,
                vulnerable_person=req.vulnerable_person,
                waiting_time_minutes=wait_mins,
                nearby_shelter_available=nearby,
            )
            payload["dynamic_priority"] = details
        return payload


def list_emergencies(
    actor: User | None = None,
    status: EmergencyStatus | str | None = None,
    recalculate_waiting_time: bool = True,
    limit: int = 100,
    session: Session | None = None,
) -> list[dict[str, Any]]:
    """List emergency requests scoped by caller role and optionally filtered by status.

    Recalculates waiting-time priority contributions dynamically when ranking active requests.
    """
    status_filter = (
        status if isinstance(status, EmergencyStatus) else EmergencyStatus(str(status).upper())
        if status is not None
        else None
    )

    with session_scope(session) as db:
        stmt = select(EmergencyRequest)

        ensure_role(actor, {UserRole.ADMIN, UserRole.CITIZEN, UserRole.VOLUNTEER})
        if actor.role == UserRole.CITIZEN:
            stmt = stmt.where(EmergencyRequest.citizen_id == actor.id)
        elif actor.role == UserRole.VOLUNTEER:
            vol_profile = _get_volunteer_for_user(db, actor)
            if vol_profile is None:
                return []
            stmt = stmt.where(EmergencyRequest.assigned_volunteer_id == vol_profile.id)

        if status_filter is not None:
            stmt = stmt.where(EmergencyRequest.status == status_filter)

        stmt = stmt.order_by(EmergencyRequest.priority_score.desc(), EmergencyRequest.created_at.asc()).limit(limit)
        rows = db.scalars(stmt).all()

        results: list[dict[str, Any]] = []
        now = utc_now()
        for req in rows:
            item = serialize_emergency(req)
            if recalculate_waiting_time and req.status in {EmergencyStatus.PENDING, EmergencyStatus.ASSIGNED, EmergencyStatus.IN_PROGRESS}:
                nearby = has_nearby_available_shelter(req.latitude, req.longitude, radius_km=5.0, session=db)
                details = calculate_priority_score(
                    severity=req.severity,
                    people_count=req.people_count,
                    vulnerable_person=req.vulnerable_person,
                    waiting_time_minutes=minutes_since(req.created_at, now=now),
                    nearby_shelter_available=nearby,
                )
                item["priority_score"] = details["priority_score"]
                item["priority_level"] = details["priority_level"]
            results.append(item)

        if recalculate_waiting_time:
            results.sort(key=lambda r: (-r["priority_score"], r["created_at"]))
        return results


def assign_volunteer(
    request_id: str,
    volunteer_id: str,
    actor: User | None = None,
    notify_volunteer: bool = True,
    session: Session | None = None,
) -> dict[str, Any]:
    """Assign a volunteer atomically using a conditional UPDATE to prevent double assignments."""
    if actor is not None:
        ensure_role(actor, {UserRole.ADMIN})

    vol_phone: str | None = None
    priority_level = "HIGH"
    req_lat = 0.0
    req_lon = 0.0

    with session_scope(session) as db:
        req = db.get(EmergencyRequest, request_id)
        if req is None:
            raise LookupError(f"Emergency request '{request_id}' not found.")

        vol = db.get(Volunteer, volunteer_id)
        if vol is None:
            raise LookupError(f"Volunteer '{volunteer_id}' not found.")

        if vol.availability_status == AvailabilityStatus.OFFLINE:
            raise ValueError(f"Volunteer '{volunteer_id}' is currently OFFLINE and cannot be assigned.")

        # Conditional atomic UPDATE guarantees only one concurrent writer can claim PENDING.
        stmt = (
            update(EmergencyRequest)
            .where(
                EmergencyRequest.id == request_id,
                EmergencyRequest.status == EmergencyStatus.PENDING,
                EmergencyRequest.assigned_volunteer_id.is_(None),
            )
            .values(
                assigned_volunteer_id=volunteer_id,
                status=EmergencyStatus.ASSIGNED,
                updated_at=utc_now(),
            )
        )
        res = db.execute(stmt)
        if res.rowcount != 1:
            db.refresh(req)
            raise ValueError(
                f"Cannot assign request '{request_id}': already in status {req.status.value} "
                f"or assigned to {req.assigned_volunteer_id}."
            )

        # Update volunteer active task count atomically
        db.execute(
            update(Volunteer)
            .where(Volunteer.id == volunteer_id)
            .values(active_task_count=Volunteer.active_task_count + 1)
        )

        db.refresh(req)
        db.refresh(vol)

        _record_activity(
            db,
            request_id=req.id,
            actor_id=actor.id if actor else None,
            action="VOLUNTEER_ASSIGNED",
            previous_status=EmergencyStatus.PENDING.value,
            new_status=EmergencyStatus.ASSIGNED.value,
            description=f"Assigned volunteer {volunteer_id} by coordinator.",
        )
        priority_level = "CRITICAL" if req.priority_score >= 80 else "HIGH" if req.priority_score >= 60 else "MODERATE"
        if notify_volunteer:
            create_in_app_notification(
                user_id=vol.user_id,
                request_id=req.id,
                title=f"Assigned Mission ({req.id})",
                message=(
                    f"You were assigned to a {priority_level} emergency at "
                    f"({req.latitude:.4f}, {req.longitude:.4f}). Open Volunteer Hub to update progress."
                ),
                level="CRITICAL" if priority_level == "CRITICAL" else "WARNING",
                session=db,
            )
        create_in_app_notification(
            user_id=req.citizen_id,
            request_id=req.id,
            title=f"Help Assigned ({req.id})",
            message=f"Volunteer {volunteer_id} has been assigned to your request.",
            level="INFO",
            session=db,
        )
        db.flush()

        vol_user = db.get(User, vol.user_id)
        vol_phone = vol_user.phone if vol_user else None
        vol_email = vol_user.email if vol_user else None
        req_lat, req_lon = req.latitude, req.longitude
        payload = serialize_emergency(req)

    logger.info(
        "Volunteer assigned to emergency",
        extra={"event": "emergency.assigned", "request_id": request_id, "volunteer_id": volunteer_id},
    )

    if notify_volunteer:
        notify_assigned_volunteer(
            volunteer_phone=vol_phone,
            volunteer_email=vol_email,
            request_id=request_id,
            priority_level=priority_level,
            latitude=req_lat,
            longitude=req_lon,
        )

    return payload


def update_emergency_status(
    request_id: str,
    new_status: EmergencyStatus | str,
    actor: User | None = None,
    note: str = "",
    session: Session | None = None,
) -> dict[str, Any]:
    """Transition an emergency request to a new status with RBAC and state-machine guards."""
    target = new_status if isinstance(new_status, EmergencyStatus) else EmergencyStatus(str(new_status).upper())

    with session_scope(session) as db:
        req = db.get(EmergencyRequest, request_id)
        if req is None:
            raise LookupError(f"Emergency request '{request_id}' not found.")

        if actor is not None:
            vol_profile = _get_volunteer_for_user(db, actor)
            ensure_can_update_emergency_status(actor, req, target, vol_profile)

        previous = req.status
        validate_status_transition(previous, target)

        if previous == target:
            return serialize_emergency(req)

        req.status = target
        req.updated_at = utc_now()

        # Release volunteer active task count when resolved or cancelled
        if target in {EmergencyStatus.RESOLVED, EmergencyStatus.CANCELLED}:
            if target == EmergencyStatus.RESOLVED:
                req.resolved_at = utc_now()
            if req.assigned_volunteer_id:
                vol = db.get(Volunteer, req.assigned_volunteer_id)
                if vol is not None and vol.active_task_count > 0:
                    vol.active_task_count -= 1

        _record_activity(
            db,
            request_id=req.id,
            actor_id=actor.id if actor else None,
            action="STATUS_UPDATED",
            previous_status=previous.value,
            new_status=target.value,
            description=note.strip() or f"Status transitioned from {previous.value} to {target.value}.",
        )
        status_note = f" Note: {note.strip()}" if note.strip() else ""
        create_in_app_notification(
            user_id=req.citizen_id,
            request_id=req.id,
            title=f"Status Updated ({req.id})",
            message=f"Your request moved from {previous.value} to {target.value}.{status_note}",
            level="INFO" if target == EmergencyStatus.RESOLVED else "WARNING",
            session=db,
        )
        db.flush()

        payload = serialize_emergency(req)

    logger.info(
        "Emergency status updated",
        extra={
            "event": "emergency.status_updated",
            "request_id": request_id,
            "previous_status": previous.value,
            "new_status": target.value,
        },
    )
    return payload


def get_activity_history(
    request_id: str,
    actor: User | None = None,
    session: Session | None = None,
) -> list[dict[str, Any]]:
    """Return timestamped audit history for an emergency request."""
    with session_scope(session) as db:
        req = db.get(EmergencyRequest, request_id)
        if req is None:
            raise LookupError(f"Emergency request '{request_id}' not found.")

        if actor is not None:
            vol_profile = _get_volunteer_for_user(db, actor)
            ensure_can_access_emergency(actor, req, vol_profile)

        logs = db.scalars(
            select(EmergencyActivityLog)
            .where(EmergencyActivityLog.request_id == request_id)
            .order_by(EmergencyActivityLog.created_at.asc())
        ).all()
        return [serialize_activity_log(entry) for entry in logs]
