# FrostLink Database Schema

Target database: **PostgreSQL 14+** (Amazon RDS in production) via SQLAlchemy 2.0 + `psycopg 3`.
SQLite is supported automatically for local development and isolated pytest execution.

Migration file: [`backend/database/migrations/001_initial_schema.sql`](../backend/database/migrations/001_initial_schema.sql)

## Tables

1. **`users`**: User accounts (`CITIZEN`, `VOLUNTEER`, `ADMIN`), Argon2id `password_hash`, optional `external_identity_ref`, unique `email`.
2. **`volunteers`**: Linked 1:1 to `users`, JSON `skills`, WGS84 coordinates, `availability_status` (`AVAILABLE`, `BUSY`, `OFFLINE`), non-negative `active_task_count`.
3. **`emergency_requests`**: Citizen-submitted incidents with check constraints on coordinates, `people_count >= 1`, `severity` in `[1, 5]`, `priority_score` in `[0, 100]`, lifecycle `status`, optional `assigned_volunteer_id`, unique `idempotency_key`.
4. **`shelters`**: Relief shelters with coordinates, `total_capacity`, `occupied_capacity <= total_capacity`, `is_active`.
5. **`inventory`**: Per-shelter relief stock (`BLANKETS`, `FOOD`, `CLOTHING`, `MEDICAL_SUPPLIES`), unique `(shelter_id, item_type)`, non-negative `quantity`.
6. **`emergency_activity_log`**: Immutable timestamped audit trail for request creation, assignment, and status transitions.
7. **`weather_observation_cache`**: Grid-keyed OpenWeather observation cache to minimize API usage and distinguish `OBSERVED` vs `CACHED` data.
