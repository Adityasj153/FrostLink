"""Explainable emergency priority scoring engine for FrostLink.

Decision-support system only — does not replace human emergency coordinators.
All input contributions are normalized/capped to prevent any single factor from
dominating unreasonably, and a documented critical override ensures severity-5
emergencies with vulnerable individuals receive immediate visibility.
"""

from __future__ import annotations

from typing import Any

from backend.config.settings import PriorityWeights, get_settings


def classify_priority_level(score: int) -> str:
    """Map numeric priority score [0..100] to a discrete operational level."""
    if score >= 80:
        return "CRITICAL"
    if score >= 60:
        return "HIGH"
    if score >= 35:
        return "MODERATE"
    return "LOW"


def calculate_priority_score(
    severity: int,
    people_count: int,
    vulnerable_person: bool,
    waiting_time_minutes: float = 0.0,
    nearby_shelter_available: bool = False,
    weights: PriorityWeights | None = None,
) -> dict[str, Any]:
    """Calculate an explainable priority score in [0, 100].

    Raises:
        ValueError: if any input is negative or outside valid bounds.
    """
    if not isinstance(severity, int) or isinstance(severity, bool) or not (1 <= severity <= 5):
        raise ValueError(f"severity must be an integer in [1, 5], got {severity!r}.")
    if not isinstance(people_count, int) or isinstance(people_count, bool) or people_count < 1:
        raise ValueError(f"people_count must be an integer >= 1, got {people_count!r}.")
    if not isinstance(vulnerable_person, bool):
        raise ValueError("vulnerable_person must be a boolean.")
    if waiting_time_minutes < 0:
        raise ValueError(f"waiting_time_minutes cannot be negative, got {waiting_time_minutes!r}.")

    w = weights or get_settings().priority_weights

    # Normalized & capped contributions
    severity_pts = (severity / 5.0) * w.severity_max_points
    capped_people = min(people_count, w.people_cap_count)
    people_pts = (capped_people / float(w.people_cap_count)) * w.people_max_points
    vulnerable_pts = w.vulnerable_points if vulnerable_person else 0.0
    capped_wait = min(float(waiting_time_minutes), w.waiting_cap_minutes)
    waiting_pts = (capped_wait / w.waiting_cap_minutes) * w.waiting_max_points
    shelter_pts = 0.0 if nearby_shelter_available else w.no_shelter_points

    raw_total = severity_pts + people_pts + vulnerable_pts + waiting_pts + shelter_pts
    score = int(round(max(0.0, min(100.0, raw_total))))

    # Documented critical-emergency override
    override_applied = False
    if severity >= w.critical_override_severity and vulnerable_person:
        if score < w.critical_override_min_score:
            score = w.critical_override_min_score
            override_applied = True

    return {
        "priority_score": score,
        "priority_level": classify_priority_level(score),
        "factors": {
            "severity": severity,
            "vulnerable_person": vulnerable_person,
            "people_count": people_count,
            "waiting_time_minutes": round(float(waiting_time_minutes), 1),
            "nearby_shelter_available": nearby_shelter_available,
        },
        "breakdown": {
            "severity_points": round(severity_pts, 2),
            "people_points": round(people_pts, 2),
            "vulnerable_points": round(vulnerable_pts, 2),
            "waiting_points": round(waiting_pts, 2),
            "no_shelter_points": round(shelter_pts, 2),
            "override_applied": override_applied,
        },
    }
