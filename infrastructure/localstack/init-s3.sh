#!/usr/bin/env bash
set -euo pipefail
awslocal s3 mb s3://frostlink-emergency-media-dev || true
awslocal s3api put-public-access-block \
  --bucket frostlink-emergency-media-dev \
  --public-access-block-configuration \
  BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
echo "LocalStack S3 bucket ready: frostlink-emergency-media-dev"
