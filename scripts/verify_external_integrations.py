"""Safe, opt-in smoke-test CLI for FrostLink external integrations.

Security guarantees:
- Never prints API keys, auth tokens, or passwords.
- Never sends a real SMS unless both ``--send-sms-to`` and ``--confirm-sms`` are provided.
- Uses only synthetic payloads for S3 tests and deletes the test object afterward.
"""

from __future__ import annotations

import argparse
import sys
import urllib.request
from pathlib import Path

from dotenv import load_dotenv

# Ensure repo root is importable when run as `python scripts/verify_external_integrations.py`
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.aws.s3_service import S3StorageService
from backend.config.settings import get_settings
from backend.database.connection import init_db
from backend.services.notification_service import _send_twilio_sms, send_email_alert, send_telegram_alert
from backend.services.weather_service import fetch_weather_observation


def _status(flag: bool) -> str:
    return "SET" if flag else "NOT SET"


def check_config() -> int:
    cfg = get_settings()
    print("=== Configuration Presence Check (values redacted) ===")
    print(f"APP_ENV:                     {cfg.app_env.value}")
    print(f"DATABASE_URL dialect:        {'sqlite' if cfg.is_sqlite else 'postgresql/other'}")
    print(f"AUTH_SECRET_KEY default?:    {cfg.auth_secret_key == 'dev-only-insecure-secret-change-in-production'}")
    print(f"OPENWEATHER_API_KEY:         {_status(bool(cfg.openweather_api_key))}")
    print(f"OPENWEATHER_BASE_URL:        {cfg.openweather_base_url}")
    print(f"TWILIO_ENABLED:              {cfg.twilio_enabled}")
    print(f"TWILIO_ACCOUNT_SID:          {_status(bool(cfg.twilio_account_sid))}")
    print(f"TWILIO_API_KEY:              {_status(bool(cfg.twilio_api_key))}")
    print(f"TWILIO_API_SECRET:           {_status(bool(cfg.twilio_api_secret))}")
    print(f"TWILIO_AUTH_TOKEN (legacy):  {_status(bool(cfg.twilio_auth_token))}")
    print(f"TWILIO_FROM_NUMBER:          {_status(bool(cfg.twilio_from_number))}")
    print(f"ADMIN_ALERT_PHONE:           {_status(bool(cfg.admin_alert_phone))}")
    print(f"TELEGRAM_ENABLED:            {cfg.telegram_enabled}")
    print(f"TELEGRAM_BOT_TOKEN:          {_status(bool(cfg.telegram_bot_token))}")
    print(f"TELEGRAM_ADMIN_CHAT_ID:      {_status(bool(cfg.telegram_admin_chat_id))}")
    print(f"TELEGRAM_VOLUNTEER_CHAT_ID:  {_status(bool(cfg.telegram_volunteer_chat_id))}")
    print(f"EMAIL_ENABLED:               {cfg.email_enabled}")
    print(f"SMTP_HOST:                   {cfg.smtp_host}:{cfg.smtp_port} (tls={cfg.smtp_use_tls})")
    print(f"SMTP_USERNAME:               {_status(bool(cfg.smtp_username))}")
    print(f"SMTP_PASSWORD:               {_status(bool(cfg.smtp_password))}")
    print(f"ADMIN_ALERT_EMAIL:           {_status(bool(cfg.admin_alert_email))}")
    print(f"AWS_REGION:                  {cfg.aws_region}")
    print(f"AWS_ENDPOINT_URL set?:       {_status(bool(cfg.aws_endpoint_url))}")
    print(f"AWS_S3_BUCKET:               {cfg.aws_s3_bucket}")
    print(f"CLOUDWATCH_ENABLED:          {cfg.cloudwatch_enabled}")
    return 0


def check_openweather(lat: float, lon: float) -> int:
    cfg = get_settings()
    if not cfg.openweather_api_key:
        print("OPENWEATHER: SKIPPED (OPENWEATHER_API_KEY is not set)")
        return 1
    init_db()
    obs1 = fetch_weather_observation(lat, lon, settings=cfg)
    obs2 = fetch_weather_observation(lat, lon, settings=cfg)
    print(
        f"OPENWEATHER: OK | first={obs1['data_source']} | second={obs2['data_source']} "
        f"| temp_c={obs1['temperature_c']} | wind_ms={obs1['wind_speed_ms']} "
        f"| humidity_pct={obs1['humidity_pct']} | location={obs1['location_name']}"
    )
    return 0


