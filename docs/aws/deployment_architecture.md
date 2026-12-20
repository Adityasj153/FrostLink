# FrostLink — AWS Single-EC2 Staging Architecture (`ap-south-1`)

**Goal:** Zero-out-of-pocket (₹0) staging deployment on a new AWS Free Plan account (`$100` credits previously observed).

```mermaid
flowchart LR
    Operator["Operator / Reviewer"] -->|"SSM Session Manager\n(preferred) or HTTPS tunnel"| EC2["Single EC2 Instance\nUbuntu 24.04 LTS\nap-south-1"]
    subgraph EC2
        App["frostlink-staging-app\n(Streamlit, non-root UID 10001)\n127.0.0.1:8501"]
        PG["frostlink-staging-postgres\n(PostgreSQL 16-alpine)\ninternal bridge only (5432 closed)"]
        Vol[("Docker Volume\nfrostlink_staging_pg_data")]
        App -->|"postgresql+psycopg://...@postgres:5432"| PG
        PG --- Vol
    end
    EC2 -->|"IAM Instance Role\n(no static keys)"| S3[("Private S3 Bucket\nBlock Public Access\nAES-256")]
    EC2 -->|"IAM Instance Role"| CW["CloudWatch Logs\n/frostlink/backend\n& Metrics"]
    App -->|"HTTPS (units=metric)"| OW["OpenWeather API"]
    App -.->|"Disabled by default"| TW["Twilio SMS API"]
```

## Components & Security Boundaries
- **No paid networking/DB extras**: No NAT Gateway, no ALB, no RDS, no Elastic IP, no multi-EC2 cluster.
- **Database isolation**: PostgreSQL 16 runs on `frostlink_internal` Docker bridge with **zero host/public port mappings**.
- **App binding**: Streamlit binds to `127.0.0.1:8501:8501` inside the host — never directly open to `0.0.0.0:8501` via Security Group.
- **Admin access**: AWS Systems Manager (SSM) Session Manager (no inbound SSH port `22` required).
  - EC2 role attaches AWS managed policy `arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore` (separate from `FrostLinkStagingAppPolicy`).
  - Operator IAM identity requires `ssm:StartSession`, `ssm:TerminateSession`, `ssm:DescribeSessions`, and `ec2:DescribeInstances` (no `AdministratorAccess` or `AmazonSSMFullAccess`).
- **Outbound Network (No NAT Gateway)**: EC2 launches in a default/public VPC subnet with an Internet Gateway and Security Group **outbound HTTPS (`443`)** allowed. This provides outbound connectivity for SSM Agent, Docker image pulls, GitHub `git fetch`, S3, CloudWatch, and OpenWeather without a NAT Gateway.
- **S3 Security**: Private bucket, Block Public Access ON (all 4 flags), Bucket Owner Enforced (ACLs disabled), SSE-S3 (`AES256`), no website hosting, no CORS. Bucket versioning is **disabled** for staging to avoid duplicate object storage costs; an optional 1-day lifecycle rule may expire `emergencies/SMOKE-TEST/`.
- **CloudWatch**: Log group `/frostlink/backend` (14-day retention recommended to minimize storage cost); custom metrics in namespace `FrostLink/EmergencyOps` only when `CLOUDWATCH_ENABLED=true`.
