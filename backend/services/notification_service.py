"""Multi-channel notification service: Email (SMTP), Telegram Bot API, and Twilio SMS.

All channels fail gracefully and never expose API keys, auth tokens, SMTP
passwords, or bot tokens in logs or returned error reasons.
"""

from __future__ import annotations

import html
import smtplib
from email.message import EmailMessage
from typing import Any

import requests

from backend.config.logging_config import get_logger
from backend.config.settings import Settings, get_settings

logger = get_logger("services.notification_service")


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


def _send_telegram_message(
    chat_id: str,
    message_html: str,
    cfg: Settings,
) -> dict[str, Any]:
    """Send an HTML-formatted alert via Telegram Bot API without leaking bot token."""
    if not cfg.telegram_enabled:
        logger.info(
            "Telegram disabled; notification skipped",
            extra={"event": "notification.skipped", "channel": "telegram", "reason": "TELEGRAM_ENABLED=false"},
        )
        return {"sent": False, "status": "SKIPPED", "reason": "Telegram notifications are disabled."}

    if not cfg.telegram_bot_token:
        logger.warning(
            "Telegram bot token missing; skipping send",
            extra={"event": "notification.unconfigured", "channel": "telegram"},
        )
        return {
            "sent": False,
            "status": "UNCONFIGURED",
            "reason": "Missing TELEGRAM_BOT_TOKEN in environment configuration.",
        }

    target_chat = (chat_id or "").strip()
    if not target_chat:
        return {"sent": False, "status": "SKIPPED", "reason": "Recipient Telegram chat_id not provided."}

    url = f"{cfg.telegram_api_base_url}/bot{cfg.telegram_bot_token}/sendMessage"
    try:
        resp = requests.post(
            url,
            json={
                "chat_id": target_chat,
                "text": message_html,
                "parse_mode": "HTML",
                "disable_web_page_preview": True,
            },
            timeout=10,
        )
        if resp.status_code != 200:
            err_desc = f"HTTP {resp.status_code}"
            try:
                body = resp.json()
                if isinstance(body, dict) and body.get("description"):
                    safe_desc = str(body["description"]).replace(cfg.telegram_bot_token, "[REDACTED]")
                    err_desc = f"HTTP {resp.status_code}: {safe_desc}"
            except ValueError:
                pass
            logger.error(
                "Telegram alert dispatch failed",
                extra={"event": "notification.failed", "channel": "telegram", "status_code": resp.status_code},
            )
            return {"sent": False, "status": "FAILED", "reason": err_desc}

        payload = resp.json()
        if not payload.get("ok"):
            safe_desc = str(payload.get("description", "Telegram API returned ok=false")).replace(
                cfg.telegram_bot_token, "[REDACTED]"
            )
            return {"sent": False, "status": "FAILED", "reason": safe_desc}

        msg_id = (payload.get("result") or {}).get("message_id")
        logger.info(
            "Telegram alert dispatched",
            extra={"event": "notification.sent", "channel": "telegram", "message_id": msg_id},
        )
        return {"sent": True, "status": "SENT", "message_id": msg_id}
    except requests.RequestException as exc:
        logger.error(
            "Telegram network failure",
            extra={"event": "notification.failed", "channel": "telegram", "error_type": type(exc).__name__},
        )
        return {"sent": False, "status": "FAILED", "reason": f"Network error ({type(exc).__name__})."}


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
    telegram_res: dict[str, Any],
    email_res: dict[str, Any],
    cfg: Settings,
) -> dict[str, Any]:
    """Return a backwards-compatible result dict combining all enabled channels."""
    if not cfg.telegram_enabled and not cfg.email_enabled:
        # Preserve exact legacy Twilio return contract when only Twilio is used
        return twilio_res

    channels = {"twilio": twilio_res, "telegram": telegram_res, "email": email_res}
    if email_res.get("sent") or telegram_res.get("sent") or twilio_res.get("sent"):
        result: dict[str, Any] = {"sent": True, "status": "SENT", "channels": channels}
        if twilio_res.get("sid"):
            result["sid"] = twilio_res["sid"]
        if telegram_res.get("message_id") is not None:
            result["message_id"] = telegram_res["message_id"]
        return result

    # No channel succeeded — pick the most relevant enabled channel's failure reason
    if cfg.email_enabled:
        primary = email_res
    elif cfg.telegram_enabled:
        primary = telegram_res
    else:
        primary = twilio_res
    return {
        "sent": False,
        "status": primary.get("status", "FAILED"),
        "reason": primary.get("reason", "Notification delivery failed."),
        "channels": channels,
    }


