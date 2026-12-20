"""Frontend adapter and end-to-end workflow integration tests for FrostLink."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pytest
import streamlit as st

from backend.authentication.auth_service import (
    AuthenticationError,
    create_session_token,
    register_user,
)
from backend.authentication.permissions import AuthorizationError
from backend.config.settings import get_settings
from backend.database.connection import init_db, reset_engine
from backend.database.models import EmergencyStatus, UserRole
from utils import backend_client


@pytest.fixture(autouse=True)
def _isolated_frontend_env(tmp_path, monkeypatch):
    """Provide an isolated SQLite DB and clean Streamlit session_state per test."""
    db_file = tmp_path / "frontend_test.db"
    monkeypatch.setenv("APP_ENV", "TESTING")
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file}")
    monkeypatch.setenv("FROSTLINK_AUTO_SEED", "false")
    get_settings.cache_clear()
    reset_engine()
    init_db()
    st.session_state.clear()
    backend_client.bootstrap_database.clear()
    yield
    st.session_state.clear()
    backend_client.bootstrap_database.clear()
    reset_engine()
    get_settings.cache_clear()


def test_bootstrap_database_does_not_auto_seed_when_disabled(monkeypatch):
    monkeypatch.setenv("APP_ENV", "DEVELOPMENT")
    monkeypatch.setenv("FROSTLINK_AUTO_SEED", "false")
    get_settings.cache_clear()
    backend_client.bootstrap_database.clear()

    res = backend_client.bootstrap_database()
    assert res["health"]["status"] == "healthy"
    assert res["seed_counts"] is None


def test_bootstrap_database_never_seeds_in_production(monkeypatch):
    monkeypatch.setenv("APP_ENV", "PRODUCTION")
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@rds.example.com:5432/db")
    monkeypatch.setenv("AUTH_SECRET_KEY", "x" * 40)
    monkeypatch.setenv("FROSTLINK_AUTO_SEED", "true")
    get_settings.cache_clear()
    backend_client.bootstrap_database.clear()

    with patch("utils.backend_client.init_db"), patch("utils.backend_client.check_db_health", return_value={"status": "healthy"}):
        with patch("utils.backend_client.seed_database") as mock_seed:
            res = backend_client.bootstrap_database()
            mock_seed.assert_not_called()
            assert res["seed_counts"] is None


def test_signup_login_session_restore_and_logout():
    user = backend_client.signup_user(
        full_name="Asha Devi",
        email="asha@example.com",
        password="StrongPassword!1",
        role="CITIZEN",
    )
    assert user["email"] == "asha@example.com"
    assert "auth_token" in st.session_state

    restored = backend_client.get_session_user_dict()
    assert restored is not None
    assert restored["id"] == user["id"]

    actor = backend_client.get_session_actor()
    assert actor is not None
    assert actor.role == UserRole.CITIZEN

    backend_client.logout_user()
    assert backend_client.get_session_user_dict() is None
    assert backend_client.get_session_actor() is None


def test_invalid_login_and_expired_token_cleared():
    user = backend_client.signup_user("Test User", "test@example.com", "ValidPass!123")
    actor = backend_client.get_session_actor()
    backend_client.logout_user()

    with pytest.raises(AuthenticationError):
        backend_client.login_user("test@example.com", "WrongPass!123")

    expired = create_session_token(actor, ttl_minutes=-5)
    st.session_state["auth_token"] = expired
    assert backend_client.get_session_user_dict() is None
    assert "auth_token" not in st.session_state


def test_unauthenticated_emergency_and_volunteer_access_blocked():
    with pytest.raises(AuthorizationError):
        backend_client.list_emergencies(actor=None)

    with pytest.raises(AuthorizationError):
        backend_client.list_all_volunteers(actor=None)


def test_end_to_end_citizen_volunteer_admin_shelter_workflows():
    # 1. Citizen registers, submits emergency, views own history
    backend_client.signup_user("Citizen One", "c1@example.com", "CitizenPass!1", role="CITIZEN")
    c1_actor = backend_client.get_session_actor()
    em = backend_client.create_emergency(
        citizen_id=c1_actor.id,
        latitude=28.6315,
        longitude=77.2167,
        severity=4,
        people_count=2,
        description="Stranded near Connaught Place without blankets",
    )
    assert em["status"] == "PENDING"
    c1_list = backend_client.list_emergencies(actor=c1_actor)
    assert len(c1_list) == 1

    # Another citizen cannot see Citizen One's emergency
    backend_client.signup_user("Citizen Two", "c2@example.com", "CitizenPass!2", role="CITIZEN")
    c2_actor = backend_client.get_session_actor()
    assert backend_client.list_emergencies(actor=c2_actor) == []

    # 2. Volunteer registers profile & updates availability
    backend_client.signup_user("Vol One", "v1@example.com", "VolPass!123", role="VOLUNTEER")
    v1_actor = backend_client.get_session_actor()
    vol = backend_client.register_volunteer(
        actor=v1_actor,
        user_id=v1_actor.id,
        latitude=28.6320,
        longitude=77.2170,
        skills="medical,blankets",
    )
    assert vol["availability_status"] == "AVAILABLE"
    updated_vol = backend_client.update_volunteer_availability(vol["id"], "BUSY", actor=v1_actor)
    assert updated_vol["availability_status"] == "BUSY"
    backend_client.update_volunteer_availability(vol["id"], "AVAILABLE", actor=v1_actor)

    # 3. Admin views emergencies, assigns volunteer, creates shelter, updates inventory
    admin_user = register_user("Admin One", "admin1@example.com", "AdminPass!123", role=UserRole.ADMIN)
    backend_client.login_user("admin1@example.com", "AdminPass!123")
    admin_actor = backend_client.get_session_actor()
    assert admin_actor.id == admin_user["id"]

    assigned = backend_client.assign_volunteer(em["id"], vol["id"], actor=admin_actor)
    assert assigned["status"] == EmergencyStatus.ASSIGNED.value

    shelter = backend_client.create_shelter(
        actor=admin_actor,
        name="Night Shelter CP",
        address="Connaught Place",
        latitude=28.6315,
        longitude=77.2167,
        total_capacity=50,
        occupied_capacity=10,
    )
    assert shelter["available_capacity"] == 40
    inv = backend_client.upsert_inventory(
        shelter_id=shelter["id"],
        item_type=backend_client.INVENTORY_TYPES[0],
        quantity=25,
        actor=admin_actor,
    )
    assert inv["quantity"] == 25

    # Map adapters
    mapped_shelters = backend_client.shelters_for_map([shelter])
    assert mapped_shelters[0]["status"] == "Open"
    mapped_ems = backend_client.emergencies_for_map([assigned])
    assert mapped_ems[0]["request_id"] == em["id"]

    # Volunteer sees assigned task and updates status
    backend_client.login_user("v1@example.com", "VolPass!123")
    v1_actor = backend_client.get_session_actor()
    tasks = backend_client.get_volunteer_tasks(vol["id"], actor=v1_actor)
    assert len(tasks) == 1
    in_prog = backend_client.update_emergency_status(em["id"], EmergencyStatus.IN_PROGRESS, actor=v1_actor)
    assert in_prog["status"] == "IN_PROGRESS"


def test_weather_and_ml_response_with_fallback():
    res = backend_client.get_weather_risk(28.6139, 77.2090, allow_simulated_fallback=True)
    assert "observation" in res
    assert "risk" in res
    assert res["risk"]["risk_level"] in {"LOW", "MODERATE", "HIGH", "CRITICAL"}
