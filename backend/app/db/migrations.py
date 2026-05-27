"""
DDL for all Postgres tables used by SmartClean.

Run once at startup via apply_migrations(pool).  All statements are
idempotent (CREATE TABLE IF NOT EXISTS / CREATE INDEX IF NOT EXISTS).
"""
from __future__ import annotations

import asyncpg

_DDL = """
-- ── Scan jobs ─────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS scan_jobs (
    id                  TEXT        PRIMARY KEY,
    root                TEXT        NOT NULL,
    status              TEXT        NOT NULL,
    created_at          TIMESTAMPTZ NOT NULL,
    started_at          TIMESTAMPTZ,
    completed_at        TIMESTAMPTZ,
    error               TEXT,
    options             JSONB,
    summary             JSONB,
    top_findings        JSONB,
    findings_truncated  BOOLEAN     NOT NULL DEFAULT FALSE
);
CREATE INDEX IF NOT EXISTS idx_scan_jobs_status
    ON scan_jobs(status);
CREATE INDEX IF NOT EXISTS idx_scan_jobs_created_at
    ON scan_jobs(created_at DESC);

-- ── Scheduled jobs ────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS scheduled_jobs (
    id              TEXT        PRIMARY KEY,
    name            TEXT        NOT NULL,
    task_type       TEXT        NOT NULL,
    schedule_type   TEXT        NOT NULL,
    schedule_config JSONB       NOT NULL,
    task_config     JSONB       NOT NULL,
    status          TEXT        NOT NULL DEFAULT 'active',
    created_at      TIMESTAMPTZ NOT NULL,
    last_run        TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_sched_jobs_status
    ON scheduled_jobs(status);

-- ── Scheduler run history ─────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS run_history (
    id           TEXT        PRIMARY KEY,
    job_id       TEXT        NOT NULL REFERENCES scheduled_jobs(id) ON DELETE CASCADE,
    triggered_by TEXT        NOT NULL DEFAULT 'scheduler',
    started_at   TIMESTAMPTZ NOT NULL,
    finished_at  TIMESTAMPTZ,
    status       TEXT        NOT NULL,
    error        TEXT
);
CREATE INDEX IF NOT EXISTS idx_run_history_job_id
    ON run_history(job_id);
CREATE INDEX IF NOT EXISTS idx_run_history_started_at
    ON run_history(started_at DESC);

-- ── Disk threshold alerts ─────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS disk_alerts (
    id            TEXT        PRIMARY KEY,
    path          TEXT        NOT NULL,
    threshold_pct REAL        NOT NULL,
    usage_pct     REAL        NOT NULL,
    total_bytes   BIGINT      NOT NULL,
    free_bytes    BIGINT      NOT NULL,
    triggered_at  TIMESTAMPTZ NOT NULL,
    dismissed     BOOLEAN     NOT NULL DEFAULT FALSE,
    dismissed_at  TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_alerts_dismissed
    ON disk_alerts(dismissed);
CREATE INDEX IF NOT EXISTS idx_alerts_triggered_at
    ON disk_alerts(triggered_at DESC);
"""


async def apply_migrations(pool: asyncpg.Pool) -> None:
    """Apply all DDL idempotently.  Safe to call on every startup."""
    async with pool.acquire() as conn:
        await conn.execute(_DDL)
