# FrostLink Backend Architecture

## Overview

FrostLink separates **presentation** (Streamlit `pages/`) from **business logic, security, intelligence, and cloud integrations** (`backend/`).

## Module Layout

| Package | Responsibility |
| --- | --- |
| `backend/config/` | Environment profiles (`DEVELOPMENT`, `TESTING`, `PRODUCTION`), settings validation, structured JSON logging |
| `backend/database/` | SQLAlchemy 2.0 ORM models, PostgreSQL (`psycopg 3`) / SQLite engine factory, Pydantic v2 schemas, SQL migrations, synthetic seed data |
| `backend/authentication/` | Argon2id password hashing, HMAC-signed session tokens, login rate limiting, RBAC & record-level ownership guards |
| `backend/intelligence/` | Explainable priority engine, Haversine volunteer matcher, rule-based cold-wave risk engine, optional Colab Joblib ML predictor |
| `backend/services/` | Emergency lifecycle & concurrency-safe assignment, volunteers, shelters, inventory/shortages, OpenWeather + caching, Twilio SMS, analytics |
| `backend/aws/` | Boto3 client factory (IAM roles / LocalStack), private encrypted S3 uploads with presigned URLs, CloudWatch metrics & health |
| `backend/agents/` | Optional read-only Strands Agents coordinator assistant with deterministic fallback |
| `backend/utils/` | Haversine geo helpers, input validators, status state machine, sliding-window rate limiter, serializers |
| `ml/` | Shared preprocessing contract and inference wrapper for Colab-exported `ml/models/cold_risk_model.joblib` |

## Emergency Lifecycle Workflow

```mermaid
flowchart LR
    A["Citizen submits request"] --> B["Validate & store (PENDING)"]
    B --> C["Calculate priority score"]
    C --> D["Admin views ranked queue"]
    D --> E["Recommend volunteers (Haversine)"]
    E --> F["Admin assigns volunteer (atomic UPDATE -> ASSIGNED)"]
    F --> G["Volunteer starts task (IN_PROGRESS)"]
    G --> H["Volunteer resolves task (RESOLVED)"]
    H --> I["Activity log & analytics updated"]
```

## Concurrency & Safety

- **Duplicate prevention**: optional `idempotency_key` unique constraint on `emergency_requests`.
- **Race-free volunteer assignment**: `assign_volunteer()` uses a conditional SQL `UPDATE ... WHERE status = 'PENDING' AND assigned_volunteer_id IS NULL` so concurrent coordinators cannot double-assign the same request.
- **No silent fallbacks for weather**: `get_weather_risk()` clearly labels `data_source` as `OBSERVED`, `CACHED`, or `SIMULATED`.
- **Read-only AI agent**: `emergency_agent.py` cannot mutate records or assign volunteers autonomously.
