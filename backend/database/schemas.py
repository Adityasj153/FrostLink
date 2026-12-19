"""Pydantic v2 schemas and standard response contracts for FrostLink services."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from backend.database.models import (
    AvailabilityStatus,
    EmergencyStatus,
    InventoryItemType,
    UserRole,
)


class ServiceResult(BaseModel):
    """Uniform response envelope returned by public service interfaces."""

    success: bool
    data: Any = None
    error: str | None = None
    error_code: str | None = None


class UserCreateInput(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=5, max_length=255)
    phone: str | None = Field(default=None, max_length=32)
    password: str = Field(min_length=8, max_length=128)
    role: UserRole = UserRole.CITIZEN


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    full_name: str
    email: str
    phone: str | None
    role: UserRole
    is_active: bool
    created_at: datetime


class EmergencyCreateInput(BaseModel):
    latitude: float = Field(ge=-90.0, le=90.0)
    longitude: float = Field(ge=-180.0, le=180.0)
    description: str = Field(min_length=5, max_length=2000)
    people_count: int = Field(default=1, ge=1, le=500)
    severity: int = Field(default=3, ge=1, le=5)
    vulnerable_person: bool = False
    image_url: str | None = Field(default=None, max_length=1024)
    idempotency_key: str | None = Field(default=None, max_length=128)


class EmergencyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    citizen_id: str
    latitude: float
    longitude: float
    description: str
    people_count: int
    severity: int
    vulnerable_person: bool
    image_url: str | None
    priority_score: int
    status: EmergencyStatus
    assigned_volunteer_id: str | None
    created_at: datetime
    updated_at: datetime
    resolved_at: datetime | None


class VolunteerRegisterInput(BaseModel):
    skills: list[str] = Field(default_factory=list)
    latitude: float = Field(ge=-90.0, le=90.0)
    longitude: float = Field(ge=-180.0, le=180.0)
    availability_status: AvailabilityStatus = AvailabilityStatus.AVAILABLE


class VolunteerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    skills: list[str]
    latitude: float
    longitude: float
    availability_status: AvailabilityStatus
    active_task_count: int
    created_at: datetime


class ShelterCreateInput(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    shelter_type: str = Field(default="NIGHT_SHELTER", max_length=80)
    latitude: float = Field(ge=-90.0, le=90.0)
    longitude: float = Field(ge=-180.0, le=180.0)
    address: str = Field(min_length=4, max_length=300)
    contact_number: str | None = Field(default=None, max_length=32)
    total_capacity: int = Field(ge=0, le=50000)
    occupied_capacity: int = Field(default=0, ge=0, le=50000)
    is_active: bool = True


class ShelterOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    shelter_type: str
    latitude: float
    longitude: float
    address: str
    contact_number: str | None
    total_capacity: int
    occupied_capacity: int
    is_active: bool
    available_capacity: int


class InventoryUpsertInput(BaseModel):
    shelter_id: str
    item_type: InventoryItemType
    quantity: int = Field(ge=0, le=1_000_000)


class ActivityLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    request_id: str
    actor_id: str | None
    action: str
    previous_status: str | None
    new_status: str | None
    description: str
    created_at: datetime