def check_twilio(send_to: str | None, confirm_sms: bool) -> int:
    cfg = get_settings()
    if not cfg.twilio_enabled:
        print("TWILIO: SKIPPED (TWILIO_ENABLED is false)")
        return 0
    has_api_key = bool(cfg.twilio_api_key and cfg.twilio_api_secret)
    has_auth_token = bool(cfg.twilio_auth_token)
    if not (cfg.twilio_account_sid and cfg.twilio_from_number and (has_api_key or has_auth_token)):
        print("TWILIO: FAILED (missing TWILIO_ACCOUNT_SID, TWILIO_FROM_NUMBER, and API key/secret or auth token)")
        return 1
    if not (send_to and confirm_sms):
        mode = "API_KEY" if has_api_key else "AUTH_TOKEN"
        print(f"TWILIO: CONFIG OK ({mode}; dry-run; pass both --send-sms-to and --confirm-sms to send a real SMS)")
        return 0
    res = _send_twilio_sms(send_to, "[FrostLink Staging Smoke Test] Integration verification message.", cfg)
    reason = f" reason={res.get('reason')}" if res.get("reason") else ""
    print(f"TWILIO SMS: status={res.get('status')} sent={res.get('sent')}{reason}")
    return 0 if res.get("sent") else 1


def verify_telegram_auth() -> int:
    """Verify Telegram bot token via read-only getMe call (no message sent)."""
    import requests

    cfg = get_settings()
    if not cfg.telegram_bot_token:
        print("TELEGRAM AUTH: FAILED (missing TELEGRAM_BOT_TOKEN)")
        return 1
    try:
        resp = requests.get(
            f"{cfg.telegram_api_base_url}/bot{cfg.telegram_bot_token}/getMe",
            timeout=10,
        )
        if resp.status_code != 200:
            print(f"TELEGRAM AUTH: REJECTED (http_status={resp.status_code})")
            return 1
        data = resp.json()
        if not data.get("ok"):
            print("TELEGRAM AUTH: FAILED (ok=false)")
            return 1
        username = (data.get("result") or {}).get("username", "unknown")
        print(f"TELEGRAM AUTH: OK (bot=@{username}; no message sent)")
        return 0
    except requests.RequestException as exc:
        print(f"TELEGRAM AUTH: NETWORK FAILURE ({type(exc).__name__})")
        return 1


def check_telegram(chat_id: str | None, confirm: bool) -> int:
    cfg = get_settings()
    if not cfg.telegram_enabled:
        print("TELEGRAM: SKIPPED (TELEGRAM_ENABLED is false)")
        return 0
    target = chat_id or cfg.telegram_admin_chat_id
    if not (cfg.telegram_bot_token and target):
        print("TELEGRAM: FAILED (missing TELEGRAM_BOT_TOKEN or chat_id)")
        return 1
    if not confirm:
        print("TELEGRAM: CONFIG OK (dry-run; pass --confirm-telegram to send one test message)")
        return 0
    res = send_telegram_alert("[FrostLink Smoke Test] Telegram Bot API integration is live!", chat_id=target, settings=cfg)
    reason = f" reason={res.get('reason')}" if res.get("reason") else ""
    print(f"TELEGRAM ALERT: status={res.get('status')} sent={res.get('sent')}{reason}")
    return 0 if res.get("sent") else 1


def check_email(email_to: str | None, confirm: bool) -> int:
    cfg = get_settings()
    if not cfg.email_enabled:
        print("EMAIL: SKIPPED (EMAIL_ENABLED is false)")
        return 0
    target = email_to or cfg.admin_alert_email
    if not (cfg.smtp_host and cfg.smtp_username and cfg.smtp_password and target):
        print("EMAIL: FAILED (missing SMTP_HOST, SMTP_USERNAME, SMTP_PASSWORD, or recipient email)")
        return 1
    if not confirm:
        print("EMAIL: CONFIG OK (dry-run; pass --confirm-email to send one test email)")
        return 0
    res = send_email_alert(
        to_email=target,
        subject="[FrostLink Smoke Test] Email Notification Integration",
        message="This is a FrostLink smoke test confirming SMTP email alerts are working.",
        settings=cfg,
    )
    reason = f" reason={res.get('reason')}" if res.get("reason") else ""
    print(f"EMAIL ALERT: status={res.get('status')} sent={res.get('sent')}{reason}")
    return 0 if res.get("sent") else 1


