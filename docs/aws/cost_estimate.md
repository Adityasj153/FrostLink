# FrostLink — AWS Cost Estimate & Free Plan Considerations (`ap-south-1`)

> **Important:** Verify exact Free Plan eligibility, pricing, and remaining credits in the **AWS Billing & Cost Management Console** before creating any resource. Do **not** upgrade from the Free Plan to a Paid Plan.

| Resource | Proposed Config | Billing / Free Plan Considerations | Out-of-Pocket Target |
| --- | --- | --- | --- |
| EC2 Compute | 1× Free-Plan-eligible instance (`t3.micro` [1 GiB] or `t3.small` [2 GiB], Ubuntu 24.04 LTS, x86_64) | `t3.micro` (1 GiB) is tight for Ubuntu + Docker + PostgreSQL + Streamlit + scikit-learn under concurrent load; `t3.small` (2 GiB) is recommended if eligible/covered by credits. Verify exact Free Plan badge in EC2 Console (`ap-south-1`). | ₹0 (Free Plan / credits) |
| EBS Storage | 20–30 GiB `gp3` root volume | Fits typical Free Tier / Free Plan allowance (verify in Billing). | ₹0 |
| Public IPv4 | Auto-assigned ephemeral IPv4 (no Elastic IP) | AWS charges ~$0.005/hr (~$3.60/mo) for public IPv4 on running instances — covered by $100 credit pool while active; verify before launch. | Covered by credits |
| Amazon S3 | 1 private staging bucket (`< 1 GB`, AES-256) | Free Tier includes limited storage/requests; synthetic staging uploads are KB-scale. | ₹0 |
| CloudWatch Logs | `/frostlink/backend`, 14-day retention | Set 14-day retention and keep `CLOUDWATCH_ENABLED=false` initially to avoid unnecessary ingestion/metric charges. | ₹0 |
| Data Transfer | Minimal staging traffic | Keep under monthly egress allowance. | ₹0 |
| **Excluded Paid Services** | NAT Gateway, ALB, RDS, ElastiCache, OpenSearch | **Intentionally omitted** to keep staging at ₹0 out of pocket. | ₹0 |

### Cost Controls, Alerts & Cleanup
- **AWS Budgets**: Configure both a **`$1` actual-cost** alert and a **`$1` forecasted-cost** alert (where supported) with email notification.
- **Important limitation**: **AWS Budgets alerts do NOT automatically stop resources or cap spending** — manual cost monitoring in Billing Console is required.
- **EC2 Stop Procedure**: When not actively testing, stop (do not leave running) the EC2 instance in **EC2 Console → Instance state → Stop instance** to conserve compute/IPv4 credits.
- **Cleanup Procedure**: Terminate the EC2 instance, delete the staging S3 bucket (after emptying), delete `/frostlink/backend` log group, and delete `FrostLinkStagingEC2Role` / `FrostLinkStagingAppPolicy`.
