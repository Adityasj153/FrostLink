"""Unit tests for backend.services.volunteer_service."""

from __future__ import annotations

import pytest

from backend.authentication.permissions import AuthorizationError
from backend.database.models import AvailabilityStatus, EmergencyStatus, User, UserRole
from backend.services.emergency_service import assign_volunteer, create_emergency, update_emergency_status
from backend.services.volunteer_service import (
    get_volunteer_tasks,
    recommend_volunteers,
    register_volunteer,
    update_volunteer_availability,
    update_volunteer_profile,
)


def test_register_volunteer_promotes_citizen_and_rejects_duplicate(db_session, seeded_actors):
    cit1 = seeded_actors["citizen1"]
    admin = seeded_actors["admin"]

    vol = register_volunteer(
        user_id=cit1.id,
        latitude=28.62,
        longitude=77.22,
        skills=["First_Aid", "blanket_distribution", "first_aid"],
        availability_status=AvailabilityStatus.AVAILABLE,
        actor=admin,
        session=db_session,
    )
    assert vol["user_id"] == cit1.id
    assert vol["skills"] == ["blanket_distribution", "first_aid"]
    assert db_session.get(User, cit1.id).role == UserRole.VOLUNTEER

    with pytest.raises(ValueError, match="already registered"):
        register_volunteer(
            user_id=cit1.id,
            latitude=28.62,
            longitude=77.22,
            actor=admin,
            session=db_session,
        )


def test_register_volunteer_unauthorized_and_missing_user(db_session, seeded_actors):
    with pytest.raises(PermissionError):
        register_volunteer(
            user_id=seeded_actors["citizen2"].id,
            latitude=28.62,
            longitude=77.22,
            actor=seeded_actors["citizen1"],
            session=db_session,
        )

    with pytest.raises(LookupError):
        register_volunteer(
            user_id="USR-MISSING",
            latitude=28.62,
            longitude=77.22,
            actor=seeded_actors["admin"],
            session=db_session,
        )


def test_update_volunteer_profile_and_availability(db_session, seeded_actors):
    vol1 = seeded_actors["vol1"]
    vol_u1 = seeded_actors["vol_user1"]

    updated = update_volunteer_profile(
        volunteer_id=vol1.id,
        actor=vol_u1,
        skills=["medical", "rescue"],
        latitude=28.63,
        longitude=77.23,
        availability_status="BUSY",
        session=db_session,
    )
    assert updated["skills"] == ["medical", "rescue"]
    assert updated["latitude"] == 28.63
    assert updated["availability_status"] == "BUSY"

    toggled = update_volunteer_availability(
        volunteer_id=vol1.id,
        availability_status=AvailabilityStatus.AVAILABLE,
        actor=vol_u1,
        session=db_session,
    )
    assert toggled["availability_status"] == "AVAILABLE"

    with pytest.raises(PermissionError):
        update_volunteer_availability(
            volunteer_id=vol1.id,
            availability_status=AvailabilityStatus.OFFLINE,
            actor=seeded_actors["vol_user2"],
            session=db_session,
        )

    with pytest.raises(LookupError):
        update_volunteer_profile(volunteer_id="VOL-MISSING", session=db_session)


def test_get_volunteer_tasks_scoping_and_resolved_filter(db_session, seeded_actors):
    admin = seeded_actors["admin"]
    vol1 = seeded_actors["vol1"]
    vol_u1 = seeded_actors["vol_user1"]

    req = create_emergency(
        citizen_id=seeded_actors["citizen1"].id,
        latitude=28.61,
        longitude=77.21,
        description="Assigned task test emergency.",
        notify_admin=False,
        session=db_session,
    )
    assign_volunteer(req["id"], vol1.id, actor=admin, notify_volunteer=False, session=db_session)

    active_tasks = get_volunteer_tasks(vol1.id, actor=vol_u1, include_resolved=False, session=db_session)
    assert len(active_tasks) == 1
    assert active_tasks[0]["id"] == req["id"]

    update_emergency_status(req["id"], EmergencyStatus.IN_PROGRESS, actor=vol_u1, session=db_session)
    update_emergency_status(req["id"], EmergencyStatus.RESOLVED, actor=vol_u1, session=db_session)

    assert get_volunteer_tasks(vol1.id, actor=vol_u1, include_resolved=False, session=db_session) == []
    all_tasks = get_volunteer_tasks(vol1.id, actor=vol_u1, include_resolved=True, session=db_session)
    assert len(all_tasks) == 1

    with pytest.raises(PermissionError):
        get_volunteer_tasks(vol1.id, actor=seeded_actors["vol_user2"], session=db_session)

    with pytest.raises(LookupError):
        get_volunteer_tasks("VOL-MISSING", actor=admin, session=db_session)


def test_recommend_volunteers_wrapper_and_permissions(db_session, seeded_actors):
    admin = seeded_actors["admin"]
    req = create_emergency(
        citizen_id=seeded_actors["citizen1"].id,
        latitude=28.6140,
        longitude=77.2095,
        description="Medical emergency requiring blanket support.",
        severity=5,
        vulnerable_person=True,
        notify_admin=False,
        session=db_session,
    )
    recs = recommend_volunteers(req["id"], actor=admin, top_k=2, session=db_session)
    assert recs["request_id"] == req["id"]
    assert recs["recommendations"][0]["volunteer_id"] == seeded_actors["vol1"].id

    with pytest.raises(AuthorizationError):
        recommend_volunteers(req["id"], actor=seeded_actors["citizen1"], session=db_session)

    with pytest.raises(LookupError):
        recommend_volunteers("ER-MISSING", actor=admin, session=db_session)
