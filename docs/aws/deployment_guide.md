# FrostLink — AWS Console Deployment Guide (Approval Required)

> **Preparation only.** Do **not** execute any AWS Console creation step until Milestone I is reviewed and approved.

## 1. Set Up Billing Alert (First)
1. Open **AWS Billing and Cost Management → Budgets → Create budget**.
2. Create a **Zero-spend budget** (or `$1` credit-usage alert) pointing to your email.
3. Confirm account remains on **AWS Free Plan** (do **not** upgrade to Paid Plan).

## 2. Create Private Staging S3 Bucket (`ap-south-1`)
1. Open **S3 → Create bucket**, Region: `ap-south-1 (Mumbai)`.
2. Name: globally unique name (e.g., `frostlink-staging-media-<unique-suffix>`).
3. **Object Ownership**: `ACLs disabled (Bucket owner enforced)`.
4. **Block Public Access**: Keep **all 4 checkboxes ON**.
5. **Default Encryption**: `SSE-S3 (AES256)`.

## 3. Create CloudWatch Log Group (`ap-south-1`)
1. Open **CloudWatch → Logs → Log groups → Create log group**.
2. Name: `/frostlink/backend`.
3. Retention: **14 days** (2 weeks).

## 4. Create Least-Privilege IAM Role (`FrostLinkStagingEC2Role`)
1. Open **IAM → Policies → Create policy → JSON**.
2. Paste [iam_policy.json](file:///f:/FrostLink/docs/aws/iam_policy.json), replacing:
   - `REPLACE_WITH_UNIQUE_STAGING_BUCKET` with your staging bucket name.
   - `REPLACE_WITH_ACCOUNT_ID` with your 12-digit AWS Account ID.
3. Name policy `FrostLinkStagingAppPolicy`.
4. Open **IAM → Roles → Create role → AWS service → EC2**.
5. Attach **both** `FrostLinkStagingAppPolicy` and `arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore` (do **not** attach `AdministratorAccess` or `AmazonSSMFullAccess`).
6. Name role `FrostLinkStagingEC2Role`. Trust policy matches [iam_trust_policy.json](file:///f:/FrostLink/docs/aws/iam_trust_policy.json).

## 5. Launch Single EC2 Instance (`ap-south-1`)
1. **AMI**: Ubuntu Server 24.04 LTS (64-bit x86).
2. **Instance type**: Free-Plan-eligible `t3.micro` (or `t2.micro` per Console badge).
3. **Storage**: 20–30 GiB `gp3`.
4. **Security Group**: **No inbound `5432`, no inbound `8501`, no inbound `22` if using SSM.** Outbound HTTPS (`443`) allowed.
5. **Advanced details → IAM instance profile**: Select `FrostLinkStagingEC2Role`.

## 6. Bootstrap, Configure `.env`, and Deploy a Committed SHA
```bash
# On EC2 (via SSM Session Manager):
bash scripts/aws/bootstrap_ec2.sh
# Populate /opt/frostlink/.env from .env.production.example (chmod 600)
bash scripts/aws/deploy_staging.sh <COMMIT_SHA>
```

## 7. Rollback
```bash
bash scripts/aws/rollback_staging.sh <PREVIOUS_COMMIT_SHA>
```
The PostgreSQL volume `frostlink_staging_pg_data` is preserved across all deployments and rollbacks.
