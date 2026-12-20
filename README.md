# FrostLink — Intelligent Cold-Wave Emergency Response Platform

[![Live Demo](https://img.shields.io/badge/Live%20Demo-frostlink--live.duckdns.org-0284C7?style=flat-square&logo=streamlit&logoColor=white)](https://frostlink-live.duckdns.org)
[![Python](https://img.shields.io/badge/Python-3.11-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![Streamlit](https://img.shields.io/badge/Frontend-Streamlit-FF4B4B?style=flat-square&logo=streamlit&logoColor=white)](https://streamlit.io/)
[![PostgreSQL](https://img.shields.io/badge/Database-PostgreSQL%2016-4169E1?style=flat-square&logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![Scikit-learn](https://img.shields.io/badge/ML-Scikit--learn-F7931E?style=flat-square&logo=scikitlearn&logoColor=white)](https://scikit-learn.org/)
[![AWS](https://img.shields.io/badge/Cloud-AWS%20EC2-232F3E?style=flat-square&logo=amazonaws&logoColor=white)](https://aws.amazon.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green?style=flat-square)](LICENSE)

**FrostLink** is a full-stack cold-wave emergency response platform that connects vulnerable communities, NGOs, night shelters, and field volunteers. It combines role-based emergency triage, interactive Leaflet/OpenStreetMap shelter discovery, weather-informed ML cold-wave risk assessment, relief inventory tracking, and multi-channel notifications (in-app inbox, Email SMTP, and optional Twilio SMS).

> **Live Demo:** https://frostlink-live.duckdns.org  
> *Hosted on a single AWS EC2 instance (`ap-south-1`). Availability may vary during maintenance or server downtime.*

---

## Key Capabilities

| Workspace / Feature | Description |
| --- | --- |
| **🏠 Home & Auth (`app.py`)** | Role-aware dashboard with live KPIs, overview Leaflet map, Argon2id sign-in/registration, and HMAC-SHA256 signed session tokens. |
| **🆘 Citizen Portal (`pages/1_Citizen.py`)** | Submit cold-wave emergency requests (with idempotency protection and explainable priority scoring), discover nearby open shelters by radius, and track request audit history. |
| **🤝 Volunteer Hub (`pages/2_Volunteer.py`)** | Volunteer onboarding, availability toggle (`AVAILABLE`, `BUSY`, `OFFLINE`), scoped mission queue, status updates (`ASSIGNED → IN_PROGRESS → RESOLVED`), and mission map. |
| **🛡️ Admin / NGO Command (`pages/3_Admin.py`)** | Dynamic waiting-time-ranked triage queue, Haversine/skills volunteer recommendations, atomic assignment (prevents double-assignment), relief inventory shortage alerts, volunteer roster, and Altair analytics. |
| **🛏️ Shelter Directory (`pages/4_Shelters.py`)** | Searchable shelter directory with occupancy bars, proximity filtering on a custom **Leaflet + OpenStreetMap** map, and admin capacity management. |
| **🌡️ Weather & ML Risk (`pages/5_Weather_Risk.py`)** | Live **OpenWeather API** integration with database caching, transparent simulated fallback tagging, and cold-wave risk inference from the trained Scikit-learn model (or rule-based baseline fallback). |
| **🔔 Notifications (`pages/6_Notifications.py`)** | Persistent database-backed in-app notification inbox with unread sidebar badge, mark-read controls, and record ownership checks—paired with optional **Email (SMTP)** and **Twilio SMS** dispatch. |

---

## System Architecture

```mermaid
flowchart LR
    U["Citizens / Volunteers / Admins"] --> UI["Streamlit Multipage UI"]
    UI --> L["Leaflet + OpenStreetMap Component"]
    UI --> AD["utils/backend_client.py"]
    AD --> SVC["Backend Services (backend/services/)"]
    AD --> AUTH["Auth & RBAC (Argon2id + HMAC Tokens)"]
    SVC --> DB[("PostgreSQL 16 / SQLite Dev Fallback")]
    SVC --> ML["ColdWaveMLPredictor (Joblib / Rule Baseline)"]
    SVC --> WX["OpenWeather API (+ DB Cache)"]
    SVC --> NTF["In-App Inbox + Email (SMTP) + Twilio SMS"]
    SVC --> AWS["AWS EC2 / S3 / CloudWatch / IAM"]
```

---

## Technology Stack

| Layer | Technologies |
| --- | --- |
| **Frontend** | Streamlit (`st.navigation`), Altair, custom CSS theme |
| **Maps** | Direct Leaflet 1.9.4 + OpenStreetMap component (`utils/maps.py`) |
| **Backend** | Python 3.11, Pydantic v2, modular service architecture (`backend/`) |
| **Database** | PostgreSQL 16 (production/Docker) with SQLAlchemy 2.0 + Psycopg 3; SQLite fallback for local dev |
| **Security & Auth** | Argon2id password hashing (`argon2-cffi`), HMAC-SHA256 session tokens, RBAC & ownership guards, sliding-window rate limiting |
| **Notifications** | Persistent in-app `notifications` table, Email via SMTP (`smtplib`), optional Twilio SMS |
| **Weather & ML** | OpenWeather API with DB caching; Scikit-learn, Pandas, NumPy, Joblib |
| **Cloud & DevOps** | AWS EC2, S3 (private encrypted uploads), CloudWatch, IAM, Docker & Docker Compose |
| **Testing** | Pytest & pytest-cov (unit, RBAC, frontend integration, and live PostgreSQL tests) |

---

## Cold-Wave Risk ML Model

FrostLink includes a reproducible Scikit-learn model trained on **real historical weather data** and wired directly into `backend/intelligence/ml_predictor.py`:

- **Dataset:** 10 years of hourly observations for **New Delhi (`28.6139°N, 77.2090°E`)** from the [Open-Meteo ERA5 Historical Archive](https://open-meteo.com/en/docs/historical-weather-api) (`2016-01-01` to `2025-12-31`, `87,648` cleaned rows; documented in [data/README.md](data/README.md)).
- **Input Features:** `temperature_c`, `wind_speed_ms`, `humidity_pct`, `wind_chill_c` (WMO formula).
- **Target:** Peak cold-wave exposure tier over the **next 24 hours** (`t+1 .. t+24`) based on IMD-plains-inspired wind-chill thresholds (`LOW > 10°C`, `MODERATE 6–10°C`, `HIGH 4–6°C`, `CRITICAL <= 4°C`).
- **Validation:** Strict chronological holdout (`2016–2022` train → `2023–2025` test; `8,640` winter Nov–Feb test rows).
- **Selected Model:** `Random Forest (d10)` saved at `ml/models/cold_risk_model.joblib` (with automatic fallback to the rule-based baseline if unavailable).

| Evaluation Subset | Accuracy | Macro-F1 | CRITICAL Precision | CRITICAL Recall |
| --- | :---: | :---: | :---: | :---: |
| All-Year Test (`2023–2025`, `n=26,280`) | `0.892` | `0.487` | `0.524` | `0.307` |
| Winter Test (`Nov–Feb 2023–2025`, `n=8,640`) | `0.682` | `0.461` | `0.555` | `0.307` |

Visual evaluation artifacts: [Model Comparison](ml/models/model_comparison.png) · [Confusion Matrix](ml/models/confusion_matrix.png) · [Model Metadata](ml/models/model_metadata.json)

> **Disclaimer:** Cold-wave risk predictions and rule-based scores are for **decision support only** and are not official meteorological warnings. Trained on a single city (New Delhi ERA5 grid); always consult official IMD/emergency authority advisories.

---

## Project Structure

```text
FrostLink/
├── app.py                          # Streamlit router (st.navigation) & Home dashboard
├── pages/
│   ├── 1_Citizen.py                # Emergency submission, shelter finder & tracking
│   ├── 2_Volunteer.py              # Volunteer profile, availability & mission updates
│   ├── 3_Admin.py                  # Triage, volunteer matching, inventory & analytics
│   ├── 4_Shelters.py               # Shelter directory, Leaflet map & capacity updates
│   ├── 5_Weather_Risk.py           # Weather observations & ML cold-wave risk panel
│   └── 6_Notifications.py          # Persistent in-app notifications inbox
├── utils/
│   ├── backend_client.py           # Integration facade bridging Streamlit & backend
│   ├── maps.py                     # Direct Leaflet + OpenStreetMap component
│   └── ui.py                       # Shared CSS theme, KPI cards, sidebar & pills
├── backend/
│   ├── authentication/             # Argon2id hashing, session tokens & RBAC guards
│   ├── aws/                        # S3, CloudWatch & Boto3 helpers
│   ├── config/                     # Profile-aware settings & structured JSON logging
│   ├── database/                   # SQLAlchemy ORM, schemas, seed & SQL migrations
│   ├── intelligence/               # Priority engine, matching, risk rules & ML predictor
│   ├── services/                   # Emergency, volunteer, shelter, inventory, weather, notification & analytics
│   └── utils/                      # Geo utilities, validators & serializers
├── ml/                             # Data fetch, training pipeline & Joblib model artifacts
├── notebooks/                      # Reproducible training notebook (Colab-friendly)
├── infrastructure/                 # Docker Compose (PostgreSQL, LocalStack, staging) & SAM template
├── scripts/                        # External integration verifier & AWS EC2 deploy scripts
├── tests/                          # Automated unit, integration & PostgreSQL tests
└── docs/                           # Architecture, API contract, schema & AWS guides
```

---

## Quick Start (Local Development)

### 1. Clone and install dependencies
```powershell
git clone https://github.com/Adityasj153/FrostLink.git
cd FrostLink
python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux/macOS:
# source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure environment variables
```powershell
cp .env.example .env
```
By default, development runs immediately against a local SQLite database (`frostlink_dev.db`). **Never commit `.env` or secrets.**

#### Optional: Use PostgreSQL 16 via Docker Compose
```powershell
docker compose -f infrastructure/postgres/docker-compose.yml up -d --wait
```
Then set in `.env`:
```env
DATABASE_URL=postgresql+psycopg://frostlink_user:frostlink_local_dev_password@localhost:5432/frostlink
```
*(Migrations `001_initial_schema.sql` and `002_notifications.sql` run automatically on fresh container startup.)*

### 3. Seed synthetic development accounts
```powershell
python -m backend.database.seed
```
| Role | Email | Password |
| --- | --- | --- |
| **Admin** | `admin@frostlink.local` | `AdminDemo!2026` |
| **Volunteer** | `vol1@frostlink.local` | `VolunteerDemo!2026` |
| **Citizen** | `citizen1@frostlink.local` | `CitizenDemo!2026` |

> *Synthetic demo accounts only — seeding is blocked outside `DEVELOPMENT` (`APP_ENV=PRODUCTION` enforces strict safety checks).*

### 4. Run the application
```powershell
streamlit run app.py
```

### 5. Run the test suite
```powershell
# Default suite (SQLite + mocked external services)
pytest -v

# Include live PostgreSQL integration tests
$env:TEST_POSTGRES_URL="postgresql+psycopg://frostlink_user:frostlink_local_dev_password@localhost:5432/frostlink"
pytest -v
```

---

## External Integrations & Verification

Verify environment configuration and optional external services safely (secrets are never printed):

```powershell
# Check redacted config presence
python scripts/verify_external_integrations.py --config

# Test live OpenWeather API + DB caching
python scripts/verify_external_integrations.py --openweather

# Send one SMTP email smoke test (requires EMAIL_ENABLED=true and SMTP_* in .env)
python scripts/verify_external_integrations.py --email --confirm-email

# Validate Twilio auth / send one SMS smoke test (requires TWILIO_ENABLED=true)
python scripts/verify_external_integrations.py --verify-twilio-auth
python scripts/verify_external_integrations.py --twilio --send-sms-to +91YOUR_VERIFIED_NUMBER --confirm-sms
```

---

## Documentation

- [System Architecture](docs/architecture.md)
- [Service & Frontend API Contract](docs/api_contract.md)
- [Database Schema](docs/database_schema.md)
- [Implementation Status & Coverage](docs/implementation_status.md)
- [AWS & LocalStack Setup](docs/aws_setup.md)
- [AWS Deployment Guide](docs/aws/deployment_guide.md) · [Architecture](docs/aws/deployment_architecture.md) · [Cost Estimate](docs/aws/cost_estimate.md)
- [ML Model Integration Contract](ml/README.md) · [Historical Dataset Notes](data/README.md)

---

## Security & Important Notes

- **Secrets management:** `.env` and `.streamlit/secrets.toml` are gitignored; use IAM instance roles on EC2 rather than static AWS keys.
- **Data tagging:** Seeded shelters, requests, and user profiles are synthetic placeholders. Fallback weather data is explicitly tagged `SIMULATED`.
- **Map attribution:** Map tiles provided by [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors via Leaflet.
- **Decision support only:** Do not rely on unvalidated prototype predictions as official emergency warnings.

---

## License

Released under the [MIT License](LICENSE).
