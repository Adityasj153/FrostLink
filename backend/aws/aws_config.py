"""AWS boto3 client factory supporting IAM roles (prod) and LocalStack (dev)."""

from __future__ import annotations

from typing import Any

import boto3
from botocore.config import Config

from backend.config.settings import Settings, get_settings


def create_aws_client(
    service_name: str,
    settings: Settings | None = None,
    **kwargs: Any,
) -> Any:
    """Create a boto3 client using the standard AWS credential chain.

    Never hardcodes AWS access keys or secret keys. Uses ``AWS_ENDPOINT_URL``
    only when explicitly set (e.g., LocalStack in DEVELOPMENT).
    """
    cfg = settings or get_settings()
    client_kwargs: dict[str, Any] = {
        "region_name": cfg.aws_region,
        "config": Config(
            retries={"max_attempts": 3, "mode": "standard"},
            connect_timeout=5,
            read_timeout=15,
        ),
    }
    if cfg.aws_endpoint_url:
        client_kwargs["endpoint_url"] = cfg.aws_endpoint_url
    client_kwargs.update(kwargs)
    return boto3.client(service_name, **client_kwargs)
