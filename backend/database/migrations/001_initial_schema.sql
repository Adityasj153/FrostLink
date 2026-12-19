-- FrostLink Initial PostgreSQL Schema Migration (001)
-- Compatible with PostgreSQL 14+ (local and Amazon RDS)

CREATE TABLE IF NOT EXISTS users (
    id VARCHAR(32) PRIMARY KEY,
    full_name VARCHAR(120) NOT NULL,
    email VARCHAR(255) NOT NULL UNIQUE,
    phone VARCHAR(32),
    password_hash VARCHAR(255),
    external_identity_ref VARCHAR(255) UNIQUE,
    role VARCHAR(16) NOT NULL DEFAULT 'CITIZEN' CHECK (role IN ('CITIZEN', 'VOLUNTEER', 'ADMIN')),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_users_email ON users (email);
CREATE INDEX IF NOT EXISTS ix_users_role ON users (role);

CREATE TABLE IF NOT EXISTS volunteers (
    id VARCHAR(32) PRIMARY KEY,
    user_id VARCHAR(32) NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    skills JSONB NOT NULL DEFAULT '[]'::jsonb,
    latitude DOUBLE PRECISION NOT NULL CHECK (latitude >= -90 AND latitude <= 90),
    longitude DOUBLE PRECISION NOT NULL CHECK (longitude >= -180 AND longitude <= 180),
    availability_status VARCHAR(16) NOT NULL DEFAULT 'AVAILABLE'
        CHECK (availability_status IN ('AVAILABLE', 'BUSY', 'OFFLINE')),
    active_task_count INTEGER NOT NULL DEFAULT 0 CHECK (active_task_count >= 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_volunteers_avail_tasks ON volunteers (availability_status, active_task_count);

CREATE TABLE IF NOT EXISTS emergency_requests (
    id VARCHAR(32) PRIMARY KEY,
    citizen_id VARCHAR(32) NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    latitude DOUBLE PRECISION NOT NULL CHECK (latitude >= -90 AND latitude <= 90),
    longitude DOUBLE PRECISION NOT NULL CHECK (longitude >= -180 AND longitude <= 180),
    description TEXT NOT NULL,
    people_count INTEGER NOT NULL DEFAULT 1 CHECK (people_count >= 1),
    severity INTEGER NOT NULL DEFAULT 3 CHECK (severity >= 1 AND severity <= 5),
    vulnerable_person BOOLEAN NOT NULL DEFAULT FALSE,
    image_url VARCHAR(1024),
    priority_score INTEGER NOT NULL DEFAULT 0 CHECK (priority_score >= 0 AND priority_score <= 100),
    status VARCHAR(16) NOT NULL DEFAULT 'PENDING'
        CHECK (status IN ('PENDING', 'ASSIGNED', 'IN_PROGRESS', 'RESOLVED', 'CANCELLED')),
    assigned_volunteer_id VARCHAR(32) REFERENCES volunteers(id) ON DELETE SET NULL,
    idempotency_key VARCHAR(128) UNIQUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    resolved_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS ix_emergency_status_priority ON emergency_requests (status, priority_score);
CREATE INDEX IF NOT EXISTS ix_emergency_citizen_created ON emergency_requests (citizen_id, created_at);
CREATE INDEX IF NOT EXISTS ix_emergency_assigned_volunteer ON emergency_requests (assigned_volunteer_id);

CREATE TABLE IF NOT EXISTS shelters (
    id VARCHAR(32) PRIMARY KEY,
    name VARCHAR(160) NOT NULL,
    shelter_type VARCHAR(80) NOT NULL DEFAULT 'NIGHT_SHELTER',
    latitude DOUBLE PRECISION NOT NULL CHECK (latitude >= -90 AND latitude <= 90),
    longitude DOUBLE PRECISION NOT NULL CHECK (longitude >= -180 AND longitude <= 180),
    address VARCHAR(300) NOT NULL,
    contact_number VARCHAR(32),
    total_capacity INTEGER NOT NULL DEFAULT 50 CHECK (total_capacity >= 0),
    occupied_capacity INTEGER NOT NULL DEFAULT 0 CHECK (occupied_capacity >= 0),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    CONSTRAINT ck_shelters_occupied_le_total CHECK (occupied_capacity <= total_capacity)
);

CREATE INDEX IF NOT EXISTS ix_shelters_active_coords ON shelters (is_active, latitude, longitude);

CREATE TABLE IF NOT EXISTS inventory (
    id VARCHAR(32) PRIMARY KEY,
    shelter_id VARCHAR(32) NOT NULL REFERENCES shelters(id) ON DELETE CASCADE,
    item_type VARCHAR(32) NOT NULL
        CHECK (item_type IN ('BLANKETS', 'FOOD', 'CLOTHING', 'MEDICAL_SUPPLIES')),
    quantity INTEGER NOT NULL DEFAULT 0 CHECK (quantity >= 0),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_inventory_shelter_item UNIQUE (shelter_id, item_type)
);

CREATE INDEX IF NOT EXISTS ix_inventory_shelter_id ON inventory (shelter_id);
CREATE INDEX IF NOT EXISTS ix_inventory_item_type ON inventory (item_type);

CREATE TABLE IF NOT EXISTS emergency_activity_log (
    id VARCHAR(32) PRIMARY KEY,
    request_id VARCHAR(32) NOT NULL REFERENCES emergency_requests(id) ON DELETE CASCADE,
    actor_id VARCHAR(32) REFERENCES users(id) ON DELETE SET NULL,
    action VARCHAR(64) NOT NULL,
    previous_status VARCHAR(32),
    new_status VARCHAR(32),
    description TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_activity_request_created ON emergency_activity_log (request_id, created_at);

CREATE TABLE IF NOT EXISTS weather_observation_cache (
    id VARCHAR(32) PRIMARY KEY,
    location_key VARCHAR(128) NOT NULL,
    location_name VARCHAR(160) NOT NULL,
    latitude DOUBLE PRECISION NOT NULL,
    longitude DOUBLE PRECISION NOT NULL,
    temperature_c DOUBLE PRECISION NOT NULL,
    wind_speed_ms DOUBLE PRECISION NOT NULL,
    humidity_pct DOUBLE PRECISION NOT NULL,
    weather_condition VARCHAR(120) NOT NULL,
    data_source VARCHAR(32) NOT NULL DEFAULT 'OBSERVED',
    observed_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    fetched_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_weather_cache_key_time ON weather_observation_cache (location_key, observed_at);
