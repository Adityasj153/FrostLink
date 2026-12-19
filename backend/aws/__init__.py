"""AWS integration package for FrostLink (S3, CloudWatch, LocalStack-compatible)."""

from backend.aws.aws_config import create_aws_client
from backend.aws.cloudwatch_service import CloudWatchService
from backend.aws.s3_service import S3StorageService

__all__ = ["CloudWatchService", "S3StorageService", "create_aws_client"]
