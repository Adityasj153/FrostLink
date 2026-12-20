"""Multi-channel notification service: Email (SMTP) and Twilio SMS.

Both channels fail gracefully and never expose API keys, auth tokens, or SMTP
passwords in logs or returned error reasons.
"""

from __future__ import annotations

import smtplib
from email.message import EmailMessage
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from backend.config.logging_config import get_logger
from backend.config.settings import Settings, get_settings
from backend.database.connection import session_scope
from backend.database.models import Notification, User, UserRole
from backend.utils.helpers import ensure_utc

logger = get_logger("services.notification_service")


def _serialize_notification(row: Notification) -> dict[str, Any]:
    return {
        "id": row.id,
        "user_id": row.user_id,
        "request_id": row.request_id,
        "title": row.title,
        "message": row.message,
        "level": row.level,
        "channel": row.channel,
        "delivery_status": row.delivery_status,
        "is_read": bool(row.is_read),
        "created_at": ensure_utc(row.created_at).isoformat(),
    }


def create_in_app_notification(
    user_id: str,
    title: str,
    message: str,
    level: str = "INFO",
    request_id: str | None = None,
    channel: str = "IN_APP",
    delivery_status: str = "DELIVERED",
    session: Session | None = None,
) -> dict[str, Any]:
    """Persist an in-app notification visible inside the user's FrostLink inbox."""
    clean_level = str(level or "INFO").strip().upper()
    if clean_level not in {"INFO", "WARNING", "CRITICAL"}:
        clean_level = "INFO"

    with session_scope(session) as db:
        row = Notification(
            user_id=user_id,
            request_id=request_id,
            title=str(title).strip()[:160],
            message=str(message).strip(),
            level=clean_level,
            channel=str(channel or "IN_APP").strip().upper()[:24],
            delivery_status=str(delivery_status or "DELIVERED").strip().upper()[:24],
            is_read=False,
        )
        db.add(row)
        db.flush()
        return _serialize_notification(row)


def notify_admins_in_app(
    title: str,
    message: str,
    level: str = "INFO",
    request_id: str | None = None,
    session: Session | None = None,
) -> list[dict[str, Any]]:
    """Create an in-app notification for every active ADMIN user."""
    created: list[dict[str, Any]] = []
    with session_scope(session) as db:
        admin_ids = db.scalars(
            select(User.id).where(User.role == UserRole.ADMIN, User.is_active.is_(True))
        ).all()
        for admin_id in admin_ids:
            created.append(
                create_in_app_notification(
                    user_id=admin_id,
                    title=title,
                    message=message,
                    level=level,
                    request_id=request_id,
                    channel="IN_APP",
                    delivery_status="DELIVERED",
                    session=db,
                )
            )
    return created


def list_notifications_for_user(
    user_id: str,
    unread_only: bool = False,
    limit: int = 50,
    session: Session | None = None,
) -> list[dict[str, Any]]:
    """Return newest-first in-app notifications scoped to a single user."""
    with session_scope(session) as db:
        stmt = select(Notification).where(Notification.user_id == user_id)
        if unread_only:
            stmt = stmt.where(Notification.is_read.is_(False))
        stmt = stmt.order_by(Notification.created_at.desc()).limit(max(1, min(limit, 200)))
        rows = db.scalars(stmt).all()
        return [_serialize_notification(row) for row in rows]


def get_unread_notification_count(user_id: str, session: Session | None = None) -> int:
    """Return count of unread in-app notifications for a user."""
    with session_scope(session) as db:
        count = db.scalar(
            select(func.count(Notification.id)).where(
                Notification.user_id == user_id,
                Notification.is_read.is_(False),
            )
        )
        return int(count or 0)


def mark_notification_read(
    notification_id: str,
    user_id: str,
    session: Session | None = None,
) -> dict[str, Any]:
    """Mark one notification as read, enforcing record ownership."""
    with session_scope(session) as db:
        row = db.get(Notification, notification_id)
        if row is None:
            raise LookupError(f"Notification '{notification_id}' not found.")
        if row.user_id != user_id:
            raise PermissionError("You may only update your own notifications.")
        row.is_read = True
        db.flush()
        return _serialize_notification(row)


def mark_all_notifications_read(user_id: str, session: Session | None = None) -> int:
    """Mark all unread notifications for a user as read and return updated count."""
    with session_scope(session) as db:
        res = db.execute(
            update(Notification)
            .where(Notification.user_id == user_id, Notification.is_read.is_(False))
            .values(is_read=True)
        )
        return int(res.rowcount or 0)


