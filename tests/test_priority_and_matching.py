"""Tests for emergency priority scoring and Haversine volunteer matching."""

from __future__ import annotations

import pytest

from backend.database.models import AvailabilityStatus, EmergencyRequest, Volunteer
from backend.intelligence.priority_engine import calculate_priority_score
from backend.intelligence.volunteer_matching import rank_volunteers_for_request


def test_priority_critical_override_applies():
    res = calculate_priority_score(
        severity=5,
        people_count=1,
        vulnerable_person=True,
        waiting_time_minutes=0,
        nearby_shelter_available=True,
    )
    assert res["priority_score"] >= 90
    assert res["priority_level"] == "CRITICAL"
    assert res["breakdown"]["override_applied"] is True


def test_priority_caps_people_and_waiting_time():
    r1 = calculate_priority_score(
        severity=3, people_count=10, vulnerable_person=False, waiting_time_minutes=120
    )
    r2 = calculate_priority_score(
        severity=3, people_count=500, vulnerable_person=False, waiting_time_minutes=9999
    )
    assert r1["priority_score"] == r2["priority_score"]


@pytest.mark.parametrize(
    "kwargs",
    [
        {"severity": 0, "people_count": 1, "vulnerable_person": False},
        {"severity": 6, "people_count": 1, "vulnerable_person": False},
        {"severity": 3, "people_count": 0, "vulnerable_person": False},
        {"severity": 3, "people_count": 1, "vulnerable_person": False, "waiting_time_minutes": -5},
    ],
)
def test_priority_rejects_invalid_inputs(kwargs):
    with pytest.raises(ValueError):
        calculate_priority_score(**kwargs)


def test_volunteer_recommendation_ranks_closest_skilled_available_first():
    req = EmergencyRequest(
        id="ER-TEST-1",
        citizen_id="USR-1",
        latitude=28.6139,
        longitude=77.2090,
        description="Elderly person needs medical help and blanket",
        people_count=2,
        severity=5,
        vulnerable_person=True,
    )
    v_near = Volunteer(
        id="VOL-NEAR",
        user_id="U1",
        skills=["medical", "first_aid", "blanket_distribution"],
        latitude=28.6150,
        longitude=77.2100,
        availability_status=AvailabilityStatus.AVAILABLE,
        active_task_count=0,
    )
    v_far = Volunteer(
        id="VOL-FAR",
        user_id="U2",
        skills=["transport"],
        latitude=28.7000,
        longitude=77.3000,
        availability_status=AvailabilityStatus.AVAILABLE,
        active_task_count=2,
    )
    v_offline = Volunteer(
        id="VOL-OFF",
        user_id="U3",
        skills=["medical"],
        latitude=28.6140,
        longitude=77.2091,
        availability_status=AvailabilityStatus.OFFLINE,
        active_task_count=0,
    )

    ranked = rank_volunteers_for_request(req, [v_far, v_offline, v_near])
    ids = [r["volunteer_id"] for r in ranked["recommendations"]]
    assert ids == ["VOL-NEAR", "VOL-FAR"]
    assert ranked["recommendations"][0]["match_score"] > ranked["recommendations"][1]["match_score"]
