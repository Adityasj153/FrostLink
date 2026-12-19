"""Authentication and authorization package for FrostLink."""

from backend.authentication.auth_service import (
    AuthenticationError,
    authenticate_user,
    create_session_token,
    get_current_user,
    register_user,
    verify_session_token,
)
from backend.authentication.password_service import hash_password, verify_password
from backend.authentication.permissions import (
    AuthorizationError,
    ensure_can_access_emergency,
    ensure_can_update_emergency_status,
    ensure_role,
)

__all__ = [
    "AuthenticationError",
    "AuthorizationError",
    "authenticate_user",
    "create_session_token",
    "ensure_can_access_emergency",
    "ensure_can_update_emergency_status",
    "ensure_role",
    "get_current_user",
    "hash_password",
    "register_user",
    "verify_password",
    "verify_session_token",
]
