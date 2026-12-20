"""Unit tests for backend.services.notification_service using mocks (no paid API calls)."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from backend.config.settings import load_settings
from backend.services.notification_service import (
    notify_administrator,
    notify_assigned_volunteer,
    send_emergency_notification,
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
