"""Live PostgreSQL 16 integration tests (run when TEST_POSTGRES_URL is set).

Verifies the real SQL-migrated PostgreSQL schema (`001_initial_schema.sql`)
using Psycopg 3 and SQLAlchemy 2.0. Never runs silently against SQLite.
"""

from __future__ import annotations

import os

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from backend.database.connection import check_db_health, create_db_engine
from backend.database.models import (
    AvailabilityStatus,
    EmergencyActivityLog,
    EmergencyRequest,
    EmergencyStatus,
    Inventory,
    InventoryItemType,
    Shelter,
    User,
    UserRole,
    Volunteer,
)
from backend.database.seed import seed_database

PG_URL = os.environ.get("TEST_POSTGRES_URL", "").strip()

pytestmark = pytest.mark.skipif(
    not PG_URL,
    reason="Set TEST_POSTGRES_URL to run live PostgreSQL integration tests.",
)


@pytest.fixture()
def pg_engine():
    engine = create_db_engine(database_url=PG_URL)
    yield engine
    engine.dispose()


@pytest.fixture()
def pg_session(pg_engine):
    SessionFactory = sessionmaker(bind=pg_engine, autoflush=False, autocommit=False)
    session = SessionFactory()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


def test_postgres_health_and_psycopg3_dialect(pg_engine):
    health = check_db_health(pg_engine)
    assert health["status"] == "healthy"
    assert health["dialect"] == "postgresql"
    assert pg_engine.dialect.driver == "psycopg"


def test_postgres_migration_tables_exist(pg_engine):
    expected = {
        "users",
        "volunteers",
        "emergency_requests",
        "shelters",
        "inventory",
        "emergency_activity_log",
        "weather_observation_cache",
        "notifications",
    }
    inspector = inspect(pg_engine)
    actual = set(inspector.get_table_names(schema="public"))
    assert expected.issubset(actual)


def test_postgres_foreign_key_constraint(pg_session):
    bad_req = EmergencyRequest(
        id="ER-PG-BADFK",
        citizen_id="USR-DOES-NOT-EXIST",
        latitude=28.61,
        longitude=77.21,
        description="Should fail FK constraint in PostgreSQL.",
        people_count=1,
        severity=3,
    )
    pg_session.add(bad_req)
    with pytest.raises(IntegrityError):
        pg_session.flush()
    pg_session.rollback()


def test_postgres_unique_and_check_constraints(pg_session):
    # Check constraint: severity out of [1..5]
    u = User(
        id="USR-PG-CHK1",
        full_name="PG Check User",
        email="pgcheck@test.local",
        role=UserRole.CITIZEN,
    )
    pg_session.add(u)
    pg_session.flush()

    bad_sev = EmergencyRequest(
        id="ER-PG-BADSEV",
        citizen_id=u.id,
        latitude=28.61,
        longitude=77.21,
        description="Invalid severity check on PostgreSQL.",
        people_count=1,
        severity=7,
    )
    pg_session.add(bad_sev)
    with pytest.raises(IntegrityError):
        pg_session.flush()
    pg_session.rollback()

    # Re-add user and verify unique email constraint
    u1 = User(
        id="USR-PG-UQ1",
        full_name="PG Unique One",
        email="pguq@test.local",
        role=UserRole.CITIZEN,
    )
    u2 = User(
        id="USR-PG-UQ2",
        full_name="PG Unique Two",
        email="pguq@test.local",
        role=UserRole.CITIZEN,
    )
    pg_session.add(u1)
    pg_session.flush()
    pg_session.add(u2)
    with pytest.raises(IntegrityError):
        pg_session.flush()
    pg_session.rollback()

    # Check constraint: shelter occupied > total
    bad_shelter = Shelter(
        id="SHL-PG-BADCAP",
        name="Invalid Capacity Shelter",
        latitude=28.6,
        longitude=77.2,
        address="1 Bad St",
        total_capacity=10,
        occupied_capacity=20,
    )
    pg_session.add(bad_shelter)
    with pytest.raises(IntegrityError):
        pg_session.flush()
    pg_session.rollback()


def test_postgres_transaction_commit_and_rollback(pg_engine):
    SessionFactory = sessionmaker(bind=pg_engine, autoflush=False, autocommit=False)
    s1 = SessionFactory()
    try:
        s1.add(
            User(
                id="USR-PG-RB1",
                full_name="Rollback User",
                email="pgrb@test.local",
                role=UserRole.CITIZEN,
            )
        )
        s1.flush()
        s1.rollback()
    finally:
        s1.close()

    s2 = SessionFactory()
    try:
        assert s2.get(User, "USR-PG-RB1") is None
        # Now commit and verify persistence
        u = User(
            id="USR-PG-CMT1",
            full_name="Commit User",
            email="pgcmt@test.local",
            role=UserRole.CITIZEN,
        )
        s2.add(u)
        s2.commit()
    finally:
        s2.close()

    s3 = SessionFactory()
    try:
        assert s3.get(User, "USR-PG-CMT1") is not None
        s3.execute(text("DELETE FROM users WHERE id = 'USR-PG-CMT1'"))
        s3.commit()
    finally:
        s3.close()


def test_postgres_orm_seed_idempotency(pg_engine):
    SessionFactory = sessionmaker(bind=pg_engine, autoflush=False, autocommit=False)
    s = SessionFactory()
    try:
        # Clean synthetic seed rows first if present
        s.execute(text("DELETE FROM emergency_activity_log WHERE request_id IN ('ER-DEMO01', 'ER-DEMO02')"))
        s.execute(text("DELETE FROM emergency_requests WHERE id IN ('ER-DEMO01', 'ER-DEMO02')"))
        s.execute(text("DELETE FROM inventory WHERE shelter_id IN ('SHL-01', 'SHL-02')"))
        s.execute(text("DELETE FROM shelters WHERE id IN ('SHL-01', 'SHL-02')"))
        s.execute(text("DELETE FROM volunteers WHERE id IN ('VOL-01', 'VOL-02')"))
        s.execute(
            text(
                "DELETE FROM users WHERE email IN ("
                "'admin@frostlink.local','citizen1@frostlink.local',"
                "'citizen2@frostlink.local','vol1@frostlink.local','vol2@frostlink.local')"
            )
        )
        s.commit()

        first = seed_database(session=s)
        s.commit()
        assert first == {"users": 5, "volunteers": 2, "shelters": 2, "inventory": 8, "emergencies": 2}

        # Verify ORM roundtrip across models on PostgreSQL
        assert s.get(User, "USR-ADMIN01") is not None
        assert s.get(Volunteer, "VOL-01").availability_status == AvailabilityStatus.AVAILABLE
        assert s.get(Shelter, "SHL-01").available_capacity == 42
        assert s.get(EmergencyRequest, "ER-DEMO01").status == EmergencyStatus.PENDING
        inv = s.query(Inventory).filter_by(shelter_id="SHL-01", item_type=InventoryItemType.BLANKETS).one()
        assert inv.quantity == 60
        assert s.query(EmergencyActivityLog).filter_by(request_id="ER-DEMO01").count() == 1

        # Second seed call must be a no-op
        second = seed_database(session=s)
        s.commit()
        assert second == {"users": 0, "volunteers": 0, "shelters": 0, "inventory": 0, "emergencies": 0}
    finally:
        s.rollback()
        s.close()
