"""Tests for RBAC permissions, end-to-end emergency workflow, idempotency, and concurrency."""

from __future__ import annotations

import pytest

from backend.authentication.auth_service import authenticate_user, get_current_user, register_user
from backend.authentication.permissions import AuthorizationError
from backend.database.models import EmergencyStatus, UserRole
from backend.services.emergency_service import (
    assign_volunteer,
    create_emergency,
    get_activity_history,
    get_emergency,
    list_emergencies,
    update_emergency_status,
)


def test_auth_register_login_and_token_resolution(db_session):
    created = register_user(
        full_name="New Citizen",
        email="new@test.local",
        password="Password123!",
        role=UserRole.CITIZEN,
        session=db_session,
    )
    assert created["role"] == "CITIZEN"

    login = authenticate_user("new@test.local", "Password123!", session=db_session)
    assert "token" in login
    user = get_current_user(login["token"], session=db_session)
    assert user.id == created["id"]


def test_end_to_end_emergency_workflow_and_audit_log(db_session, seeded_actors):
    admin = seeded_actors["admin"]
    cit1 = seeded_actors["citizen1"]
    vol_u1 = seeded_actors["vol_user1"]
    vol1 = seeded_actors["vol1"]

    # 1. Citizen creates emergency
    created = create_emergency(
        citizen_id=cit1.id,
        latitude=28.6139,
        longitude=77.2090,
        description="Elderly citizen without blankets in freezing wind.",
        people_count=2,
        severity=5,
        vulnerable_person=True,
        notify_admin=False,
        session=db_session,
    )
    req_id = created["id"]
    assert created["status"] == "PENDING"
    assert created["priority_score"] >= 90

    # 2. Admin assigns volunteer
    assigned = assign_volunteer(
        request_id=req_id,
        volunteer_id=vol1.id,
        actor=admin,
        notify_volunteer=False,
        session=db_session,
    )
    assert assigned["status"] == "ASSIGNED"
    assert assigned["assigned_volunteer_id"] == vol1.id

    # 3. Volunteer updates to IN_PROGRESS and then RESOLVED
    in_prog = update_emergency_status(
        request_id=req_id,
        new_status=EmergencyStatus.IN_PROGRESS,
        actor=vol_u1,
        note="En route with thermal blankets.",
        session=db_session,
    )
    assert in_prog["status"] == "IN_PROGRESS"

    resolved = update_emergency_status(
        request_id=req_id,
        new_status=EmergencyStatus.RESOLVED,
        actor=vol_u1,
        note="Delivered blankets and transported to shelter.",
        session=db_session,
    )
    assert resolved["status"] == "RESOLVED"
    assert resolved["resolved_at"] is not None

    # 4. Audit log contains full timeline
    history = get_activity_history(req_id, actor=admin, session=db_session)
    actions = [h["action"] for h in history]
    assert actions == ["REQUEST_CREATED", "VOLUNTEER_ASSIGNED", "STATUS_UPDATED", "STATUS_UPDATED"]

    # 5. Terminal state cannot be reopened
    with pytest.raises(ValueError, match="Invalid status transition"):
        update_emergency_status(
            request_id=req_id,
            new_status=EmergencyStatus.IN_PROGRESS,
            actor=admin,
            session=db_session,
        )


def test_role_permissions_block_unauthorized_access(db_session, seeded_actors):
    cit1 = seeded_actors["citizen1"]
    cit2 = seeded_actors["citizen2"]
    vol_u2 = seeded_actors["vol_user2"]

    created = create_emergency(
        citizen_id=cit1.id,
        latitude=28.61,
        longitude=77.21,
        description="Private request from citizen one.",
        notify_admin=False,
        session=db_session,
    )
    req_id = created["id"]

    # Citizen 2 cannot access Citizen 1's request
    with pytest.raises(AuthorizationError):
        get_emergency(req_id, actor=cit2, session=db_session)

    # Unassigned volunteer cannot access Citizen 1's request
    with pytest.raises(AuthorizationError):
        get_emergency(req_id, actor=vol_u2, session=db_session)

    # Listing scoped per citizen
    cit2_list = list_emergencies(actor=cit2, session=db_session)
    assert cit2_list == []

    # Non-admin cannot assign volunteer
    with pytest.raises(AuthorizationError):
        assign_volunteer(
            request_id=req_id,
            volunteer_id=seeded_actors["vol1"].id,
            actor=cit1,
            notify_volunteer=False,
            session=db_session,
        )


