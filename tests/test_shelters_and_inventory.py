"""Tests for shelters, inventory shortages, and dashboard analytics."""

from __future__ import annotations

import pytest

from backend.database.models import InventoryItemType
from backend.services.analytics_service import get_dashboard_analytics
from backend.services.emergency_service import create_emergency
from backend.services.inventory_service import (
    get_shelter_inventory,
    identify_resource_shortages,
    upsert_inventory,
)
from backend.services.shelter_service import (
    create_shelter,
    find_nearby_shelters,
    update_shelter,
)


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
    assert analytics["shelters"]["active_shelters"] == 1
    assert len(analytics["shortages"]) == 1
