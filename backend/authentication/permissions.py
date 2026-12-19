"""Role-Based Access Control (RBAC) and record-level authorization guards."""

from __future__ import annotations

from collections.abc import Iterable

from backend.database.models import EmergencyRequest, EmergencyStatus, User, UserRole, Volunteer


class AuthorizationError(PermissionError):
    """Raised when a user attempts an action outside their permissions."""


def ensure_role(user: User | None, allowed_roles: Iterable[UserRole]) -> None:
    """Ensure the authenticated user is active and holds one of ``allowed_roles``."""
    if user is None:
        raise AuthorizationError("Authentication is required.")
    if not user.is_active:
        raise AuthorizationError("User account is inactive.")
    allowed = set(allowed_roles)
    if user.role not in allowed:
        names = ", ".join(sorted(r.value for r in allowed))
        raise AuthorizationError(
            f"Access denied. Required role(s): {names}. Current role: {user.role.value}."
        )


def ensure_can_access_emergency(
    user: User,
    request: EmergencyRequest,
    volunteer_profile: Volunteer | None = None,
) -> None:
    """Enforce record-level access to an emergency request:

    - ADMIN: full access to operational emergency records.
    - CITIZEN: only their own submitted requests.
    - VOLUNTEER: only requests assigned to them.
    """
    ensure_role(user, {UserRole.ADMIN, UserRole.CITIZEN, UserRole.VOLUNTEER})
    if user.role == UserRole.ADMIN:
        return
    if user.role == UserRole.CITIZEN and request.citizen_id == user.id:
        return
    if (
        user.role == UserRole.VOLUNTEER
        and volunteer_profile is not None
        and request.assigned_volunteer_id == volunteer_profile.id
    ):
        return
    raise AuthorizationError("You do not have permission to access this emergency request.")


def ensure_can_update_emergency_status(
    user: User,
    request: EmergencyRequest,
    new_status: EmergencyStatus,
    volunteer_profile: Volunteer | None = None,
) -> None:
    """Authorize emergency status changes by role and ownership."""
    ensure_role(user, {UserRole.ADMIN, UserRole.CITIZEN, UserRole.VOLUNTEER})

    if user.role == UserRole.ADMIN:
        return

    if user.role == UserRole.VOLUNTEER:
        if volunteer_profile is None or request.assigned_volunteer_id != volunteer_profile.id:
            raise AuthorizationError("Volunteers may only update tasks assigned to them.")
        if new_status not in {EmergencyStatus.IN_PROGRESS, EmergencyStatus.RESOLVED}:
            raise AuthorizationError(
                "Volunteers may only transition assigned tasks to IN_PROGRESS or RESOLVED."
            )
        return

    if user.role == UserRole.CITIZEN:
        if request.citizen_id == user.id and new_status == EmergencyStatus.CANCELLED:
            return
        raise AuthorizationError("Citizens may only cancel their own pending requests.")
