"""Unit tests for backend.services.notification_service using mocks (no paid API calls)."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from backend.config.settings import load_settings
from backend.services.notification_service import (
    notify_administrator,
    notify_assigned_volunteer,
    send_email_alert,
    send_emergency_notification,
    send_telegram_alert,
)


def test_notification_skipped_when_disabled():
    cfg = load_settings({"APP_ENV": "TESTING", "TWILIO_ENABLED": "false"})
    res = send_emergency_notification("+910000000001", "ER-1", "CRITICAL", "Help needed", settings=cfg)
    assert res["sent"] is False
    assert res["status"] == "SKIPPED"


def test_notification_unconfigured_when_creds_missing():
    cfg = load_settings(
        {
            "APP_ENV": "TESTING",
            "TWILIO_ENABLED": "true",
            "TWILIO_ACCOUNT_SID": "",
            "TWILIO_API_KEY": "",
            "TWILIO_API_SECRET": "",
            "TWILIO_AUTH_TOKEN": "",
            "TWILIO_FROM_NUMBER": "",
        }
    )
    with patch("twilio.rest.Client") as mock_cls:
        res = notify_administrator("ER-1", 92, "CRITICAL", settings=cfg)
        assert res["sent"] is False
        assert res["status"] == "UNCONFIGURED"
        mock_cls.assert_not_called()


def test_notification_skipped_when_recipient_missing():
    cfg = load_settings(
        {
            "APP_ENV": "TESTING",
            "TWILIO_ENABLED": "true",
            "TWILIO_ACCOUNT_SID": "ACtest",
            "TWILIO_AUTH_TOKEN": "token",
            "TWILIO_FROM_NUMBER": "+15550000001",
        }
    )
    res = notify_assigned_volunteer(None, "ER-1", "HIGH", 28.61, 77.21, settings=cfg)
    assert res["sent"] is False
    assert res["status"] == "SKIPPED"


def test_notification_success_and_provider_failure_mocked():
    cfg = load_settings(
        {
            "APP_ENV": "TESTING",
            "TWILIO_ENABLED": "true",
            "TWILIO_ACCOUNT_SID": "ACtest",
            "TWILIO_AUTH_TOKEN": "token",
            "TWILIO_FROM_NUMBER": "+15550000001",
            "ADMIN_ALERT_PHONE": "+910000000099",
        }
    )
    mock_msg = MagicMock(sid="SM123456")
    mock_client = MagicMock()
    mock_client.messages.create.return_value = mock_msg

    with patch("twilio.rest.Client", return_value=mock_client):
        ok = notify_administrator("ER-2", 88, "CRITICAL", settings=cfg)
        assert ok["sent"] is True
        assert ok["status"] == "SENT"
        assert ok["sid"] == "SM123456"

    mock_client.messages.create.side_effect = RuntimeError("Twilio timeout")
    with patch("twilio.rest.Client", return_value=mock_client):
        failed = send_emergency_notification("+910000000001", "ER-2", "HIGH", "Test", settings=cfg)
        assert failed["sent"] is False
        assert failed["status"] == "FAILED"
        assert "Twilio timeout" in failed["reason"]


def test_notification_uses_api_key_auth_and_prefers_over_auth_token():
    cfg = load_settings(
        {
            "APP_ENV": "TESTING",
            "TWILIO_ENABLED": "true",
            "TWILIO_ACCOUNT_SID": "ACtest",
            "TWILIO_API_KEY": "SKtest",
            "TWILIO_API_SECRET": "secret",
            "TWILIO_AUTH_TOKEN": "legacy_token",
            "TWILIO_FROM_NUMBER": "+15550000001",
        }
    )
    mock_client = MagicMock()
    mock_client.messages.create.return_value = MagicMock(sid="SM_APIKEY")

    with patch("twilio.rest.Client", return_value=mock_client) as mock_cls:
        res = send_emergency_notification("+910000000001", "ER-3", "HIGH", "API key test", settings=cfg)
        assert res["sent"] is True
        assert res["sid"] == "SM_APIKEY"
        mock_cls.assert_called_once_with("SKtest", "secret", "ACtest")


def test_notification_incomplete_api_key_without_auth_token_unconfigured():
    cfg = load_settings(
        {
            "APP_ENV": "TESTING",
            "TWILIO_ENABLED": "true",
            "TWILIO_ACCOUNT_SID": "ACtest",
            "TWILIO_API_KEY": "SKtest",
            "TWILIO_API_SECRET": "",
            "TWILIO_AUTH_TOKEN": "",
            "TWILIO_FROM_NUMBER": "+15550000001",
        }
    )
    with patch("twilio.rest.Client") as mock_cls:
        res = send_emergency_notification("+910000000001", "ER-4", "HIGH", "Incomplete key", settings=cfg)
        assert res["sent"] is False
        assert res["status"] == "UNCONFIGURED"
        mock_cls.assert_not_called()


def test_notification_disabled_never_initializes_client():
    cfg = load_settings(
        {
            "APP_ENV": "TESTING",
            "TWILIO_ENABLED": "false",
            "TWILIO_ACCOUNT_SID": "ACtest",
            "TWILIO_API_KEY": "SKtest",
            "TWILIO_API_SECRET": "secret",
            "TWILIO_FROM_NUMBER": "+15550000001",
        }
    )
    with patch("twilio.rest.Client") as mock_cls:
        res = send_emergency_notification("+910000000001", "ER-5", "LOW", "Disabled", settings=cfg)
        assert res["sent"] is False
        assert res["status"] == "SKIPPED"
        mock_cls.assert_not_called()


def test_telegram_disabled_never_calls_http():
    cfg = load_settings(
        {
            "APP_ENV": "TESTING",
            "TELEGRAM_ENABLED": "false",
            "TELEGRAM_BOT_TOKEN": "123:SECRET_TOKEN",
            "TELEGRAM_ADMIN_CHAT_ID": "999999",
        }
    )
    with patch("backend.services.notification_service.requests.post") as mock_post:
        res = send_telegram_alert("Test alert", settings=cfg)
        assert res["sent"] is False
        assert res["status"] == "SKIPPED"
        mock_post.assert_not_called()


def test_telegram_unconfigured_when_token_or_chat_missing():
    cfg_no_token = load_settings(
        {
            "APP_ENV": "TESTING",
            "TELEGRAM_ENABLED": "true",
            "TELEGRAM_BOT_TOKEN": "",
            "TELEGRAM_ADMIN_CHAT_ID": "999999",
        }
    )
    res = send_telegram_alert("Test alert", settings=cfg_no_token)
    assert res["sent"] is False
    assert res["status"] == "UNCONFIGURED"

    cfg_no_chat = load_settings(
        {
            "APP_ENV": "TESTING",
            "TELEGRAM_ENABLED": "true",
            "TELEGRAM_BOT_TOKEN": "123:SECRET_TOKEN",
            "TELEGRAM_ADMIN_CHAT_ID": "",
        }
    )
    res2 = send_telegram_alert("Test alert", settings=cfg_no_chat)
    assert res2["sent"] is False
    assert res2["status"] == "SKIPPED"


def test_telegram_volunteer_dispatch_success_includes_map_and_escapes_html():
    cfg = load_settings(
        {
            "APP_ENV": "TESTING",
            "TWILIO_ENABLED": "false",
            "TELEGRAM_ENABLED": "true",
            "TELEGRAM_BOT_TOKEN": "123:SECRET_TOKEN",
            "TELEGRAM_VOLUNTEER_CHAT_ID": "777888",
        }
    )
    mock_resp = MagicMock(status_code=200)
    mock_resp.json.return_value = {"ok": True, "result": {"message_id": 42}}

    with patch("backend.services.notification_service.requests.post", return_value=mock_resp) as mock_post:
        res = notify_assigned_volunteer("+910000000001", "ER-<9>", "CRITICAL", 28.6139, 77.2090, settings=cfg)
        assert res["sent"] is True
        assert res["status"] == "SENT"
        assert res["message_id"] == 42
        assert res["channels"]["telegram"]["sent"] is True

        sent_json = mock_post.call_args.kwargs["json"]
        assert sent_json["chat_id"] == "777888"
        assert "openstreetmap.org" in sent_json["text"]
        assert "ER-&lt;9&gt;" in sent_json["text"]


def test_telegram_error_never_leaks_bot_token():
    import requests as req_lib

    secret_token = "987654:SUPER_SECRET_BOT_TOKEN"
    cfg = load_settings(
        {
            "APP_ENV": "TESTING",
            "TELEGRAM_ENABLED": "true",
            "TELEGRAM_BOT_TOKEN": secret_token,
            "TELEGRAM_ADMIN_CHAT_ID": "111222",
        }
    )

    bad_resp = MagicMock(status_code=401)
    bad_resp.json.return_value = {"ok": False, "description": f"Unauthorized for {secret_token}"}
    with patch("backend.services.notification_service.requests.post", return_value=bad_resp):
        res = send_telegram_alert("Hello", settings=cfg)
        assert res["sent"] is False
        assert res["status"] == "FAILED"
        assert secret_token not in res["reason"]
        assert "[REDACTED]" in res["reason"]

    with patch(
        "backend.services.notification_service.requests.post",
        side_effect=req_lib.ConnectionError(f"failed https://api.telegram.org/bot{secret_token}/sendMessage"),
    ):
        res2 = send_telegram_alert("Hello", settings=cfg)
        assert res2["sent"] is False
        assert res2["status"] == "FAILED"
        assert secret_token not in res2["reason"]


def test_multichannel_succeeds_when_twilio_fails_and_telegram_succeeds():
    cfg = load_settings(
        {
            "APP_ENV": "TESTING",
            "TWILIO_ENABLED": "true",
            "TWILIO_ACCOUNT_SID": "ACtest",
            "TWILIO_AUTH_TOKEN": "token",
            "TWILIO_FROM_NUMBER": "+15550000001",
            "ADMIN_ALERT_PHONE": "+910000000099",
            "TELEGRAM_ENABLED": "true",
            "TELEGRAM_BOT_TOKEN": "123:TOKEN",
            "TELEGRAM_ADMIN_CHAT_ID": "555666",
        }
    )
    mock_twilio = MagicMock()
    mock_twilio.messages.create.side_effect = RuntimeError("Geo permission blocked")

    mock_tg = MagicMock(status_code=200)
    mock_tg.json.return_value = {"ok": True, "result": {"message_id": 101}}

    with (
        patch("twilio.rest.Client", return_value=mock_twilio),
        patch("backend.services.notification_service.requests.post", return_value=mock_tg),
    ):
        res = notify_administrator("ER-99", 95, "CRITICAL", settings=cfg)
        assert res["sent"] is True
        assert res["status"] == "SENT"
        assert res["channels"]["twilio"]["status"] == "FAILED"
        assert res["channels"]["telegram"]["status"] == "SENT"


def test_email_disabled_and_unconfigured():
    cfg_off = load_settings(
        {
            "APP_ENV": "TESTING",
            "EMAIL_ENABLED": "false",
            "SMTP_USERNAME": "bot@example.com",
            "SMTP_PASSWORD": "secret",
        }
    )
    with patch("backend.services.notification_service.smtplib.SMTP") as mock_smtp:
        res = send_email_alert("admin@example.com", "Subj", "Body", settings=cfg_off)
        assert res["sent"] is False
        assert res["status"] == "SKIPPED"
        mock_smtp.assert_not_called()

    cfg_missing = load_settings(
        {
            "APP_ENV": "TESTING",
            "EMAIL_ENABLED": "true",
            "SMTP_USERNAME": "",
            "SMTP_PASSWORD": "",
        }
    )
    res2 = send_email_alert("admin@example.com", "Subj", "Body", settings=cfg_missing)
    assert res2["sent"] is False
    assert res2["status"] == "UNCONFIGURED"


def test_email_volunteer_dispatch_success_and_map_link():
    cfg = load_settings(
        {
            "APP_ENV": "TESTING",
            "TWILIO_ENABLED": "false",
            "TELEGRAM_ENABLED": "false",
            "EMAIL_ENABLED": "true",
            "SMTP_HOST": "smtp.gmail.com",
            "SMTP_PORT": "587",
            "SMTP_USE_TLS": "true",
            "SMTP_USERNAME": "frostlink@example.com",
            "SMTP_PASSWORD": "app-password-secret",
        }
    )
    mock_server = MagicMock()
    mock_ctx = MagicMock()
    mock_ctx.__enter__.return_value = mock_server

    with patch("backend.services.notification_service.smtplib.SMTP", return_value=mock_ctx) as mock_smtp:
        res = notify_assigned_volunteer(
            volunteer_phone=None,
            volunteer_email="vol1@example.com",
            request_id="ER-55",
            priority_level="CRITICAL",
            latitude=28.6139,
            longitude=77.2090,
            settings=cfg,
        )
        assert res["sent"] is True
        assert res["status"] == "SENT"
        assert res["channels"]["email"]["status"] == "SENT"
        mock_smtp.assert_called_once_with("smtp.gmail.com", 587, timeout=12)
        mock_server.starttls.assert_called_once()
        mock_server.login.assert_called_once_with("frostlink@example.com", "app-password-secret")
        sent_msg = mock_server.send_message.call_args.args[0]
        assert sent_msg["To"] == "vol1@example.com"
        assert "ER-55" in sent_msg["Subject"]
        assert "openstreetmap.org" in sent_msg.get_content()


def test_email_failure_redacts_smtp_password():
    secret_pw = "MY_SUPER_SECRET_APP_PW"
    cfg = load_settings(
        {
            "APP_ENV": "TESTING",
            "EMAIL_ENABLED": "true",
            "SMTP_USERNAME": "frostlink@example.com",
            "SMTP_PASSWORD": secret_pw,
        }
    )
    mock_server = MagicMock()
    mock_server.login.side_effect = RuntimeError(f"Auth rejected for {secret_pw}")
    mock_ctx = MagicMock()
    mock_ctx.__enter__.return_value = mock_server

    with patch("backend.services.notification_service.smtplib.SMTP", return_value=mock_ctx):
        res = send_email_alert("admin@example.com", "Test", "Body", settings=cfg)
        assert res["sent"] is False
        assert res["status"] == "FAILED"
        assert secret_pw not in res["reason"]
        assert "[REDACTED]" in res["reason"]
