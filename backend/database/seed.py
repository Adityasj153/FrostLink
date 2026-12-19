"""Idempotent synthetic development seed data for FrostLink.

Contains NO real personal information. All names, emails, and phones are
fictitious placeholders for local development and demo purposes.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.authentication.password_service import hash_password
from backend.config.logging_config import get_logger
from backend.database.connection import init_db, session_scope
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

logger = get_logger("database.seed")


def seed_database(session: Session | None = None) -> dict[str, int]:
    """Populate synthetic sample records if the database is empty."""
    counts = {"users": 0, "volunteers": 0, "shelters": 0, "inventory": 0, "emergencies": 0}

    with session_scope(session) as db:
        existing_admin = db.scalar(select(User).where(User.email == "admin@frostlink.local"))
        if existing_admin is not None:
            logger.info("Seed skipped: database already contains sample records.")
            return counts

        admin = User(
            id="USR-ADMIN01",
            full_name="Coordinator Demo",
            email="admin@frostlink.local",
            phone="+910000000001",
            password_hash=hash_password("AdminDemo!2026"),
            role=UserRole.ADMIN,
        )
        citizen1 = User(
            id="USR-CIT001",
            full_name="Citizen Sample One",
            email="citizen1@frostlink.local",
            phone="+910000000011",
            password_hash=hash_password("CitizenDemo!2026"),
            role=UserRole.CITIZEN,
        )
        citizen2 = User(
            id="USR-CIT002",
            full_name="Citizen Sample Two",
            email="citizen2@frostlink.local",
            phone="+910000000012",
            password_hash=hash_password("CitizenDemo!2026"),
            role=UserRole.CITIZEN,
        )
        vol_user1 = User(
            id="USR-VOL001",
            full_name="Volunteer Sample Alpha",
            email="vol1@frostlink.local",
            phone="+910000000101",
            password_hash=hash_password("VolunteerDemo!2026"),
            role=UserRole.VOLUNTEER,
        )
        vol_user2 = User(
            id="USR-VOL002",
            full_name="Volunteer Sample Beta",
            email="vol2@frostlink.local",
            phone="+910000000102",
            password_hash=hash_password("VolunteerDemo!2026"),
            role=UserRole.VOLUNTEER,
        )
        db.add_all([admin, citizen1, citizen2, vol_user1, vol_user2])
        db.flush()
        counts["users"] = 5

        vol1 = Volunteer(
            id="VOL-01",
            user_id=vol_user1.id,
            skills=["first_aid", "blanket_distribution", "transport"],
            latitude=28.6155,
            longitude=77.2110,
            availability_status=AvailabilityStatus.AVAILABLE,
            active_task_count=0,
        )
        vol2 = Volunteer(
            id="VOL-02",
            user_id=vol_user2.id,
            skills=["medical", "shelter_coordination", "food_distribution"],
            latitude=28.6320,
            longitude=77.2240,
            availability_status=AvailabilityStatus.AVAILABLE,
            active_task_count=1,
        )
        db.add_all([vol1, vol2])
        db.flush()
        counts["volunteers"] = 2

        shelter1 = Shelter(
            id="SHL-01",
            name="Central Winter Relief Shelter",
            shelter_type="NIGHT_SHELTER",
            latitude=28.6180,
            longitude=77.2150,
            address="100 Demo Relief Road, Sector A",
            contact_number="+910000001001",
            total_capacity=120,
            occupied_capacity=78,
            is_active=True,
        )
        shelter2 = Shelter(
            id="SHL-02",
            name="North District Community Hall",
            shelter_type="EMERGENCY_CAMP",
            latitude=28.6450,
            longitude=77.2290,
            address="24 Sample Avenue, North Zone",
            contact_number="+910000001002",
            total_capacity=80,
            occupied_capacity=72,
            is_active=True,
        )
        db.add_all([shelter1, shelter2])
        db.flush()
        counts["shelters"] = 2

        inv_items = [
            Inventory(shelter_id=shelter1.id, item_type=InventoryItemType.BLANKETS, quantity=60),
            Inventory(shelter_id=shelter1.id, item_type=InventoryItemType.FOOD, quantity=110),
            Inventory(shelter_id=shelter1.id, item_type=InventoryItemType.CLOTHING, quantity=40),
            Inventory(shelter_id=shelter1.id, item_type=InventoryItemType.MEDICAL_SUPPLIES, quantity=22),
            Inventory(shelter_id=shelter2.id, item_type=InventoryItemType.BLANKETS, quantity=8),
            Inventory(shelter_id=shelter2.id, item_type=InventoryItemType.FOOD, quantity=18),
            Inventory(shelter_id=shelter2.id, item_type=InventoryItemType.CLOTHING, quantity=12),
            Inventory(shelter_id=shelter2.id, item_type=InventoryItemType.MEDICAL_SUPPLIES, quantity=5),
        ]
        db.add_all(inv_items)
        counts["inventory"] = len(inv_items)

        req1 = EmergencyRequest(
            id="ER-DEMO01",
            citizen_id=citizen1.id,
            latitude=28.6139,
            longitude=77.2090,
            description="Elderly family stranded outdoors without blankets near transit stop.",
            people_count=3,
            severity=5,
            vulnerable_person=True,
            priority_score=92,
            status=EmergencyStatus.PENDING,
        )
        req2 = EmergencyRequest(
            id="ER-DEMO02",
            citizen_id=citizen2.id,
            latitude=28.6304,
            longitude=77.2177,
            description="Two commuters needing warm clothing and temporary shelter overnight.",
            people_count=2,
            severity=3,
            vulnerable_person=False,
            priority_score=51,
            status=EmergencyStatus.ASSIGNED,
            assigned_volunteer_id=vol2.id,
        )
        db.add_all([req1, req2])
        db.flush()
        counts["emergencies"] = 2

        db.add_all(
            [
                EmergencyActivityLog(
                    request_id=req1.id,
                    actor_id=citizen1.id,
                    action="REQUEST_CREATED",
                    previous_status=None,
                    new_status=EmergencyStatus.PENDING.value,
                    description="Sample emergency request submitted (synthetic seed data).",
                ),
                EmergencyActivityLog(
                    request_id=req2.id,
                    actor_id=citizen2.id,
                    action="REQUEST_CREATED",
                    previous_status=None,
                    new_status=EmergencyStatus.PENDING.value,
                    description="Sample emergency request submitted (synthetic seed data).",
                ),
                EmergencyActivityLog(
                    request_id=req2.id,
                    actor_id=admin.id,
                    action="VOLUNTEER_ASSIGNED",
                    previous_status=EmergencyStatus.PENDING.value,
                    new_status=EmergencyStatus.ASSIGNED.value,
                    description="Assigned to VOL-02 (synthetic seed data).",
                ),
            ]
        )

    logger.info("Seeded development database", extra={"event": "db.seed", "counts": counts})
    return counts


if __name__ == "__main__":
    init_db()
    result = seed_database()
    print(f"Seed complete: {result}")
