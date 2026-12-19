"""Tests for shelters, inventory shortages, and dashboard analytics."""

from __future__ import annotations

from datetime import timedelta

import pytest

from backend.authentication.permissions import AuthorizationError
from backend.database.models import EmergencyRequest, EmergencyStatus, InventoryItemType
from backend.services.analytics_service import get_dashboard_analytics
from backend.services.emergency_service import assign_volunteer, create_emergency, update_emergency_status
from backend.services.inventory_service import (
    get_shelter_inventory,
    identify_resource_shortages,
    upsert_inventory,
)
from backend.services.shelter_service import (
    create_shelter,
    find_nearby_shelters,
    get_shelters,
    update_shelter,
)
from backend.utils.helpers import utc_now


def test_shelter_capacity_validation(db_session, seeded_actors):
    admin = seeded_actors["admin"]
    with pytest.raises(ValueError, match="cannot exceed total_capacity"):
        create_shelter(
            name="Overflow Shelter",
            latitude=28.62,
            longitude=77.22,
            address="99 Overflow St",
            total_capacity=20,
            occupied_capacity=25,
            actor=admin,
            session=db_session,
        )

    shl = seeded_actors["shelter1"]
    updated = update_shelter(shl.id, actor=admin, occupied_capacity=30, session=db_session)
    assert updated["available_capacity"] == 20


def test_find_nearby_shelters(db_session, seeded_actors):
    nearby = find_nearby_shelters(28.6150, 77.2110, max_distance_km=5.0, session=db_session)
    assert len(nearby) == 1
    assert nearby[0]["id"] == seeded_actors["shelter1"].id
    assert nearby[0]["distance_km"] < 1.0


def test_inventory_upsert_and_shortages(db_session, seeded_actors):
    admin = seeded_actors["admin"]
    shl_id = seeded_actors["shelter1"].id

    upsert_inventory(shl_id, InventoryItemType.BLANKETS, 5, actor=admin, session=db_session)
    upsert_inventory(shl_id, InventoryItemType.FOOD, 100, actor=admin, session=db_session)

    inv = get_shelter_inventory(shl_id, session=db_session)
    assert "BLANKETS" in inv["shortages"]
    assert "FOOD" not in inv["shortages"]

    shortages = identify_resource_shortages(session=db_session)
    assert any(s["item_type"] == "BLANKETS" for s in shortages)


def test_dashboard_analytics_summary(db_session, seeded_actors):
    create_emergency(
        citizen_id=seeded_actors["citizen1"].id,
        latitude=28.61,
        longitude=77.21,
        description="Analytics sample request.",
        notify_admin=False,
        session=db_session,
    )
    upsert_inventory(
        seeded_actors["shelter1"].id,
        InventoryItemType.MEDICAL_SUPPLIES,
        2,
        actor=seeded_actors["admin"],
        session=db_session,
    )
    analytics = get_dashboard_analytics(session=db_session)
    assert analytics["emergencies"]["total"] == 1
    assert analytics["emergencies"]["pending"] == 1
    assert analytics["emergencies"]["average_resolution_minutes"] is None
    assert analytics["shelters"]["active_shelters"] == 1
    assert len(analytics["shortages"]) == 1


def test_create_list_shelters_active_filter_and_rbac(db_session, seeded_actors):
    admin = seeded_actors["admin"]
    cit1 = seeded_actors["citizen1"]

    with pytest.raises(AuthorizationError):
        create_shelter(
            name="Unauthorized Shelter",
            latitude=28.62,
            longitude=77.22,
            address="1 No Auth Rd",
            total_capacity=30,
            actor=cit1,
            session=db_session,
        )

    inactive = create_shelter(
        name="Inactive Overflow Shelter",
        latitude=28.64,
        longitude=77.24,
        address="50 Reserve Ave",
        total_capacity=40,
        occupied_capacity=5,
        is_active=False,
        actor=admin,
        session=db_session,
    )
    assert inactive["available_capacity"] == 35
    assert len(get_shelters(active_only=True, session=db_session)) == 1
    assert len(get_shelters(active_only=False, session=db_session)) == 2


def test_analytics_average_resolution_time(db_session, seeded_actors):
    admin = seeded_actors["admin"]
    vol1 = seeded_actors["vol1"]
    vol_u1 = seeded_actors["vol_user1"]

    req = create_emergency(
        citizen_id=seeded_actors["citizen1"].id,
        latitude=28.61,
        longitude=77.21,
        description="Resolved emergency for response-time KPI.",
        notify_admin=False,
        session=db_session,
    )
    assign_volunteer(req["id"], vol1.id, actor=admin, notify_volunteer=False, session=db_session)
    update_emergency_status(req["id"], EmergencyStatus.IN_PROGRESS, actor=vol_u1, session=db_session)
    update_emergency_status(req["id"], EmergencyStatus.RESOLVED, actor=vol_u1, session=db_session)

    # Backdate created_at by 30 minutes to assert deterministic average calculation
    orm_req = db_session.get(EmergencyRequest, req["id"])
    orm_req.created_at = utc_now() - timedelta(minutes=30)
    db_session.flush()

    analytics = get_dashboard_analytics(session=db_session)
    assert analytics["emergencies"]["resolved"] == 1
    assert analytics["emergencies"]["average_resolution_minutes"] is not None
    assert analytics["emergencies"]["average_resolution_minutes"] >= 29.0
