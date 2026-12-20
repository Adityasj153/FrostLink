"""SMS notification service backed by Twilio with graceful failure handling."""

from __future__ import annotations

from typing import Any

from backend.config.logging_config import get_logger
from backend.config.settings import Settings, get_settings

logger = get_logger("services.notification_service")


def _send_twilio_sms(to_number: str, message: str, cfg: Settings) -> dict[str, Any]:
    if not cfg.twilio_enabled:
        logger.info(
            "Twilio disabled; notification recorded without external dispatch",
            extra={"event": "notification.skipped", "reason": "TWILIO_ENABLED=false"},
        )
        return {"sent": False, "status": "SKIPPED", "reason": "Twilio notifications are disabled."}

    has_api_key = bool(cfg.twilio_api_key and cfg.twilio_api_secret)
    has_auth_token = bool(cfg.twilio_auth_token)
    if not (cfg.twilio_account_sid and cfg.twilio_from_number and (has_api_key or has_auth_token)):
        logger.warning(
            "Twilio credentials missing; skipping SMS send",
            extra={"event": "notification.unconfigured"},
        )
        return {
            "sent": False,
            "status": "UNCONFIGURED",
            "reason": "Missing Twilio credentials in environment configuration.",
        }

    if not to_number:
        return {"sent": False, "status": "SKIPPED", "reason": "Recipient phone number not provided."}

    try:
        from twilio.rest import Client  # lazy import so tests/dev work cleanly without network

        if has_api_key:
            client = Client(cfg.twilio_api_key, cfg.twilio_api_secret, cfg.twilio_account_sid)
        else:
            client = Client(cfg.twilio_account_sid, cfg.twilio_auth_token)
        sms = client.messages.create(body=message, from_=cfg.twilio_from_number, to=to_number)
        logger.info(
            "SMS notification dispatched",
            extra={"event": "notification.sent", "sid": sms.sid},
        )
        return {"sent": True, "status": "SENT", "sid": sms.sid}
    except Exception as exc:
        logger.error(
            "Twilio SMS dispatch failed",
            extra={"event": "notification.failed", "error": str(exc)},
        )
        return {"sent": False, "status": "FAILED", "reason": str(exc)}


def send_emergency_notification(
    to_phone: str,
    request_id: str,
    priority_level: str,
    description: str,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Send a generic emergency alert SMS."""
    cfg = settings or get_settings()
    body = f"[FrostLink {priority_level}] Emergency {request_id}: {description[:120]}"
    return _send_twilio_sms(to_phone, body, cfg)


def notify_assigned_volunteer(
    volunteer_phone: str | None,
    request_id: str,
    priority_level: str,
    latitude: float,
    longitude: float,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Notify a volunteer that an emergency task has been assigned to them."""
    cfg = settings or get_settings()
    body = (
        f"[FrostLink Task] You are assigned to {request_id} ({priority_level}) "
        f"at ({latitude:.4f}, {longitude:.4f}). Please update status when en route."
    )
    return _send_twilio_sms(volunteer_phone or "", body, cfg)


def notify_administrator(
    request_id: str,
    priority_score: int,
    priority_level: str,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Alert the configured administrator phone about a new or escalated emergency."""
    cfg = settings or get_settings()
    body = (
        f"[FrostLink Admin Alert] Request {request_id} requires attention "
        f"(Priority: {priority_score}/100 - {priority_level})."
    )
    return _send_twilio_sms(cfg.admin_alert_phone, body, cfg)
