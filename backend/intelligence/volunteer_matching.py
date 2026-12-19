"""Volunteer recommendation and matching engine using Haversine distance."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Any

from backend.database.models import AvailabilityStatus, EmergencyRequest, Volunteer
from backend.utils.geo_utils import estimate_road_distance_km, haversine_distance_km


def _normalize_skills(skills: Iterable[str] | None) -> set[str]:
    if not skills:
        return set()
    return {str(s).strip().lower() for s in skills if str(s).strip()}


def _infer_required_skills(request: EmergencyRequest, explicit: Iterable[str] | None) -> set[str]:
    if explicit:
        return _normalize_skills(explicit)
    inferred: set[str] = set()
    desc = (request.description or "").lower()
    if request.vulnerable_person or request.severity >= 4 or "medical" in desc or "elder" in desc or "injury" in desc:
        inferred.update({"medical", "first_aid"})
    if "blanket" in desc or "cold" in desc or "freeze" in desc:
        inferred.add("blanket_distribution")
    if "food" in desc or "hungry" in desc:
        inferred.add("food_distribution")
    if "shelter" in desc or "stranded" in desc:
        inferred.add("transport")
    return inferred


def score_volunteer_match(
    distance_km: float,
    availability: AvailabilityStatus,
    volunteer_skills: Iterable[str],
    required_skills: Iterable[str],
    active_task_count: int,
    max_radius_km: float = 25.0,
) -> tuple[int, dict[str, float]]:
    """Compute a transparent [0, 100] match score for a single volunteer candidate."""
    # Distance (max 45 pts)
    clamped_dist = max(0.0, min(distance_km, max_radius_km))
    distance_pts = (1.0 - clamped_dist / max_radius_km) * 45.0

    # Availability (max 25 pts)
    if availability == AvailabilityStatus.AVAILABLE:
        avail_pts = 25.0
    elif availability == AvailabilityStatus.BUSY:
        avail_pts = 8.0
    else:
        avail_pts = 0.0

    # Skills overlap (max 20 pts)
    req_set = _normalize_skills(required_skills)
    vol_set = _normalize_skills(volunteer_skills)
    if not req_set:
        skill_pts = 12.0 if vol_set else 6.0
    else:
        overlap = len(req_set & vol_set)
        skill_pts = (overlap / len(req_set)) * 20.0

    # Workload penalty (max 10 pts)
    workload_pts = max(0.0, 10.0 - max(0, active_task_count) * 3.0)

    total = int(round(max(0.0, min(100.0, distance_pts + avail_pts + skill_pts + workload_pts))))
    breakdown = {
        "distance_points": round(distance_pts, 2),
        "availability_points": round(avail_pts, 2),
        "skill_points": round(skill_pts, 2),
        "workload_points": round(workload_pts, 2),
    }
    return total, breakdown


def rank_volunteers_for_request(
    request: EmergencyRequest,
    volunteers: Sequence[Volunteer],
    required_skills: Iterable[str] | None = None,
    top_k: int = 5,
    max_distance_km: float = 50.0,
    include_unavailable: bool = False,
) -> dict[str, Any]:
    """Rank suitable volunteers for an emergency request.

    Administrators retain final assignment authority.
    """
    req_skills = _infer_required_skills(request, required_skills)
    candidates: list[dict[str, Any]] = []

    for vol in volunteers:
        if not include_unavailable and vol.availability_status != AvailabilityStatus.AVAILABLE:
            continue
        dist_km = haversine_distance_km(
            request.latitude, request.longitude, vol.latitude, vol.longitude
        )
        if dist_km > max_distance_km:
            continue

        match_score, breakdown = score_volunteer_match(
            distance_km=dist_km,
            availability=vol.availability_status,
            volunteer_skills=vol.skills or [],
            required_skills=req_skills,
            active_task_count=vol.active_task_count,
        )
        candidates.append(
            {
                "volunteer_id": vol.id,
                "user_id": vol.user_id,
                "distance_km": round(dist_km, 2),
                "estimated_travel_km": estimate_road_distance_km(dist_km),
                "availability": vol.availability_status.value,
                "active_task_count": vol.active_task_count,
                "skills": list(vol.skills or []),
                "match_score": match_score,
                "score_breakdown": breakdown,
            }
        )

    candidates.sort(
        key=lambda c: (-c["match_score"], c["distance_km"], c["active_task_count"])
    )
    return {
        "request_id": request.id,
        "required_skills": sorted(req_skills),
        "recommendations": candidates[: max(1, top_k)],
    }
