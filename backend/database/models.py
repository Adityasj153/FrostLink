"""SQLAlchemy 2.0 ORM models for FrostLink."""

from __future__ import annotations

import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    """Return timezone-aware current UTC datetime."""
    return datetime.now(timezone.utc)


def new_id(prefix: str) -> str:
    """Generate a readable, unique string identifier."""
    return f"{prefix}-{uuid.uuid4().hex[:10].upper()}"


class Base(DeclarativeBase):
    """Declarative base for all FrostLink ORM models."""


class UserRole(str, enum.Enum):
    CITIZEN = "CITIZEN"
    VOLUNTEER = "VOLUNTEER"
    ADMIN = "ADMIN"


class EmergencyStatus(str, enum.Enum):
    PENDING = "PENDING"
    ASSIGNED = "ASSIGNED"
    IN_PROGRESS = "IN_PROGRESS"
    RESOLVED = "RESOLVED"
    CANCELLED = "CANCELLED"


class AvailabilityStatus(str, enum.Enum):
    AVAILABLE = "AVAILABLE"
    BUSY = "BUSY"
    OFFLINE = "OFFLINE"


class InventoryItemType(str, enum.Enum):
    BLANKETS = "BLANKETS"
    FOOD = "FOOD"
    CLOTHING = "CLOTHING"
    MEDICAL_SUPPLIES = "MEDICAL_SUPPLIES"


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: new_id("USR"))
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False, unique=True, index=True)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    external_identity_ref: Mapped[str | None] = mapped_column(String(255), nullable=True, unique=True)
    role: Mapped[UserRole] = mapped_column(
        Enum(UserRole, name="user_role", native_enum=False),
        nullable=False,
        default=UserRole.CITIZEN,
        index=True,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    volunteer_profile: Mapped[Volunteer | None] = relationship(
        "Volunteer", back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    submitted_requests: Mapped[list[EmergencyRequest]] = relationship(
        "EmergencyRequest", back_populates="citizen", foreign_keys="EmergencyRequest.citizen_id"
    )
    activity_logs: Mapped[list[EmergencyActivityLog]] = relationship(
        "EmergencyActivityLog", back_populates="actor"
    )

    def __repr__(self) -> str:
        return f"<User id={self.id} email={self.email} role={self.role.value}>"


class Volunteer(Base):
    __tablename__ = "volunteers"
    __table_args__ = (
        CheckConstraint("active_task_count >= 0", name="ck_volunteers_active_task_nonneg"),
        CheckConstraint("latitude >= -90 AND latitude <= 90", name="ck_volunteers_lat_range"),
        CheckConstraint("longitude >= -180 AND longitude <= 180", name="ck_volunteers_lon_range"),
        Index("ix_volunteers_avail_tasks", "availability_status", "active_task_count"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: new_id("VOL"))
    user_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True, index=True
    )
    skills: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    availability_status: Mapped[AvailabilityStatus] = mapped_column(
        Enum(AvailabilityStatus, name="availability_status", native_enum=False),
        nullable=False,
        default=AvailabilityStatus.AVAILABLE,
        index=True,
    )
    active_task_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    user: Mapped[User] = relationship("User", back_populates="volunteer_profile")
    assigned_requests: Mapped[list[EmergencyRequest]] = relationship(
        "EmergencyRequest",
        back_populates="assigned_volunteer",
        foreign_keys="EmergencyRequest.assigned_volunteer_id",
    )

    def __repr__(self) -> str:
        return f"<Volunteer id={self.id} user_id={self.user_id} status={self.availability_status.value}>"


class EmergencyRequest(Base):
    __tablename__ = "emergency_requests"
    __table_args__ = (
        CheckConstraint("latitude >= -90 AND latitude <= 90", name="ck_emergency_lat_range"),
        CheckConstraint("longitude >= -180 AND longitude <= 180", name="ck_emergency_lon_range"),
        CheckConstraint("people_count >= 1", name="ck_emergency_people_positive"),
        CheckConstraint("severity >= 1 AND severity <= 5", name="ck_emergency_severity_range"),
        CheckConstraint("priority_score >= 0 AND priority_score <= 100", name="ck_emergency_priority_range"),
        Index("ix_emergency_status_priority", "status", "priority_score"),
        Index("ix_emergency_citizen_created", "citizen_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: new_id("ER"))
    citizen_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    people_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    severity: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    vulnerable_person: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    image_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    priority_score: Mapped[int] = mapped_column(Integer, nullable=False, default=0, index=True)
    status: Mapped[EmergencyStatus] = mapped_column(
        Enum(EmergencyStatus, name="emergency_status", native_enum=False),
        nullable=False,
        default=EmergencyStatus.PENDING,
        index=True,
    )
    assigned_volunteer_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("volunteers.id", ondelete="SET NULL"), nullable=True, index=True
    )
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True, unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    citizen: Mapped[User] = relationship(
        "User", back_populates="submitted_requests", foreign_keys=[citizen_id]
    )
    assigned_volunteer: Mapped[Volunteer | None] = relationship(
        "Volunteer", back_populates="assigned_requests", foreign_keys=[assigned_volunteer_id]
    )
    activity_logs: Mapped[list[EmergencyActivityLog]] = relationship(
        "EmergencyActivityLog",
        back_populates="request",
        cascade="all, delete-orphan",
        order_by="EmergencyActivityLog.created_at.asc()",
    )

    def __repr__(self) -> str:
        return f"<EmergencyRequest id={self.id} status={self.status.value} priority={self.priority_score}>"


class Shelter(Base):
    __tablename__ = "shelters"
    __table_args__ = (
        CheckConstraint("latitude >= -90 AND latitude <= 90", name="ck_shelters_lat_range"),
        CheckConstraint("longitude >= -180 AND longitude <= 180", name="ck_shelters_lon_range"),
        CheckConstraint("total_capacity >= 0", name="ck_shelters_total_cap_nonneg"),
        CheckConstraint("occupied_capacity >= 0", name="ck_shelters_occupied_cap_nonneg"),
        CheckConstraint("occupied_capacity <= total_capacity", name="ck_shelters_occupied_le_total"),
        Index("ix_shelters_active_coords", "is_active", "latitude", "longitude"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: new_id("SHL"))
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    shelter_type: Mapped[str] = mapped_column(String(80), nullable=False, default="NIGHT_SHELTER")
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    address: Mapped[str] = mapped_column(String(300), nullable=False)
    contact_number: Mapped[str | None] = mapped_column(String(32), nullable=True)
    total_capacity: Mapped[int] = mapped_column(Integer, nullable=False, default=50)
    occupied_capacity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)

    inventory_items: Mapped[list[Inventory]] = relationship(
        "Inventory", back_populates="shelter", cascade="all, delete-orphan"
    )

    @property
    def available_capacity(self) -> int:
        return max(0, self.total_capacity - self.occupied_capacity)

    def __repr__(self) -> str:
        return f"<Shelter id={self.id} name={self.name} cap={self.occupied_capacity}/{self.total_capacity}>"


class Inventory(Base):
    __tablename__ = "inventory"
    __table_args__ = (
        UniqueConstraint("shelter_id", "item_type", name="uq_inventory_shelter_item"),
        CheckConstraint("quantity >= 0", name="ck_inventory_quantity_nonneg"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: new_id("INV"))
    shelter_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("shelters.id", ondelete="CASCADE"), nullable=False, index=True
    )
    item_type: Mapped[InventoryItemType] = mapped_column(
        Enum(InventoryItemType, name="inventory_item_type", native_enum=False),
        nullable=False,
        index=True,
    )
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    shelter: Mapped[Shelter] = relationship("Shelter", back_populates="inventory_items")

    def __repr__(self) -> str:
        return f"<Inventory shelter_id={self.shelter_id} item={self.item_type.value} qty={self.quantity}>"


class EmergencyActivityLog(Base):
    __tablename__ = "emergency_activity_log"
    __table_args__ = (Index("ix_activity_request_created", "request_id", "created_at"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: new_id("LOG"))
    request_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("emergency_requests.id", ondelete="CASCADE"), nullable=False, index=True
    )
    actor_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    previous_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    new_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    request: Mapped[EmergencyRequest] = relationship("EmergencyRequest", back_populates="activity_logs")
    actor: Mapped[User | None] = relationship("User", back_populates="activity_logs")

    def __repr__(self) -> str:
        return f"<EmergencyActivityLog request_id={self.request_id} action={self.action}>"


class WeatherObservationCache(Base):
    """Caches weather observations to reduce OpenWeather API calls and enable auditing."""

    __tablename__ = "weather_observation_cache"
    __table_args__ = (Index("ix_weather_cache_key_time", "location_key", "observed_at"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: new_id("WTH"))
    location_key: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    location_name: Mapped[str] = mapped_column(String(160), nullable=False)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    temperature_c: Mapped[float] = mapped_column(Float, nullable=False)
    wind_speed_ms: Mapped[float] = mapped_column(Float, nullable=False)
    humidity_pct: Mapped[float] = mapped_column(Float, nullable=False)
    weather_condition: Mapped[str] = mapped_column(String(120), nullable=False)
    data_source: Mapped[str] = mapped_column(String(32), nullable=False, default="OBSERVED")
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class Notification(Base):
    """Persistent in-app notification inbox record visible inside the FrostLink UI."""

    __tablename__ = "notifications"
    __table_args__ = (
        Index("ix_notifications_user_read_created", "user_id", "is_read", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: new_id("NTF"))
    user_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    request_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("emergency_requests.id", ondelete="SET NULL"), nullable=True, index=True
    )
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    level: Mapped[str] = mapped_column(String(24), nullable=False, default="INFO")
    channel: Mapped[str] = mapped_column(String(24), nullable=False, default="IN_APP")
    delivery_status: Mapped[str] = mapped_column(String(24), nullable=False, default="DELIVERED")
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    def __repr__(self) -> str:
        return f"<Notification id={self.id} user_id={self.user_id} level={self.level} read={self.is_read}>"
