"""Input validation rules and state-transition guards for FrostLink."""

from __future__ import annotations

import re
from pathlib import Path

from backend.database.models import EmergencyStatus

EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
PHONE_REGEX = re.compile(r"^\+?[0-9][0-9\s\-]{6,20}$")
SAFE_FILENAME_REGEX = re.compile(r"[^A-Za-z0-9._-]")

ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
ALLOWED_IMAGE_MIME_TYPES = {"image/jpeg", "image/png", "image/webp"}

# Explicit finite state machine for emergency request statuses.
ALLOWED_STATUS_TRANSITIONS: dict[EmergencyStatus, set[EmergencyStatus]] = {
    EmergencyStatus.PENDING: {
        EmergencyStatus.ASSIGNED,
        EmergencyStatus.CANCELLED,
    },
    EmergencyStatus.ASSIGNED: {
        EmergencyStatus.IN_PROGRESS,
        EmergencyStatus.PENDING,  # allows reassignment release by admin
        EmergencyStatus.CANCELLED,
    },
    EmergencyStatus.IN_PROGRESS: {
        EmergencyStatus.RESOLVED,
        EmergencyStatus.ASSIGNED,  # rollback if volunteer cannot finish
        EmergencyStatus.CANCELLED,
    },
    EmergencyStatus.RESOLVED: set(),
    EmergencyStatus.CANCELLED: set(),
}


def validate_email(email: str) -> str:
    cleaned = (email or "").strip().lower()
    if not EMAIL_REGEX.match(cleaned):
        raise ValueError(f"Invalid email address format: '{email}'.")
    return cleaned


def validate_phone(phone: str | None) -> str | None:
    if phone is None or phone.strip() == "":
        return None
    cleaned = phone.strip()
    if not PHONE_REGEX.match(cleaned):
        raise ValueError(f"Invalid phone number format: '{phone}'.")
    return cleaned


def validate_password_strength(password: str) -> str:
    if not password or len(password) < 8:
        raise ValueError("Password must be at least 8 characters long.")
    if len(password) > 128:
        raise ValueError("Password must not exceed 128 characters.")
    if not any(ch.isalpha() for ch in password) or not any(ch.isdigit() for ch in password):
        raise ValueError("Password must include both letters and numbers.")
    return password


def validate_status_transition(
    current: EmergencyStatus, target: EmergencyStatus
) -> None:
    """Enforce allowed emergency lifecycle transitions."""
    if current == target:
        return
    allowed = ALLOWED_STATUS_TRANSITIONS.get(current, set())
    if target not in allowed:
        allowed_names = ", ".join(sorted(s.value for s in allowed)) or "none (terminal state)"
        raise ValueError(
            f"Invalid status transition from {current.value} to {target.value}. "
            f"Allowed targets: {allowed_names}."
        )


def validate_upload_file(
    filename: str,
    content_type: str,
    size_bytes: int,
    max_mb: int = 5,
) -> str:
    """Validate uploaded emergency photograph metadata and return sanitized filename."""
    if not filename:
        raise ValueError("Filename is required.")
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        raise ValueError(
            f"Unsupported file extension '{ext}'. Allowed: {', '.join(sorted(ALLOWED_IMAGE_EXTENSIONS))}."
        )
    mime = (content_type or "").split(";")[0].strip().lower()
    if mime not in ALLOWED_IMAGE_MIME_TYPES:
        raise ValueError(
            f"Unsupported MIME type '{mime}'. Allowed: {', '.join(sorted(ALLOWED_IMAGE_MIME_TYPES))}."
        )
    max_bytes = max_mb * 1024 * 1024
    if size_bytes <= 0:
        raise ValueError("Uploaded file is empty.")
    if size_bytes > max_bytes:
        raise ValueError(f"File exceeds maximum allowed size of {max_mb} MB.")

    safe_name = SAFE_FILENAME_REGEX.sub("_", Path(filename).name)
    return safe_name or f"evidence{ext}"
