"""Shared pytest fixtures using an isolated in-memory SQLite database."""

from __future__ import annotations

import os

os.environ["APP_ENV"] = "TESTING"
os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["TWILIO_ENABLED"] = "false"
os.environ["CLOUDWATCH_ENABLED"] = "false"
os.environ["STRANDS_AGENT_ENABLED"] = "false"

import pytest
from sqlalchemy.orm import Session

from backend.authentication.password_service import hash_password
from backend.database.connection import create_db_engine, init_db, reset_engine
from backend.database.models import (
    AvailabilityStatus,
    Shelter,
    User,
    UserRole,
    Volunteer,
)


@pytest.fixture()
def db_session():
    """Provide a fresh, isolated database session per test function."""
    engine = create_db_engine(database_url="sqlite:///:memory:")
    reset_engine(engine)
    init_db(engine)
    from backend.database.connection import get_session

    session: Session = get_session()
    try:
        yield session
    finally:
        session.close()
        reset_engine(None)
        engine.dispose()


@pytest.fixture()
def seeded_actors(db_session: Session):
    """Create one admin, two citizens, and two volunteers for workflow tests."""
    admin = User(
        id="USR-TEST-ADMIN",
        full_name="Test Admin",
        email="admin@test.local",
        phone="+910000000001",
        password_hash=hash_password("StrongPass123"),
        role=UserRole.ADMIN,
    )
    cit1 = User(
        id="USR-TEST-CIT1",
        full_name="Test Citizen One",
        email="cit1@test.local",
        phone="+910000000011",
        password_hash=hash_password("StrongPass123"),
        role=UserRole.CITIZEN,
    )
    cit2 = User(
        id="USR-TEST-CIT2",
        full_name="Test Citizen Two",
        email="cit2@test.local",
        phone="+910000000012",
        password_hash=hash_password("StrongPass123"),
        role=UserRole.CITIZEN,
    )
    vol_u1 = User(
        id="USR-TEST-VOL1",
        full_name="Test Volunteer One",
        email="vol1@test.local",
        phone="+910000000101",
        password_hash=hash_password("StrongPass123"),
        role=UserRole.VOLUNTEER,
    )
    vol_u2 = User(
        id="USR-TEST-VOL2",
        full_name="Test Volunteer Two",
        email="vol2@test.local",
        phone="+910000000102",
        password_hash=hash_password("StrongPass123"),
        role=UserRole.VOLUNTEER,
    )
    db_session.add_all([admin, cit1, cit2, vol_u1, vol_u2])
    db_session.flush()

    vol1 = Volunteer(
        id="VOL-TEST-01",
        user_id=vol_u1.id,
        skills=["medical", "first_aid", "blanket_distribution"],
        latitude=28.6150,
        longitude=77.2100,
        availability_status=AvailabilityStatus.AVAILABLE,
        active_task_count=0,
    )
    vol2 = Volunteer(
        id="VOL-TEST-02",
        user_id=vol_u2.id,
        skills=["transport"],
        latitude=28.6800,
        longitude=77.2900,
        availability_status=AvailabilityStatus.AVAILABLE,
        active_task_count=2,
    )
    shelter1 = Shelter(
        id="SHL-TEST-01",
        name="Central Test Shelter",
        shelter_type="NIGHT_SHELTER",
        latitude=28.6160,
        longitude=77.2120,
        address="1 Test Road",
        contact_number="+910000001001",
        total_capacity=50,
        occupied_capacity=20,
        is_active=True,
    )
    db_session.add_all([vol1, vol2, shelter1])
    db_session.commit()

    return {
        "admin": admin,
        "citizen1": cit1,
        "citizen2": cit2,
        "vol_user1": vol_u1,
        "vol_user2": vol_u2,
        "vol1": vol1,
        "vol2": vol2,
        "shelter1": shelter1,
    }
