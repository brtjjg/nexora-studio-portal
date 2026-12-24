-- Nexora Studio schema
-- Apply with: psql "$DATABASE_URL" -f database/schema.sql

CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE IF NOT EXISTS studio_projects (
    id              UUID PRIMARY KEY,
    title           TEXT NOT NULL,
    source_type     TEXT NOT NULL DEFAULT 'academy_lesson',
    source_id       TEXT,
    status          TEXT NOT NULL DEFAULT 'queued',
    video_path      TEXT,
    manifest_path   TEXT,
    notes           TEXT,               -- lesson script (needed by review modal)
    language        TEXT NOT NULL DEFAULT 'en',
    error_log       TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_studio_projects_status      ON studio_projects(status);
CREATE INDEX IF NOT EXISTS idx_studio_projects_created_at  ON studio_projects(created_at DESC);

-- Courses are the "lessons" the Production Studio dropdown offers.
CREATE TABLE IF NOT EXISTS courses (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    title       TEXT NOT NULL,
    notes       TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Cookie-based sessions for the admin UI.
CREATE TABLE IF NOT EXISTS sessions (
    token       TEXT PRIMARY KEY,
    email       TEXT NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at  TIMESTAMPTZ NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_sessions_expires_at ON sessions(expires_at);