def verify_twilio_auth() -> int:
    """Verify Twilio Standard API Key auth via read-only IncomingPhoneNumbers listing (no SMS)."""
    cfg = get_settings()
    if not (cfg.twilio_account_sid and cfg.twilio_api_key and cfg.twilio_api_secret):
        print("TWILIO AUTH: FAILED (missing TWILIO_ACCOUNT_SID, TWILIO_API_KEY, or TWILIO_API_SECRET)")
        return 1
    try:
        from twilio.base.exceptions import TwilioRestException
        from twilio.rest import Client
        import requests

        client = Client(cfg.twilio_api_key, cfg.twilio_api_secret, cfg.twilio_account_sid)
        numbers = client.incoming_phone_numbers.list(limit=1)
        print(f"TWILIO AUTH: AUTHENTICATION SUCCESSFUL (API_KEY; incoming_phone_numbers returned={len(numbers)}; no SMS sent)")
        return 0
    except TwilioRestException as exc:
        status = getattr(exc, "status", None)
        code = getattr(exc, "code", None)
        if status == 401:
            category = "AUTHENTICATION REJECTED"
        elif status == 403:
            category = "PERMISSION DENIED"
        elif status == 404:
            category = "ACCOUNT/RESOURCE MISMATCH"
        else:
            category = f"API ERROR (HTTP {status})"
        print(f"TWILIO AUTH: {category} (http_status={status}, twilio_code={code})")
        return 1
    except (requests.RequestException, OSError) as exc:
        print(f"TWILIO AUTH: NETWORK FAILURE ({type(exc).__name__})")
        return 1


def check_s3() -> int:
    cfg = get_settings()
    svc = S3StorageService(settings=cfg)
    payload = b"frostlink-synthetic-staging-smoke-test"
    up = svc.upload_emergency_photo(
        file_bytes=payload,
        filename="smoke_test.jpg",
        content_type="image/jpeg",
        request_id="SMOKE-TEST",
    )
    key = up["object_key"]
    bucket = up["bucket"]
    try:
        obj = svc.client.get_object(Bucket=bucket, Key=key)
        assert obj["Body"].read() == payload, "S3 get_object payload mismatch"
        with urllib.request.urlopen(up["presigned_url"], timeout=10) as resp:
            assert resp.status == 200, f"Unexpected HTTP status {resp.status}"
            assert resp.read() == payload, "Presigned URL payload mismatch"
        print(f"AWS S3: OK | bucket={bucket} | key={key} | upload+get+presigned verified")
        return 0
    finally:
        svc.client.delete_object(Bucket=bucket, Key=key)
        print(f"AWS S3: CLEANUP OK | deleted {key}")


def main() -> int:
    load_dotenv(override=False)
    get_settings.cache_clear()

    parser = argparse.ArgumentParser(description="Verify FrostLink external integrations safely.")
    parser.add_argument("--config", action="store_true", help="Print redacted configuration status")
    parser.add_argument("--openweather", action="store_true", help="Run live OpenWeather observation + cache check")
    parser.add_argument("--lat", type=float, default=28.6139, help="Latitude for OpenWeather test (default: Delhi)")
    parser.add_argument("--lon", type=float, default=77.2090, help="Longitude for OpenWeather test (default: Delhi)")
    parser.add_argument("--twilio", action="store_true", help="Validate Twilio configuration (dry-run by default)")
    parser.add_argument("--verify-twilio-auth", action="store_true", help="Read-only Twilio API Key check via incoming_phone_numbers (no SMS)")
    parser.add_argument("--send-sms-to", type=str, default=None, help="Authorized test destination number (E.164)")
    parser.add_argument("--confirm-sms", action="store_true", help="Explicitly authorize sending one real SMS")
    parser.add_argument("--telegram", action="store_true", help="Validate Telegram Bot API config (dry-run by default)")
    parser.add_argument("--verify-telegram-auth", action="store_true", help="Read-only Telegram getMe check (no message sent)")
    parser.add_argument("--telegram-chat-id", type=str, default=None, help="Override target Telegram chat_id")
    parser.add_argument("--confirm-telegram", action="store_true", help="Explicitly authorize sending one real Telegram test message")
    parser.add_argument("--email", action="store_true", help="Validate SMTP email config (dry-run by default)")
    parser.add_argument("--email-to", type=str, default=None, help="Override recipient email address for smoke test")
    parser.add_argument("--confirm-email", action="store_true", help="Explicitly authorize sending one real test email")
    parser.add_argument("--s3", action="store_true", help="Run synthetic S3 upload/get/presigned/cleanup smoke test")
    args = parser.parse_args()

    rc = 0
    if args.config or not any(
        [
            args.openweather,
            args.twilio,
            args.verify_twilio_auth,
            args.telegram,
            args.verify_telegram_auth,
            args.email,
            args.s3,
        ]
    ):
        rc |= check_config()
    if args.openweather:
        rc |= check_openweather(args.lat, args.lon)
    if args.twilio:
        rc |= check_twilio(args.send_sms_to, args.confirm_sms)
    if args.verify_twilio_auth:
        rc |= verify_twilio_auth()
    if args.telegram:
        rc |= check_telegram(args.telegram_chat_id, args.confirm_telegram)
    if args.verify_telegram_auth:
        rc |= verify_telegram_auth()
    if args.email:
        rc |= check_email(args.email_to, args.confirm_email)
    if args.s3:
        rc |= check_s3()
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
