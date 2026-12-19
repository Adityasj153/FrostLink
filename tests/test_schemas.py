"""Validation tests for Pydantic v2 schemas in backend.database.schemas."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from backend.database.models import InventoryItemType, UserRole
from backend.database.schemas import (
    ActivityLogOut,
    EmergencyCreateInput,
    EmergencyOut,
    InventoryUpsertInput,
    ServiceResult,
    ShelterCreateInput,
    ShelterOut,
    UserCreateInput,
    UserOut,
    VolunteerOut,
    VolunteerRegisterInput,
)


def test_user_and_emergency_create_schemas_valid():
    user = UserCreateInput(
        full_name="Test Citizen",
        email="citizen@example.org",
        password="Password123",
        role=UserRole.CITIZEN,
    )
    assert user.role == UserRole.CITIZEN

    er = EmergencyCreateInput(
        latitude=28.6139,
        longitude=77.2090,
        description="Need blankets urgently",
        people_count=3,
        severity=5,
        vulnerable_person=True,
    )
    assert er.severity == 5


@pytest.mark.parametrize(
    "kwargs",
    [
        {"latitude": 95.0, "longitude": 77.2, "description": "Valid description"},
        {"latitude": 28.6, "longitude": -190.0, "description": "Valid description"},
        {"latitude": 28.6, "longitude": 77.2, "description": "abc"},
        {"latitude": 28.6, "longitude": 77.2, "description": "Valid desc", "severity": 6},
        {"latitude": 28.6, "longitude": 77.2, "description": "Valid desc", "people_count": 0},
    ],
)
def test_emergency_create_schema_rejects_invalid_inputs(kwargs):
    with pytest.raises(ValidationError):
        EmergencyCreateInput(**kwargs)


def test_shelter_volunteer_inventory_schemas_validation():
    shl = ShelterCreateInput(
        name="North Shelter",
        latitude=28.65,
        longitude=77.22,
        address="10 Main Road",
        total_capacity=100,
        occupied_capacity=20,
    )
    assert shl.is_active is True

    with pytest.raises(ValidationError):
        ShelterCreateInput(
            name="Bad Shelter",
            latitude=28.65,
            longitude=77.22,
            address="10 Main Road",
            total_capacity=-5,
        )

    vol = VolunteerRegisterInput(latitude=28.6, longitude=77.2, skills=["medical"])
    assert vol.skills == ["medical"]

    inv = InventoryUpsertInput(shelter_id="SHL-1", item_type=InventoryItemType.BLANKETS, quantity=25)
    assert inv.quantity == 25

    with pytest.raises(ValidationError):
        InventoryUpsertInput(shelter_id="SHL-1", item_type="INVALID_ITEM", quantity=10)


def test_output_serialization_from_orm(db_session, seeded_actors):
    user_out = UserOut.model_validate(seeded_actors["admin"])
    assert user_out.email == "admin@test.local"

    vol_out = VolunteerOut.model_validate(seeded_actors["vol1"])
    assert vol_out.id == "VOL-TEST-01"

    shl_out = ShelterOut.model_validate(seeded_actors["shelter1"])
    assert shl_out.available_capacity == 30

    envelope = ServiceResult(success=True, data=user_out.model_dump())
    assert envelope.success is True
    assert ActivityLogOut.model_fields.keys() >= {"id", "request_id", "action", "created_at"}
    assert EmergencyOut.model_fields.keys() >= {"id", "priority_score", "status"}
