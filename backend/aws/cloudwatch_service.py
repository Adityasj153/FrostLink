"""Amazon CloudWatch operational metrics and health monitoring helper."""

from __future__ import annotations

from typing import Any

from backend.aws.aws_config import create_aws_client
from backend.config.logging_config import get_logger
from backend.config.settings import Settings, get_settings
from backend.database.connection import check_db_health

logger = get_logger("aws.cloudwatch_service")


class CloudWatchService:
    """Emits custom operational metrics and structured health events to CloudWatch."""

    def __init__(
        self,
        settings: Settings | None = None,
        client: Any | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self._client = client

    @property
    def client(self) -> Any:
        if self._client is None:
            self._client = create_aws_client("cloudwatch", settings=self.settings)
        return self._client

    def put_metric(
        self,
        metric_name: str,
        value: float,
        unit: str = "Count",
        dimensions: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        """Publish a custom metric to CloudWatch when enabled; otherwise log locally."""
        if not self.settings.cloudwatch_enabled:
            logger.debug(
                "CloudWatch disabled; metric logged locally",
                extra={
                    "event": "cloudwatch.metric_local",
                    "metric_name": metric_name,
                    "value": value,
                    "unit": unit,
                },
            )
            return {"published": False, "status": "DISABLED", "metric_name": metric_name, "value": value}

        metric_datum: dict[str, Any] = {
            "MetricName": metric_name,
            "Value": float(value),
            "Unit": unit,
        }
        if dimensions:
            metric_datum["Dimensions"] = [{"Name": k, "Value": v} for k, v in dimensions.items()]

        try:
            self.client.put_metric_data(
                Namespace=self.settings.cloudwatch_namespace,
                MetricData=[metric_datum],
            )
            return {"published": True, "status": "PUBLISHED", "metric_name": metric_name, "value": value}
        except Exception as exc:
            logger.error(
                "CloudWatch metric publish failed",
                extra={"event": "cloudwatch.metric_error", "error": str(exc)},
            )
            return {"published": False, "status": "FAILED", "error": str(exc)}

    def get_health_snapshot(self) -> dict[str, Any]:
        """Collect application and database health status for monitoring."""
        db_health = check_db_health()
        overall = "healthy" if db_health.get("status") == "healthy" else "degraded"
        return {
            "status": overall,
            "environment": self.settings.app_env.value,
            "database": db_health,
            "cloudwatch_enabled": self.settings.cloudwatch_enabled,
            "s3_bucket": self.settings.aws_s3_bucket,
        }
