CREATE TABLE IF NOT EXISTS studio_projects (
    id UUID PRIMARY KEY,
    title TEXT NOT NULL,
    source_type TEXT NOT NULL,
    source_id TEXT NOT NULL,
    status TEXT NOT NULL,
    video_path TEXT,
    manifest_path TEXT,
    error_log TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