def _send_twilio_sms(to_number: str, message: str, cfg: Settings) -> dict[str, Any]:
    if not cfg.twilio_enabled:
        logger.info(
            "Twilio disabled; notification recorded without external dispatch",
            extra={"event": "notification.skipped", "channel": "twilio", "reason": "TWILIO_ENABLED=false"},
        )
        return {"sent": False, "status": "SKIPPED", "reason": "Twilio notifications are disabled."}

    has_api_key = bool(cfg.twilio_api_key and cfg.twilio_api_secret)
    has_auth_token = bool(cfg.twilio_auth_token)
    if not (cfg.twilio_account_sid and cfg.twilio_from_number and (has_api_key or has_auth_token)):
        logger.warning(
            "Twilio credentials missing; skipping SMS send",
            extra={"event": "notification.unconfigured", "channel": "twilio"},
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
            extra={"event": "notification.sent", "channel": "twilio", "sid": sms.sid},
        )
        return {"sent": True, "status": "SENT", "sid": sms.sid}
    except Exception as exc:
        logger.error(
            "Twilio SMS dispatch failed",
            extra={"event": "notification.failed", "channel": "twilio", "error": str(exc)},
        )
        return {"sent": False, "status": "FAILED", "reason": str(exc)}


def _send_email_alert(
    to_email: str,
    subject: str,
    body_text: str,
    cfg: Settings,
) -> dict[str, Any]:
    """Send a notification email via SMTP without leaking SMTP credentials."""
    if not cfg.email_enabled:
        logger.info(
            "Email disabled; notification skipped",
            extra={"event": "notification.skipped", "channel": "email", "reason": "EMAIL_ENABLED=false"},
        )
        return {"sent": False, "status": "SKIPPED", "reason": "Email notifications are disabled."}

    from_addr = (cfg.email_from_address or cfg.smtp_username or "").strip()
    if not (cfg.smtp_host and cfg.smtp_username and cfg.smtp_password and from_addr):
        logger.warning(
            "SMTP credentials missing; skipping email send",
            extra={"event": "notification.unconfigured", "channel": "email"},
        )
        return {
            "sent": False,
            "status": "UNCONFIGURED",
            "reason": "Missing SMTP configuration (SMTP_HOST, SMTP_USERNAME, SMTP_PASSWORD).",
        }

    recipient = (to_email or "").strip()
    if not recipient or "@" not in recipient:
        return {"sent": False, "status": "SKIPPED", "reason": "Valid recipient email not provided."}

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = from_addr
    msg["To"] = recipient
    msg.set_content(body_text)

    try:
        if cfg.smtp_port == 465 and not cfg.smtp_use_tls:
            with smtplib.SMTP_SSL(cfg.smtp_host, cfg.smtp_port, timeout=12) as server:
                server.login(cfg.smtp_username, cfg.smtp_password)
                server.send_message(msg)
        else:
            with smtplib.SMTP(cfg.smtp_host, cfg.smtp_port, timeout=12) as server:
                server.ehlo()
                if cfg.smtp_use_tls:
                    server.starttls()
                    server.ehlo()
                server.login(cfg.smtp_username, cfg.smtp_password)
                server.send_message(msg)
        logger.info(
            "Email notification dispatched",
            extra={"event": "notification.sent", "channel": "email"},
        )
        return {"sent": True, "status": "SENT"}
    except Exception as exc:
        safe_err = str(exc).replace(cfg.smtp_password, "[REDACTED]") if cfg.smtp_password else str(exc)
        logger.error(
            "Email dispatch failed",
            extra={"event": "notification.failed", "channel": "email", "error_type": type(exc).__name__},
        )
        return {"sent": False, "status": "FAILED", "reason": f"{type(exc).__name__}: {safe_err}"}


def _osm_map_link(latitude: float, longitude: float) -> str:
    return f"https://www.openstreetmap.org/?mlat={latitude:.5f}&mlon={longitude:.5f}#map=15/{latitude:.5f}/{longitude:.5f}"


def _combine_results(
    twilio_res: dict[str, Any],
    email_res: dict[str, Any],
    cfg: Settings,
) -> dict[str, Any]:
    """Return a backwards-compatible result dict combining Twilio and Email outcomes."""
    if not cfg.email_enabled:
        return twilio_res

    channels = {"twilio": twilio_res, "email": email_res}
    if email_res.get("sent") or twilio_res.get("sent"):
        result: dict[str, Any] = {"sent": True, "status": "SENT", "channels": channels}
        if twilio_res.get("sid"):
            result["sid"] = twilio_res["sid"]
        return result

    return {
        "sent": False,
        "status": email_res.get("status", "FAILED"),
        "reason": email_res.get("reason", "Notification delivery failed."),
        "channels": channels,
    }


