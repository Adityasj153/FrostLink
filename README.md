# FrostLink – Intelligent Cold-Wave Emergency Response Platform

FrostLink connects citizens requiring winter emergency assistance with volunteers, NGOs, and nearby shelters.

## Quick Start (Local Development)

1. **Create a virtual environment and install dependencies**
   ```bash
   python -m venv .venv
   # Windows:
   .venv\Scripts\activate
   # Linux/macOS:
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

2. **Configure environment**
   ```bash
   cp .env.example .env
   ```
   Defaults run immediately against a local SQLite database (`frostlink_dev.db`). For PostgreSQL, set `DATABASE_URL=postgresql+psycopg://...`.

3. **Initialize schema & synthetic seed data**
   ```bash
   python -m backend.database.seed
   ```
   Demo accounts (synthetic, non-PII):
   - Admin: `admin@frostlink.local` / `AdminDemo!2026`
   - Citizen: `citizen1@frostlink.local` / `CitizenDemo!2026`
   - Volunteer: `vol1@frostlink.local` / `VolunteerDemo!2026`

4. **Run the automated test suite**
   ```bash
   pytest -v
   ```

## Documentation

- [Architecture](docs/architecture.md)
- [Service & Frontend API Contract](docs/api_contract.md)
- [Database Schema](docs/database_schema.md)
- [AWS & LocalStack Setup](docs/aws_setup.md)
- [Google Colab ML Model Integration](ml/README.md)

## Status

- **Backend**: Implemented under `backend/` and `ml/`.
- **Frontend**: Streamlit pages under `pages/` are ready to consume the documented services in `docs/api_contract.md`.
