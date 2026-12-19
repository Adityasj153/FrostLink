# FrostLink AWS Setup & LocalStack Guide

## 1. Local AWS Testing with LocalStack

Start LocalStack (works with Docker or Finch):

```bash
docker compose -f infrastructure/localstack/docker-compose.yml up -d
# or with Finch:
# finch compose -f infrastructure/localstack/docker-compose.yml up -d
```

Set in your local `.env`:

```env
APP_ENV=DEVELOPMENT
AWS_REGION=ap-south-1
AWS_ENDPOINT_URL=http://localhost:4566
AWS_S3_BUCKET=frostlink-emergency-media-dev
```

## 2. Provisioning Supporting AWS Resources (SAM CLI)

```bash
sam validate -t infrastructure/template.yaml
sam deploy --template-file infrastructure/template.yaml \
  --stack-name frostlink-infra-dev \
  --parameter-overrides EnvironmentName=dev MediaBucketName=<YOUR-UNIQUE-BUCKET> \
  --capabilities CAPABILITY_NAMED_IAM
```

## 3. Production Deployment (EC2 + Amazon RDS)

1. Provision an **Amazon RDS PostgreSQL** instance in a private subnet with TLS enabled (`?sslmode=require`).
2. Attach the `FrostLinkAppPolicy-<env>` IAM managed policy created by `template.yaml` to the EC2 instance role. Do **not** store static AWS access keys on EC2.
3. Configure `.env` with `APP_ENV=PRODUCTION`, managed `DATABASE_URL`, a strong `AUTH_SECRET_KEY` (>= 32 chars), and leave `AWS_ENDPOINT_URL` empty.
4. Apply `backend/database/migrations/001_initial_schema.sql` against RDS.
5. Enable CloudWatch metrics (`CLOUDWATCH_ENABLED=true`).
6. Run via systemd or container (`Dockerfile`) behind HTTPS reverse proxy.

> **Verification status**: LocalStack and AWS cloud deployment steps have not been executed in this sandboxed environment; validate against your AWS account or local container runtime before production cutover.