def _disabled_stub(channel: str) -> dict[str, Any]:
    return {"sent": False, "status": "SKIPPED", "reason": f"{channel} notifications are disabled."}


def send_email_alert(
    to_email: str,
    subject: str,
    message: str,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Send a plain-text alert email directly via configured SMTP server."""
    cfg = settings or get_settings()
    return _send_email_alert(to_email, subject, message, cfg)


def send_emergency_notification(
    to_phone: str,
    request_id: str,
    priority_level: str,
    description: str,
    settings: Settings | None = None,
    to_email: str | None = None,
) -> dict[str, Any]:
    """Send a generic emergency alert via Email (SMTP) and/or Twilio SMS."""
    cfg = settings or get_settings()
    sms_body = f"[FrostLink {priority_level}] Emergency {request_id}: {description[:120]}"
    twilio_res = _send_twilio_sms(to_phone, sms_body, cfg)

    email_subject = f"[FrostLink {priority_level}] Emergency Request {request_id}"
    email_body = (
        f"FrostLink Emergency Alert ({priority_level})\n\n"
        f"Request ID: {request_id}\n"
        f"Details: {description}\n\n"
        f"This is an automated decision-support alert from FrostLink."
    )
    target_email = to_email if to_email is not None else cfg.admin_alert_email
    email_res = _send_email_alert(target_email, email_subject, email_body, cfg) if cfg.email_enabled else _disabled_stub("Email")

    return _combine_results(twilio_res, email_res, cfg)


def notify_assigned_volunteer(
    volunteer_phone: str | None,
    request_id: str,
    priority_level: str,
    latitude: float,
    longitude: float,
    settings: Settings | None = None,
    volunteer_email: str | None = None,
) -> dict[str, Any]:
    """Notify a volunteer that an emergency task has been assigned to them."""
    cfg = settings or get_settings()
    sms_body = (
        f"[FrostLink Task] You are assigned to {request_id} ({priority_level}) "
        f"at ({latitude:.4f}, {longitude:.4f}). Please update status when en route."
    )
    twilio_res = _send_twilio_sms(volunteer_phone or "", sms_body, cfg)

    map_url = _osm_map_link(latitude, longitude)
    email_subject = f"[FrostLink Task] Assigned {request_id} ({priority_level})"
    email_body = (
        f"You have been assigned to a FrostLink emergency request.\n\n"
        f"Request ID: {request_id}\n"
        f"Priority: {priority_level}\n"
        f"Coordinates: ({latitude:.4f}, {longitude:.4f})\n"
        f"Map: {map_url}\n\n"
        f"Please sign in to FrostLink (Volunteer Hub) and update your status when en route."
    )
    email_res = (
        _send_email_alert(volunteer_email or "", email_subject, email_body, cfg)
        if cfg.email_enabled
        else _disabled_stub("Email")
    )

    return _combine_results(twilio_res, email_res, cfg)


def notify_administrator(
    request_id: str,
    priority_score: int,
    priority_level: str,
    settings: Settings | None = None,
    admin_email: str | None = None,
) -> dict[str, Any]:
    """Alert the configured administrator via Email (SMTP) and/or Twilio SMS."""
    cfg = settings or get_settings()
    sms_body = (
        f"[FrostLink Admin Alert] Request {request_id} requires attention "
        f"(Priority: {priority_score}/100 - {priority_level})."
    )
    twilio_res = _send_twilio_sms(cfg.admin_alert_phone, sms_body, cfg)

    email_subject = f"[FrostLink Admin Alert] {request_id} — Priority {priority_score}/100 ({priority_level})"
    email_body = (
        f"A new FrostLink emergency request requires coordinator attention.\n\n"
        f"Request ID: {request_id}\n"
        f"Priority Score: {priority_score}/100 ({priority_level})\n\n"
        f"Open the FrostLink Admin Command Center to review and assign a volunteer."
    )
    target_email = admin_email if admin_email is not None else cfg.admin_alert_email
    email_res = _send_email_alert(target_email, email_subject, email_body, cfg) if cfg.email_enabled else _disabled_stub("Email")

    return _combine_results(twilio_res, email_res, cfg)
