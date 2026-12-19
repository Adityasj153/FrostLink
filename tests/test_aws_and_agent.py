"""Tests for S3 storage service, CloudWatch helper, and optional Strands agent."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from backend.agents.emergency_agent import build_operational_briefing, run_coordinator_agent
from backend.authentication.permissions import AuthorizationError
from backend.aws.cloudwatch_service import CloudWatchService
from backend.aws.s3_service import S3StorageService
from backend.config.settings import load_settings


def test_s3_upload_validates_and_uses_private_encryption():
    mock_client = MagicMock()
    mock_client.generate_presigned_url.return_value = "https://s3.local/presigned"
    cfg = load_settings({"APP_ENV": "TESTING", "AWS_S3_BUCKET": "frostlink-test"})
    service = S3StorageService(settings=cfg, client=mock_client)

    res = service.upload_emergency_photo(
        file_bytes=b"\xff\xd8\xff\xe0fakejpegbytes",
        filename="photo 1.jpg",
        content_type="image/jpeg",
        request_id="ER-001",
    )
    assert res["bucket"] == "frostlink-test"
    assert res["presigned_url"] == "https://s3.local/presigned"

    call_kwargs = mock_client.put_object.call_args.kwargs
    assert call_kwargs["ServerSideEncryption"] == "AES256"
    assert "ACL" not in call_kwargs

    # Reject unsafe extension
    with pytest.raises(ValueError, match="Unsupported file extension"):
        service.upload_emergency_photo(
            file_bytes=b"abc",
            filename="malware.exe",
            content_type="application/octet-stream",
            request_id="ER-001",
        )


def test_cloudwatch_disabled_safe_noop():
    cfg = load_settings({"APP_ENV": "TESTING", "CLOUDWATCH_ENABLED": "false"})
    cw = CloudWatchService(settings=cfg)
    res = cw.put_metric("PendingEmergencies", 3)
    assert res["status"] == "DISABLED"
    assert res["published"] is False


def test_cloudwatch_enabled_mocked_and_health_snapshot(db_session):
    cfg = load_settings({"APP_ENV": "TESTING", "CLOUDWATCH_ENABLED": "true"})
    mock_cw = MagicMock()
    cw = CloudWatchService(settings=cfg, client=mock_cw)
    ok = cw.put_metric("PendingEmergencies", 4, dimensions={"Env": "TESTING"})
    assert ok["published"] is True
    assert ok["status"] == "PUBLISHED"
    mock_cw.put_metric_data.assert_called_once()

    mock_cw.put_metric_data.side_effect = RuntimeError("CW outage")
    fail = cw.put_metric("PendingEmergencies", 4)
    assert fail["published"] is False
    assert fail["status"] == "FAILED"

    snap = cw.get_health_snapshot()
    assert snap["status"] == "healthy"
    assert snap["database"]["status"] == "healthy"


def test_strands_agent_read_only_and_admin_only(db_session, seeded_actors):
    admin = seeded_actors["admin"]
    cit1 = seeded_actors["citizen1"]

    with pytest.raises(AuthorizationError):
        build_operational_briefing(actor=cit1, session=db_session)

    res = run_coordinator_agent("Summarize pending emergencies", actor=admin, session=db_session)
    assert res["agent_used"] == "DETERMINISTIC_FALLBACK"
    assert res["briefing"]["mode"] == "READ_ONLY_DECISION_SUPPORT"
