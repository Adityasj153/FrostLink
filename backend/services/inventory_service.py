"""Relief inventory management and shortage detection service."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.authentication.permissions import ensure_role
from backend.config.settings import get_settings
from backend.database.connection import session_scope
from backend.database.models import Inventory, InventoryItemType, Shelter, User, UserRole
from backend.utils.helpers import serialize_inventory


def _parse_item_type(item_type: InventoryItemType | str) -> InventoryItemType:
    if isinstance(item_type, InventoryItemType):
        return item_type
    return InventoryItemType(str(item_type).strip().upper())


def upsert_inventory(
    shelter_id: str,
    item_type: InventoryItemType | str,
    quantity: int,
    actor: User | None = None,
    session: Session | None = None,
) -> dict[str, Any]:
    """Add or update the stock quantity for a relief item at a shelter."""
    if actor is not None:
        ensure_role(actor, {UserRole.ADMIN})
    if quantity < 0:
        raise ValueError("Inventory quantity cannot be negative.")
    parsed_type = _parse_item_type(item_type)

    with session_scope(session) as db:
        shelter = db.get(Shelter, shelter_id)
        if shelter is None:
            raise LookupError(f"Shelter '{shelter_id}' not found.")

        item = db.scalar(
            select(Inventory).where(
                Inventory.shelter_id == shelter_id,
                Inventory.item_type == parsed_type,
            )
        )
        if item is None:
            item = Inventory(shelter_id=shelter_id, item_type=parsed_type, quantity=quantity)
            db.add(item)
        else:
            item.quantity = quantity
        db.flush()
        return serialize_inventory(item)


def get_shelter_inventory(
    shelter_id: str,
    session: Session | None = None,
) -> dict[str, Any]:
    """Retrieve all inventory items and shortage flags for a shelter."""
    thresholds = get_settings().shortage_thresholds
    with session_scope(session) as db:
        shelter = db.get(Shelter, shelter_id)
        if shelter is None:
            raise LookupError(f"Shelter '{shelter_id}' not found.")

        items = db.scalars(
            select(Inventory)
            .where(Inventory.shelter_id == shelter_id)
            .order_by(Inventory.item_type.asc())
        ).all()

        serialized: list[dict[str, Any]] = []
        shortages: list[str] = []
        for item in items:
            threshold = thresholds.get(item.item_type.value, 10)
            is_low = item.quantity < threshold
            if is_low:
                shortages.append(item.item_type.value)
            entry = serialize_inventory(item)
            entry["shortage_threshold"] = threshold
            entry["is_shortage"] = is_low
            serialized.append(entry)

        return {
            "shelter_id": shelter.id,
            "shelter_name": shelter.name,
            "items": serialized,
            "shortages": shortages,
        }


def identify_resource_shortages(
    thresholds: dict[str, int] | None = None,
    session: Session | None = None,
) -> list[dict[str, Any]]:
    """Return all shelter inventory items currently below configured thresholds."""
    cfg_thresholds = thresholds or get_settings().shortage_thresholds
    shortages: list[dict[str, Any]] = []

    with session_scope(session) as db:
        stmt = (
            select(Inventory, Shelter.name)
            .join(Shelter, Inventory.shelter_id == Shelter.id)
            .where(Shelter.is_active.is_(True))
        )
        for item, shelter_name in db.execute(stmt).all():
            threshold = cfg_thresholds.get(item.item_type.value, 10)
            if item.quantity < threshold:
                shortages.append(
                    {
                        "shelter_id": item.shelter_id,
                        "shelter_name": shelter_name,
                        "item_type": item.item_type.value,
                        "quantity": item.quantity,
                        "threshold": threshold,
                        "deficit": threshold - item.quantity,
                    }
                )

    shortages.sort(key=lambda s: -s["deficit"])
    return shortages
