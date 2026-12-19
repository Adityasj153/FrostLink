"""Tests for database models, constraints, and seed idempotency."""

from __future__ import annotations

import pytest
from sqlalchemy.exc import IntegrityError

from backend.database.models import (
    EmergencyRequest,
    Inventory,
    InventoryItemType,
    Shelter,
    User,
    UserRole,
)
from backend.database.seed import seed_database


def test_user_unique_email_constraint(db_session):
    db_session.add(User(full_name="A", email="dup@test.local", role=UserRole.CITIZEN))
    db_session.commit()

    db_session.add(User(full_name="B", email="dup@test.local", role=UserRole.CITIZEN))
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_shelter_occupied_cannot_exceed_total(db_session):
    db_session.add(
        Shelter(
            name="Bad Shelter",
            latitude=28.6,
            longitude=77.2,
            address="1 Bad Way",
            total_capacity=10,
            occupied_capacity=15,
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_emergency_invalid_severity_rejected(db_session, seeded_actors):
    db_session.add(
        EmergencyRequest(
            citizen_id=seeded_actors["citizen1"].id,
            latitude=28.61,
            longitude=77.21,
            description="Invalid severity check",
            people_count=1,
            severity=9,
            vulnerable_person=False,
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_inventory_unique_shelter_item(db_session, seeded_actors):
    shelter = seeded_actors["shelter1"]
    db_session.add(
        Inventory(shelter_id=shelter.id, item_type=InventoryItemType.BLANKETS, quantity=10)
    )
    db_session.commit()

    db_session.add(
        Inventory(shelter_id=shelter.id, item_type=InventoryItemType.BLANKETS, quantity=20)
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_seed_database_is_idempotent(db_session):
    first = seed_database(session=db_session)
    assert first["users"] == 5
    assert first["shelters"] == 2
    assert first["emergencies"] == 2

    second = seed_database(session=db_session)
    assert second["users"] == 0
