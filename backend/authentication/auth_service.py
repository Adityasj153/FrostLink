"""Authentication service: registration, login, and HMAC-signed session tokens."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.authentication.password_service import hash_password, verify_password
from backend.config.logging_config import get_logger
from backend.config.settings import get_settings
from backend.database.connection import session_scope
from backend.database.models import User, UserRole
from backend.utils.helpers import SlidingWindowRateLimiter, serialize_user
from backend.utils.validators import validate_email, validate_password_strength, validate_phone

logger = get_logger("authentication.auth_service")

_LOGIN_LIMITER: SlidingWindowRateLimiter | None = None


class AuthenticationError(ValueError):
    """Raised when registration or authentication fails."""


def _get_login_limiter() -> SlidingWindowRateLimiter:
    global _LOGIN_LIMITER
    if _LOGIN_LIMITER is None:
        cfg = get_settings()
        _LOGIN_LIMITER = SlidingWindowRateLimiter(cfg.max_login_attempts, cfg.login_window_seconds)
    return _LOGIN_LIMITER


def _b64encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64decode(text: str) -> bytes:
    padding = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + padding)


def create_session_token(user: User, ttl_minutes: int | None = None) -> str:
    """Create an HMAC-SHA256 signed session token (zero external JWT deps)."""
    cfg = get_settings()
    ttl = (ttl_minutes if ttl_minutes is not None else cfg.session_ttl_minutes) * 60
    payload = {
        "sub": user.id,
        "role": user.role.value,
        "exp": int(time.time()) + ttl,
        "iat": int(time.time()),
    }
    payload_b64 = _b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    sig = hmac.new(cfg.auth_secret_key.encode("utf-8"), payload_b64.encode("ascii"), hashlib.sha256).digest()
    return f"{payload_b64}.{_b64encode(sig)}"


def verify_session_token(token: str) -> dict[str, Any]:
    """Verify signature and expiration of a session token and return its payload."""
    if not token or "." not in token:
        raise AuthenticationError("Malformed session token.")
    parts = token.split(".")
    if len(parts) != 2:
        raise AuthenticationError("Malformed session token.")
    payload_b64, sig_b64 = parts
    cfg = get_settings()
    expected = _b64encode(
        hmac.new(cfg.auth_secret_key.encode("utf-8"), payload_b64.encode("ascii"), hashlib.sha256).digest()
    )
    if not hmac.compare_digest(sig_b64, expected):
        raise AuthenticationError("Invalid session token signature.")

    try:
        payload = json.loads(_b64decode(payload_b64).decode("utf-8"))
    except Exception as exc:
        raise AuthenticationError("Corrupted session token payload.") from exc

    if int(payload.get("exp", 0)) < int(time.time()):
        raise AuthenticationError("Session token has expired.")
    return payload


def register_user(
    full_name: str,
    email: str,
    password: str,
    role: UserRole | str = UserRole.CITIZEN,
    phone: str | None = None,
    session: Session | None = None,
) -> dict[str, Any]:
    """Register a new user account with Argon2id password hashing."""
    cleaned_name = (full_name or "").strip()
    if len(cleaned_name) < 2:
        raise ValueError("Full name must be at least 2 characters.")
    cleaned_email = validate_email(email)
    cleaned_phone = validate_phone(phone)
    validate_password_strength(password)
    user_role = role if isinstance(role, UserRole) else UserRole(str(role).upper())

    with session_scope(session) as db:
        existing = db.scalar(select(User).where(User.email == cleaned_email))
        if existing is not None:
            raise AuthenticationError(f"An account with email '{cleaned_email}' already exists.")

        user = User(
            full_name=cleaned_name,
            email=cleaned_email,
            phone=cleaned_phone,
            password_hash=hash_password(password),
            role=user_role,
            is_active=True,
        )
        db.add(user)
        db.flush()
        logger.info(
            "User registered",
            extra={"event": "auth.register", "user_id": user.id, "role": user.role.value},
        )
        return serialize_user(user)


def authenticate_user(
    email: str,
    password: str,
    session: Session | None = None,
) -> dict[str, Any]:
    """Authenticate a user by email/password and return user info + session token."""
    cleaned_email = validate_email(email)
    limiter = _get_login_limiter()
    if not limiter.allow(cleaned_email):
        logger.warning(
            "Login rate limit exceeded",
            extra={"event": "auth.rate_limited", "email": cleaned_email},
        )
        raise AuthenticationError("Too many login attempts. Please wait and try again.")

    with session_scope(session) as db:
        user = db.scalar(select(User).where(User.email == cleaned_email))
        if user is None or not user.is_active or not verify_password(password, user.password_hash):
            logger.info("Authentication failed", extra={"event": "auth.login_failed"})
            raise AuthenticationError("Invalid email or password.")

        limiter.reset(cleaned_email)
        token = create_session_token(user)
        logger.info(
            "User authenticated",
            extra={"event": "auth.login_success", "user_id": user.id, "role": user.role.value},
        )
        return {"user": serialize_user(user), "token": token}


def get_current_user(token: str, session: Session | None = None) -> User:
    """Resolve and validate the active ORM User from a session token."""
    payload = verify_session_token(token)
    user_id = payload.get("sub")
    with session_scope(session) as db:
        user = db.get(User, user_id)
        if user is None or not user.is_active:
            raise AuthenticationError("User associated with session token is invalid or inactive.")
        return user