def test_duplicate_idempotency_key_returns_existing(db_session, seeded_actors):
    cit1 = seeded_actors["citizen1"]
    first = create_emergency(
        citizen_id=cit1.id,
        latitude=28.61,
        longitude=77.21,
        description="Same request sent twice.",
        idempotency_key="idem-key-001",
        notify_admin=False,
        session=db_session,
    )
    second = create_emergency(
        citizen_id=cit1.id,
        latitude=28.61,
        longitude=77.21,
        description="Same request sent twice.",
        idempotency_key="idem-key-001",
        notify_admin=False,
        session=db_session,
    )
    assert first["id"] == second["id"]
    assert second["duplicate"] is True


def test_double_assignment_prevented(db_session, seeded_actors):
    admin = seeded_actors["admin"]
    created = create_emergency(
        citizen_id=seeded_actors["citizen1"].id,
        latitude=28.61,
        longitude=77.21,
        description="Race condition assignment check.",
        notify_admin=False,
        session=db_session,
    )
    assign_volunteer(
        request_id=created["id"],
        volunteer_id=seeded_actors["vol1"].id,
        actor=admin,
        notify_volunteer=False,
        session=db_session,
    )
    with pytest.raises(ValueError, match="already in status ASSIGNED"):
        assign_volunteer(
            request_id=created["id"],
            volunteer_id=seeded_actors["vol2"].id,
            actor=admin,
            notify_volunteer=False,
            session=db_session,
        )


def test_list_emergencies_filters_scoping_and_waiting_time_ranking(db_session, seeded_actors):
    from datetime import timedelta

    from backend.database.models import EmergencyRequest
    from backend.utils.helpers import utc_now

    admin = seeded_actors["admin"]
    cit1 = seeded_actors["citizen1"]
    vol1 = seeded_actors["vol1"]
    vol_u1 = seeded_actors["vol_user1"]

    r_new = create_emergency(
        citizen_id=cit1.id,
        latitude=28.61,
        longitude=77.21,
        description="Fresh moderate request.",
        severity=3,
        people_count=1,
        vulnerable_person=False,
        notify_admin=False,
        session=db_session,
    )
    r_old = create_emergency(
        citizen_id=cit1.id,
        latitude=28.61,
        longitude=77.21,
        description="Older moderate request waiting long.",
        severity=3,
        people_count=1,
        vulnerable_person=False,
        notify_admin=False,
        session=db_session,
    )
    # Age r_old by 3 hours so waiting-time contribution boosts it above r_new
    orm_old = db_session.get(EmergencyRequest, r_old["id"])
    orm_old.created_at = utc_now() - timedelta(hours=3)
    db_session.flush()

    ranked = list_emergencies(
        actor=admin,
        status=EmergencyStatus.PENDING,
        recalculate_waiting_time=True,
        session=db_session,
    )
    assert [r["id"] for r in ranked] == [r_old["id"], r_new["id"]]
    assert ranked[0]["priority_score"] > ranked[1]["priority_score"]

    # Assign r_new to vol1 and verify volunteer scoping
    assign_volunteer(r_new["id"], vol1.id, actor=admin, notify_volunteer=False, session=db_session)
    vol_tasks = list_emergencies(actor=vol_u1, session=db_session)
    assert [r["id"] for r in vol_tasks] == [r_new["id"]]
    assert len(list_emergencies(actor=admin, status=EmergencyStatus.ASSIGNED, session=db_session)) == 1
