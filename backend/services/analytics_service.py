"""Operational analytics service for the Admin / NGO coordinator dashboard."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.database.connection import session_scope
from backend.database.models import (
    AvailabilityStatus,
    EmergencyRequest,
    EmergencyStatus,
    Shelter,
    Volunteer,
)
from backend.services.inventory_service import identify_resource_shortages
from backend.utils.helpers import ensure_utc


def get_dashboard_analytics(session: Session | None = None) -> dict[str, Any]:
    """Compute operational KPIs for the FrostLink coordination dashboard."""
    with session_scope(session) as db:
        # Emergency counts by status
        status_rows = db.execute(
            select(EmergencyRequest.status, func.count(EmergencyRequest.id)).group_by(
                EmergencyRequest.status
            )
        ).all()
        by_status = {status.value: count for status, count in status_rows}
        total_requests = sum(by_status.values())
        pending_count = by_status.get(EmergencyStatus.PENDING.value, 0)
        resolved_count = by_status.get(EmergencyStatus.RESOLVED.value, 0)

        # Average resolution time (minutes) for resolved emergencies
        resolved_rows = db.execute(
            select(EmergencyRequest.created_at, EmergencyRequest.resolved_at).where(
                EmergencyRequest.status == EmergencyStatus.RESOLVED,
                EmergencyRequest.resolved_at.is_not(None),
            )
        ).all()
        avg_response_minutes: float | None = None
        if resolved_rows:
            durations = [
                max(0.0, (ensure_utc(res_at) - ensure_utc(crt_at)).total_seconds() / 60.0)
                for crt_at, res_at in resolved_rows
            ]
            avg_response_minutes = round(sum(durations) / len(durations), 2)

        # Volunteer activity summary
        vol_rows = db.scalars(select(Volunteer)).all()
        vol_summary = {
            "total": len(vol_rows),
            "available": sum(1 for v in vol_rows if v.availability_status == AvailabilityStatus.AVAILABLE),
            "busy": sum(1 for v in vol_rows if v.availability_status == AvailabilityStatus.BUSY),
            "offline": sum(1 for v in vol_rows if v.availability_status == AvailabilityStatus.OFFLINE),
            "active_tasks": sum(v.active_task_count for v in vol_rows),
        }

        # Shelter occupancy summary
        shelters = db.scalars(select(Shelter).where(Shelter.is_active.is_(True))).all()
        total_cap = sum(s.total_capacity for s in shelters)
        occupied_cap = sum(s.occupied_capacity for s in shelters)
        occupancy_pct = round((occupied_cap / total_cap) * 100.0, 2) if total_cap > 0 else 0.0

        shelter_summary = {
            "active_shelters": len(shelters),
            "total_capacity": total_cap,
            "occupied_capacity": occupied_cap,
            "available_capacity": max(0, total_cap - occupied_cap),
            "occupancy_pct": occupancy_pct,
        }

        # Inventory shortages
        shortages = identify_resource_shortages(session=db)

        return {
            "emergencies": {
                "total": total_requests,
                "pending": pending_count,
                "assigned": by_status.get(EmergencyStatus.ASSIGNED.value, 0),
                "in_progress": by_status.get(EmergencyStatus.IN_PROGRESS.value, 0),
                "resolved": resolved_count,
                "cancelled": by_status.get(EmergencyStatus.CANCELLED.value, 0),
                "average_resolution_minutes": avg_response_minutes,
            },
            "volunteers": vol_summary,
            "shelters": shelter_summary,
            "shortages": shortages,
        }