def send_telegram_alert(
    message: str,
    chat_id: str | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Send a plain-text (HTML-escaped) alert directly via Telegram Bot API."""
    cfg = settings or get_settings()
    target = chat_id if chat_id is not None else cfg.telegram_admin_chat_id
    return _send_telegram_message(target, html.escape(message), cfg)


def send_email_alert(
    to_email: str,
    subject: str,
    message: str,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Send a plain-text alert email directly via configured SMTP server."""
    cfg = settings or get_settings()
    return _send_email_alert(to_email, subject, message, cfg)


def _disabled_stub(channel: str) -> dict[str, Any]:
    return {"sent": False, "status": "SKIPPED", "reason": f"{channel} notifications are disabled."}


def send_emergency_notification(
    to_phone: str,
    request_id: str,
    priority_level: str,
    description: str,
    settings: Settings | None = None,
    telegram_chat_id: str | None = None,
    to_email: str | None = None,
) -> dict[str, Any]:
    """Send a generic emergency alert via Email, Telegram, and/or Twilio SMS."""
    cfg = settings or get_settings()
    sms_body = f"[FrostLink {priority_level}] Emergency {request_id}: {description[:120]}"
    twilio_res = _send_twilio_sms(to_phone, sms_body, cfg)

    tg_body = (
        f"🚨 <b>FrostLink {html.escape(str(priority_level))} Alert</b>\n"
        f"<b>Request:</b> <code>{html.escape(str(request_id))}</code>\n"
        f"{html.escape(str(description)[:500])}"
    )
    target_chat = telegram_chat_id if telegram_chat_id is not None else cfg.telegram_admin_chat_id
    telegram_res = _send_telegram_message(target_chat, tg_body, cfg) if cfg.telegram_enabled else _disabled_stub("Telegram")

    email_subject = f"[FrostLink {priority_level}] Emergency Request {request_id}"
    email_body = (
        f"FrostLink Emergency Alert ({priority_level})\n\n"
        f"Request ID: {request_id}\n"
        f"Details: {description}\n\n"
        f"This is an automated decision-support alert from FrostLink."
    )
    target_email = to_email if to_email is not None else cfg.admin_alert_email
    email_res = _send_email_alert(target_email, email_subject, email_body, cfg) if cfg.email_enabled else _disabled_stub("Email")

    return _combine_results(twilio_res, telegram_res, email_res, cfg)


def notify_assigned_volunteer(
    volunteer_phone: str | None,
    request_id: str,
    priority_level: str,
    latitude: float,
    longitude: float,
    settings: Settings | None = None,
    telegram_chat_id: str | None = None,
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
    tg_body = (
        f"🤝 <b>FrostLink Volunteer Dispatch</b>\n"
        f"<b>Request:</b> <code>{html.escape(str(request_id))}</code>\n"
        f"<b>Priority:</b> {html.escape(str(priority_level))}\n"
        f"<b>Location:</b> <a href=\"{map_url}\">Open Map ({latitude:.4f}, {longitude:.4f})</a>\n"
        f"Please update your mission status when en route."
    )
    target_chat = telegram_chat_id if telegram_chat_id is not None else cfg.telegram_volunteer_chat_id
    telegram_res = _send_telegram_message(target_chat, tg_body, cfg) if cfg.telegram_enabled else _disabled_stub("Telegram")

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

    return _combine_results(twilio_res, telegram_res, email_res, cfg)


def notify_administrator(
    request_id: str,
    priority_score: int,
    priority_level: str,
    settings: Settings | None = None,
    telegram_chat_id: str | None = None,
    admin_email: str | None = None,
) -> dict[str, Any]:
    """Alert the configured administrator via Email, Telegram, and/or Twilio SMS."""
    cfg = settings or get_settings()
    sms_body = (
        f"[FrostLink Admin Alert] Request {request_id} requires attention "
        f"(Priority: {priority_score}/100 - {priority_level})."
    )
    twilio_res = _send_twilio_sms(cfg.admin_alert_phone, sms_body, cfg)

    tg_body = (
        f"🛡️ <b>FrostLink Admin Alert</b>\n"
        f"<b>Request:</b> <code>{html.escape(str(request_id))}</code>\n"
        f"<b>Priority:</b> {int(priority_score)}/100 ({html.escape(str(priority_level))})\n"
        f"Open the Admin Command Center to assign a volunteer."
    )
    target_chat = telegram_chat_id if telegram_chat_id is not None else cfg.telegram_admin_chat_id
    telegram_res = _send_telegram_message(target_chat, tg_body, cfg) if cfg.telegram_enabled else _disabled_stub("Telegram")

    email_subject = f"[FrostLink Admin Alert] {request_id} — Priority {priority_score}/100 ({priority_level})"
    email_body = (
        f"A new FrostLink emergency request requires coordinator attention.\n\n"
        f"Request ID: {request_id}\n"
        f"Priority Score: {priority_score}/100 ({priority_level})\n\n"
        f"Open the FrostLink Admin Command Center to review and assign a volunteer."
    )
    target_email = admin_email if admin_email is not None else cfg.admin_alert_email
    email_res = _send_email_alert(target_email, email_subject, email_body, cfg) if cfg.email_enabled else _disabled_stub("Email")

    return _combine_results(twilio_res, telegram_res, email_res, cfg)
