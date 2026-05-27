"""
App lifespan: configure logging, build singletons at startup,
clean them up on shutdown.
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.ai import ClaudeClient
from app.alerts import AlertStore
from app.api.config import ANTHROPIC_API_KEY, DATABASE_URL, VAULT_DIR
from app.api.services.duplicate_service import DuplicateService
from app.api.services.scan_service import ScanService
from app.db import close_pool, create_pool
from app.db.migrations import apply_migrations
from app.quarantine import QuarantineService
from app.scheduler import SchedulerService
from app.startup_analyzer import StartupAnalyzer

logger = logging.getLogger(__name__)


def _configure_logging() -> None:
    if logging.getLogger().handlers:
        return
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    _configure_logging()
    logger.info("starting SmartClean API")

    # -- Postgres pool (required for scheduler, alerts, scan history) --------
    if DATABASE_URL:
        pool = await create_pool(DATABASE_URL)
        await apply_migrations(pool)
        logger.info("Postgres pool ready")
    else:
        pool = None
        logger.warning(
            "SMARTCLEAN_DATABASE_URL not set â€” scheduler, alerts, and scan history "
            "require Postgres; set the env var to enable persistence"
        )

    # -- Claude AI client (optional — requires ANTHROPIC_API_KEY) ------------
    if ANTHROPIC_API_KEY:
        app.state.claude_client = ClaudeClient(ANTHROPIC_API_KEY)
        logger.info("Claude AI client ready")
    else:
        app.state.claude_client = None
        logger.warning("ANTHROPIC_API_KEY not set — AI chat feature disabled")

    # -- Core services -------------------------------------------------------
    app.state.scan_service = ScanService(db_pool=pool)
    app.state.quarantine_service = QuarantineService(VAULT_DIR)
    app.state.duplicate_service = DuplicateService()
    app.state.startup_analyzer = StartupAnalyzer()

    # -- Alerts store --------------------------------------------------------
    if pool is not None:
        app.state.alert_store = AlertStore(pool)
    else:
        app.state.alert_store = None

    # -- Scheduler -----------------------------------------------------------
    if pool is not None:
        app.state.scheduler_service = SchedulerService(
            pool=pool,
            scan_service=app.state.scan_service,
            duplicate_service=app.state.duplicate_service,
            alert_store=app.state.alert_store,
        )
        await app.state.scheduler_service.start()
        # Load historical scan jobs from Postgres into the in-memory cache
        await app.state.scan_service.load_history()
    else:
        app.state.scheduler_service = None

    try:
        yield
    finally:
        logger.info("shutting down")
        if app.state.scheduler_service is not None:
            await app.state.scheduler_service.shutdown()
        await app.state.scan_service.shutdown()
        await app.state.duplicate_service.shutdown()
        if pool is not None:
            await close_pool()
