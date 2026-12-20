"""Multi-channel notification service: Twilio SMS + Telegram Bot API.

Both channels fail gracefully and never expose API keys, auth tokens, or bot
tokens in logs or returned error reasons.
"""

from __future__ import annotations

import html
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
            # Never log URL (contains bot token) or raw response bodies blindly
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
        # Log exception class only — never raw exception text containing URL/token
        logger.error(
            "Telegram network failure",
            extra={"event": "notification.failed", "channel": "telegram", "error_type": type(exc).__name__},
        )
        return {"sent": False, "status": "FAILED", "reason": f"Network error ({type(exc).__name__})."}


def _osm_map_link(latitude: float, longitude: float) -> str:
    return f"https://www.openstreetmap.org/?mlat={latitude:.5f}&mlon={longitude:.5f}#map=15/{latitude:.5f}/{longitude:.5f}"


def _combine_results(
    twilio_res: dict[str, Any],
    telegram_res: dict[str, Any],
    cfg: Settings,
) -> dict[str, Any]:
    """Return a backwards-compatible result dict combining Twilio and Telegram outcomes."""
    if not cfg.telegram_enabled:
        # Preserve exact legacy Twilio return contract when Telegram is disabled
        return twilio_res

    channels = {"twilio": twilio_res, "telegram": telegram_res}
    if telegram_res.get("sent") or twilio_res.get("sent"):
        result: dict[str, Any] = {"sent": True, "status": "SENT", "channels": channels}
        if twilio_res.get("sid"):
            result["sid"] = twilio_res["sid"]
        if telegram_res.get("message_id") is not None:
            result["message_id"] = telegram_res["message_id"]
        return result

    # Neither channel sent — prefer Telegram status if Twilio is disabled
    primary = telegram_res if not cfg.twilio_enabled else twilio_res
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


def send_emergency_notification(
    to_phone: str,
    request_id: str,
    priority_level: str,
    description: str,
    settings: Settings | None = None,
    telegram_chat_id: str | None = None,
) -> dict[str, Any]:
    """Send a generic emergency alert via Twilio SMS and/or Telegram Bot API."""
    cfg = settings or get_settings()
    sms_body = f"[FrostLink {priority_level}] Emergency {request_id}: {description[:120]}"
    twilio_res = _send_twilio_sms(to_phone, sms_body, cfg)

    tg_body = (
        f"🚨 <b>FrostLink {html.escape(str(priority_level))} Alert</b>\n"
        f"<b>Request:</b> <code>{html.escape(str(request_id))}</code>\n"
        f"{html.escape(str(description)[:500])}"
    )
    target_chat = telegram_chat_id if telegram_chat_id is not None else cfg.telegram_admin_chat_id
    telegram_res = _send_telegram_message(target_chat, tg_body, cfg) if cfg.telegram_enabled else {
        "sent": False,
        "status": "SKIPPED",
        "reason": "Telegram notifications are disabled.",
    }
    return _combine_results(twilio_res, telegram_res, cfg)


def notify_assigned_volunteer(
    volunteer_phone: str | None,
    request_id: str,
    priority_level: str,
    latitude: float,
    longitude: float,
    settings: Settings | None = None,
    telegram_chat_id: str | None = None,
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
    telegram_res = _send_telegram_message(target_chat, tg_body, cfg) if cfg.telegram_enabled else {
        "sent": False,
        "status": "SKIPPED",
        "reason": "Telegram notifications are disabled.",
    }
    return _combine_results(twilio_res, telegram_res, cfg)


def notify_administrator(
    request_id: str,
    priority_score: int,
    priority_level: str,
    settings: Settings | None = None,
    telegram_chat_id: str | None = None,
) -> dict[str, Any]:
    """Alert the configured administrator via Twilio SMS and/or Telegram Bot API."""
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
    telegram_res = _send_telegram_message(target_chat, tg_body, cfg) if cfg.telegram_enabled else {
        "sent": False,
        "status": "SKIPPED",
        "reason": "Telegram notifications are disabled.",
    }
    return _combine_results(twilio_res, telegram_res, cfg)
