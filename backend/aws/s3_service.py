"""Private Amazon S3 storage service for emergency photograph uploads."""

from __future__ import annotations

import uuid
from typing import Any

from botocore.exceptions import ClientError

from backend.aws.aws_config import create_aws_client
from backend.config.logging_config import get_logger
from backend.config.settings import Settings, get_settings
from backend.utils.validators import validate_upload_file

logger = get_logger("aws.s3_service")


class S3StorageService:
    """Manages private S3 object uploads and short-lived presigned URLs.

    Security guarantees:
    - Never sets public-read ACLs.
    - Validates extension, MIME type, and file size prior to upload.
    - Uses server-side encryption (AES256).
    - Relies on IAM roles / standard credential chain (no hardcoded keys).
    """

    def __init__(
        self,
        settings: Settings | None = None,
        client: Any | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.bucket = self.settings.aws_s3_bucket
        self._client = client

    @property
    def client(self) -> Any:
        if self._client is None:
            self._client = create_aws_client("s3", settings=self.settings)
        return self._client

    def upload_emergency_photo(
        self,
        file_bytes: bytes,
        filename: str,
        content_type: str,
        request_id: str,
    ) -> dict[str, Any]:
        """Validate and upload an emergency photo to a private S3 bucket."""
        safe_name = validate_upload_file(
            filename=filename,
            content_type=content_type,
            size_bytes=len(file_bytes),
            max_mb=self.settings.aws_s3_max_upload_mb,
        )
        object_key = f"emergencies/{request_id}/{uuid.uuid4().hex[:10]}_{safe_name}"

        extra_args: dict[str, Any] = {
            "Bucket": self.bucket,
            "Key": object_key,
            "Body": file_bytes,
            "ContentType": content_type.split(";")[0].strip().lower(),
            "ServerSideEncryption": "AES256",
            "Metadata": {"request_id": request_id},
        }
        try:
            self.client.put_object(**extra_args)
        except ClientError as exc:
            logger.error(
                "S3 upload failed",
                extra={"event": "s3.upload_failed", "bucket": self.bucket, "error": str(exc)},
            )
            raise RuntimeError(f"Failed to upload file to S3: {exc}") from exc

        logger.info(
            "Uploaded emergency photo to private S3 bucket",
            extra={"event": "s3.upload_success", "bucket": self.bucket, "key": object_key},
        )
        return {
            "bucket": self.bucket,
            "object_key": object_key,
            "content_type": extra_args["ContentType"],
            "size_bytes": len(file_bytes),
            "presigned_url": self.generate_presigned_url(object_key),
        }

    def generate_presigned_url(
        self,
        object_key: str,
        expires_in_seconds: int | None = None,
    ) -> str:
        """Generate a time-limited presigned GET URL for a private object."""
        ttl = (
            expires_in_seconds
            if expires_in_seconds is not None
            else self.settings.aws_s3_presigned_ttl_seconds
        )
        try:
            return str(
                self.client.generate_presigned_url(
                    ClientMethod="get_object",
                    Params={"Bucket": self.bucket, "Key": object_key},
                    ExpiresIn=ttl,
                )
            )
        except ClientError as exc:
            logger.error(
                "Failed to generate presigned URL",
                extra={"event": "s3.presign_failed", "error": str(exc)},
            )
            raise RuntimeError(f"Failed to generate presigned URL: {exc}") from exc
